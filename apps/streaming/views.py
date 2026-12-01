import os
import json
import uuid
from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import JsonResponse, HttpResponse, Http404, FileResponse
from django.utils import timezone
from django.db.models import Sum, Count, Avg, Q
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings

from apps.accounts.services import teacher_required, superadmin_required, get_client_ip, log_audit_action
from apps.courses.models import Course, Lesson
from apps.batches.models import Batch
from apps.enrollments.models import Enrollment, LearningProgress
from apps.live_classes.models import LiveClass, LectureRecording, LiveClassParticipant, LivePoll, LivePollVote, LiveQNA, RecordingConsentLog
from apps.streaming.models import (
    RecordingPolicy, Broadcast, LiveEgressJob, VideoAsset, VideoProcessingJob,
    VideoSubtitle, VideoChapter, VideoProgress, VideoPlaybackEvent, VideoNote,
    VideoCheckpointQuestion, LiveChatMessage, StreamQualityMetric,
    SavedLecture, VideoPlaylist, VideoPlaylistItem, VideoDownloadToken,
    BroadcastRaiseHand, PlaybackAccessLog
)
from apps.streaming.services import (
    SignedMediaService, LiveKitEngine, VideoProcessingEngine, VideoAIIntelligenceService,
    StreamingNotificationService
)
from apps.scheduling.services import SchedulingEngine
from apps.gamification.services import GamificationService


# ==========================================
# SIGNED MEDIA & SUBTITLE PROXY ENDPOINTS
# ==========================================
def media_stream_proxy_view(request, token):
    uid, vid, err = SignedMediaService.verify_playback_token(token)
    if err:
        return HttpResponse(err, status=403)
    asset = get_object_or_404(VideoAsset, id=vid)
    if asset.hls_manifest_path:
        abs_path = os.path.join(settings.MEDIA_ROOT, asset.hls_manifest_path)
        if os.path.exists(abs_path):
            return SignedMediaService.serve_byte_range(request, abs_path)
    if asset.source_file and os.path.exists(asset.source_file.path):
        return SignedMediaService.serve_byte_range(request, asset.source_file.path)
    if asset.recording and asset.recording.video_file and os.path.exists(asset.recording.video_file.path):
        return SignedMediaService.serve_byte_range(request, asset.recording.video_file.path)
    return HttpResponse("Media file unavailable on storage.", status=404)


def subtitle_vtt_view(request, asset_id, lang_code):
    asset = get_object_or_404(VideoAsset, id=asset_id)
    ok, _ = SignedMediaService.can_access_video(request.user, asset)
    if not ok:
        return HttpResponse("Unauthorized", status=403)
    sub = VideoSubtitle.objects.filter(video_asset=asset, language_code=lang_code).first()
    if not sub:
        return HttpResponse("WEBVTT\n\n", content_type="text/vtt")
    if sub.vtt_file and os.path.exists(sub.vtt_file.path):
        with open(sub.vtt_file.path, 'r', encoding='utf-8') as f:
            return HttpResponse(f.read(), content_type="text/vtt")
    return HttpResponse(sub.vtt_content or "WEBVTT\n\n", content_type="text/vtt")


# ==========================================
# TEACHER LIVE STUDIO (BROADCAST + READINESS)
# ==========================================
@login_required
@teacher_required
def live_studio_view(request, room_name=None):
    user = request.user
    courses = Course.objects.filter(instructor=user) if not user.is_superadmin else Course.objects.all()
    batches = Batch.objects.filter(course__in=courses)
    broadcasts_qs = Broadcast.objects.filter(Q(host=user) | Q(course__in=courses)).select_related('course', 'batch')

    active_bcast = None
    if room_name:
        active_bcast = get_object_or_404(Broadcast, room_name=room_name)
        if not (user.is_superadmin or active_bcast.host_id == user.id or active_bcast.course.instructor_id == user.id):
            messages.error(request, "Unauthorized: You cannot manage another teacher's live lecture.")
            return redirect('live_studio')
    else:
        active_bcast = broadcasts_qs.filter(status__in=[Broadcast.Status.LIVE, Broadcast.Status.PAUSED, Broadcast.Status.SCHEDULED]).first()

    broadcasts = broadcasts_qs[:20]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_broadcast':
            course = get_object_or_404(Course, id=request.POST.get('course_id'))
            if not (user.is_superadmin or course.instructor_id == user.id):
                messages.error(request, "Unauthorized: You can only start live lectures for your own courses.")
                return redirect('live_studio')
            batch = Batch.objects.filter(id=request.POST.get('batch_id')).first() if request.POST.get('batch_id') else None
            rname = f"edu-{course.id}-{uuid.uuid4().hex[:8]}"
            sched_str = request.POST.get('scheduled_at')
            sched_dt = timezone.datetime.fromisoformat(sched_str) if sched_str else timezone.now()
            if timezone.is_naive(sched_dt):
                sched_dt = timezone.make_aware(sched_dt)

            lc = LiveClass.objects.create(
                title=request.POST.get('title'),
                course=course, batch=batch, instructor=user,
                provider=LiveClass.Provider.LIVEKIT,
                scheduled_at=sched_dt,
                duration_minutes=int(request.POST.get('duration_minutes', 60)),
                room_name=rname,
                is_recorded='is_recorded' in request.POST
            )
            bcast = Broadcast.objects.create(
                institute=course.institute or getattr(user, 'institute', None),
                course=course, batch=batch, live_class=lc, host=user,
                title=lc.title, description=request.POST.get('description', ''),
                room_name=rname, visibility=request.POST.get('visibility', Broadcast.Visibility.COURSE),
                scheduled_at=sched_dt, max_quality=request.POST.get('max_quality', '1080p'),
                enable_chat='enable_chat' in request.POST,
                enable_qna='enable_qna' in request.POST,
                enable_polls='enable_polls' in request.POST,
                enable_captions='enable_captions' in request.POST,
                auto_publish_recording='auto_publish' in request.POST,
                status=Broadcast.Status.LIVE if 'go_live_now' in request.POST else Broadcast.Status.SCHEDULED,
                started_at=timezone.now() if 'go_live_now' in request.POST else None
            )
            if bcast.status == Broadcast.Status.LIVE:
                if lc.is_recorded:
                    LiveKitEngine.start_egress(bcast, user)
                StreamingNotificationService.notify_enrolled_students(
                    course, f"Live Now: {bcast.title}",
                    f"{user.get_full_name() or user.username} started a live lecture for {course.title}.",
                    f"/live/watch/{bcast.room_name}/", notif_type='INFO'
                )
            messages.success(request, f"Live Studio broadcast '{bcast.title}' ready (Room: {rname}).")
            return redirect('live_studio_room', room_name=bcast.room_name)

        elif active_bcast:
            if not (user.is_superadmin or active_bcast.host_id == user.id or active_bcast.course.instructor_id == user.id):
                messages.error(request, "Unauthorized broadcast control attempt blocked.")
                return redirect('live_studio')
            if action == 'start_broadcast':
                active_bcast.status = Broadcast.Status.LIVE
                active_bcast.started_at = active_bcast.started_at or timezone.now()
                active_bcast.save()
                if active_bcast.live_class:
                    active_bcast.live_class.status = LiveClass.Status.LIVE
                    active_bcast.live_class.actual_started_at = timezone.now()
                    active_bcast.live_class.save()
                if active_bcast.live_class and active_bcast.live_class.is_recorded and not active_bcast.is_recording_active:
                    LiveKitEngine.start_egress(active_bcast, user)
                StreamingNotificationService.notify_enrolled_students(
                    active_bcast.course, f"Live Now: {active_bcast.title}",
                    f"Join the live lecture for {active_bcast.course.title} inside EduSphere.",
                    f"/live/watch/{active_bcast.room_name}/", notif_type='INFO'
                )
                messages.success(request, "Broadcast is now LIVE!")
            elif action == 'pause_broadcast':
                active_bcast.status = Broadcast.Status.PAUSED
                active_bcast.save()
                messages.info(request, "Broadcast paused.")
            elif action == 'resume_broadcast':
                active_bcast.status = Broadcast.Status.LIVE
                active_bcast.save()
                messages.success(request, "Broadcast resumed!")
            elif action == 'end_broadcast':
                active_bcast.status = Broadcast.Status.ENDED
                active_bcast.ended_at = timezone.now()
                active_bcast.save()
                if active_bcast.live_class:
                    active_bcast.live_class.status = LiveClass.Status.COMPLETED
                    active_bcast.live_class.actual_ended_at = timezone.now()
                    active_bcast.live_class.save()
                active_egress = active_bcast.egress_jobs.filter(status=LiveEgressJob.Status.RECORDING).first()
                if active_egress:
                    dur = int((timezone.now() - (active_bcast.started_at or active_bcast.created_at)).total_seconds())
                    rec, asset = LiveKitEngine.stop_egress_and_create_vod(
                        active_egress, user, duration_seconds=max(60, dur),
                        uploaded_file=request.FILES.get('recorded_blob')
                    )
                    if asset.status == VideoAsset.Status.PUBLISHED:
                        StreamingNotificationService.notify_enrolled_students(
                            active_bcast.course, f"Replay Ready: {active_bcast.title}",
                            f"Recorded lecture for {active_bcast.course.title} is now available in Video Library.",
                            f"/watch/{asset.id}/", notif_type='SUCCESS'
                        )
                    messages.success(request, f"Broadcast ended & Recording #{rec.id} queued as VOD Asset #{asset.id}.")
                else:
                    messages.success(request, "Broadcast ended cleanly.")
            elif action == 'start_recording':
                LiveKitEngine.start_egress(active_bcast, user)
                messages.success(request, "Live Egress Recording started.")
            elif action == 'stop_recording':
                active_egress = active_bcast.egress_jobs.filter(status=LiveEgressJob.Status.RECORDING).first()
                if active_egress:
                    rec, asset = LiveKitEngine.stop_egress_and_create_vod(
                        active_egress, user, duration_seconds=900,
                        uploaded_file=request.FILES.get('recorded_blob')
                    )
                    messages.success(request, f"Recording stopped & saved for teacher review (VOD #{asset.id}).")
            elif action == 'toggle_chat_mute':
                active_bcast.chat_muted = not active_bcast.chat_muted
                active_bcast.save(update_fields=['chat_muted'])
                messages.info(request, "Live chat muted." if active_bcast.chat_muted else "Live chat unmuted.")
            elif action == 'set_announcement':
                active_bcast.announcement_text = (request.POST.get('announcement_text') or '').strip()[:300]
                active_bcast.save(update_fields=['announcement_text'])
                messages.success(request, "Live announcement updated.")
            elif action == 'remove_participant' and active_bcast.live_class:
                LiveClassParticipant.objects.filter(
                    live_class=active_bcast.live_class,
                    user_id=request.POST.get('participant_user_id'),
                    is_host=False
                ).delete()
                messages.warning(request, "Participant removed from session.")
            return redirect('live_studio_room', room_name=active_bcast.room_name)

    host_token = LiveKitEngine.generate_token(user, active_bcast.room_name, is_host=True) if active_bcast else ''
    participants = active_bcast.live_class.participants.select_related('user').all()[:30] if active_bcast and active_bcast.live_class else []
    chat_messages = active_bcast.chat_messages.filter(is_deleted=False).select_related('user')[:40] if active_bcast else []
    raised_hands = active_bcast.raised_hands.filter(is_active=True).select_related('user')[:20] if active_bcast else []
    qna_items = active_bcast.live_class.qna_items.select_related('user')[:20] if active_bcast and active_bcast.live_class else []
    polls = active_bcast.live_class.polls.all()[:10] if active_bcast and active_bcast.live_class else []

    context = {
        'active_menu': 'live_studio',
        'courses': courses,
        'batches': batches,
        'broadcasts': broadcasts,
        'active_bcast': active_bcast,
        'host_token': host_token,
        'livekit_url': getattr(settings, 'LIVEKIT_URL', ''),
        'ffmpeg_ready': VideoProcessingEngine.has_ffmpeg(),
        'participants': participants,
        'chat_messages': chat_messages,
        'raised_hands': raised_hands,
        'qna_items': qna_items,
        'polls': polls,
    }
    return render(request, 'streaming/live_studio.html', context)


# ==========================================
# STUDENT LIVE BROADCAST WATCH ROOM
# ==========================================
@login_required
def live_watch_room_view(request, room_name):
    bcast = get_object_or_404(Broadcast.objects.select_related('course', 'host', 'live_class'), room_name=room_name)
    user = request.user
    is_host = (user == bcast.host or user.is_superadmin)

    if not is_host:
        if getattr(user, 'institute_id', None) and bcast.institute_id and user.institute_id != bcast.institute_id:
            messages.error(request, "Access denied: cross-institute broadcast.")
            return redirect('watch_hub')
        if bcast.visibility in [Broadcast.Visibility.COURSE, Broadcast.Visibility.BATCH]:
            if not Enrollment.objects.filter(user=user, course=bcast.course, status=Enrollment.Status.ACTIVE).exists():
                messages.error(request, "Course enrollment required to enter this live broadcast.")
                return redirect('watch_hub')

    if bcast.live_class:
        LiveClassParticipant.objects.get_or_create(live_class=bcast.live_class, user=user, defaults={'is_host': is_host})
        bcast.viewer_count = bcast.live_class.participants.count()
        bcast.peak_viewers = max(bcast.peak_viewers, bcast.viewer_count)
        bcast.save(update_fields=['viewer_count', 'peak_viewers'])

    viewer_token = LiveKitEngine.generate_token(user, bcast.room_name, is_host=is_host, can_publish=is_host)
    chat_messages = bcast.chat_messages.filter(is_deleted=False).select_related('user')[:50]
    polls = bcast.live_class.polls.filter(is_active=True) if bcast.live_class else []
    qna_items = bcast.live_class.qna_items.select_related('user')[:20] if bcast.live_class else []

    context = {
        'bcast': bcast,
        'is_host': is_host,
        'viewer_token': viewer_token,
        'livekit_url': getattr(settings, 'LIVEKIT_URL', ''),
        'chat_messages': chat_messages,
        'polls': polls,
        'qna_items': qna_items,
    }
    return render(request, 'streaming/live_watch_room.html', context)


# ==========================================
# STUDENT VOD LIBRARY & NATIVE WATCH PLAYER
# ==========================================
@login_required
def watch_hub_view(request):
    user = request.user
    q = (request.GET.get('q') or '').strip()
    course_id = request.GET.get('course', '')
    subject = (request.GET.get('subject') or '').strip()
    teacher_id = request.GET.get('teacher', '')
    date_filter = request.GET.get('date', '')
    sort_by = request.GET.get('sort', 'newest')
    tab = request.GET.get('tab', 'all')

    if user.is_superadmin:
        enrolled_courses = Course.objects.filter(is_published=True)
    elif user.is_teacher_user:
        enrolled_courses = Course.objects.filter(
            Q(instructor=user) |
            Q(enrollments__user=user, enrollments__status__in=[Enrollment.Status.ACTIVE, Enrollment.Status.COMPLETED])
        ).distinct()
    else:
        enrolled_courses = Course.objects.filter(
            enrollments__user=user,
            enrollments__status__in=[Enrollment.Status.ACTIVE, Enrollment.Status.COMPLETED]
        ).distinct()

    videos = VideoAsset.objects.filter(status=VideoAsset.Status.PUBLISHED).select_related('course', 'uploaded_by', 'recording')
    if not user.is_superadmin:
        videos = videos.filter(course__in=enrolled_courses)
    if course_id:
        videos = videos.filter(course_id=course_id)
    if subject:
        videos = videos.filter(subject_name__iexact=subject)
    if teacher_id:
        videos = videos.filter(uploaded_by_id=teacher_id)
    if date_filter == 'today':
        videos = videos.filter(created_at__date=timezone.localdate())
    elif date_filter == 'week':
        videos = videos.filter(created_at__gte=timezone.now() - timedelta(days=7))
    elif date_filter == 'month':
        videos = videos.filter(created_at__gte=timezone.now() - timedelta(days=30))
    if q:
        videos = videos.filter(
            Q(title__icontains=q) | Q(tags__icontains=q) | Q(description__icontains=q) |
            Q(transcript_text__icontains=q) | Q(subject_name__icontains=q) |
            Q(course__title__icontains=q) | Q(uploaded_by__username__icontains=q)
        )

    if tab == 'recordings':
        videos = videos.filter(recording__isnull=False)
    elif tab == 'saved':
        saved_vids = SavedLecture.objects.filter(user=user, is_saved=True).values_list('video_asset_id', flat=True)
        videos = videos.filter(id__in=saved_vids)
    elif tab == 'favorites':
        fav_vids = SavedLecture.objects.filter(user=user, is_favorite=True).values_list('video_asset_id', flat=True)
        videos = videos.filter(id__in=fav_vids)
    elif tab == 'completed':
        comp_vids = VideoProgress.objects.filter(user=user, is_completed=True).values_list('video_asset_id', flat=True)
        videos = videos.filter(id__in=comp_vids)
    elif tab == 'downloadable':
        videos = videos.filter(allow_download=True)

    sort_map = {
        'newest': '-created_at',
        'oldest': 'created_at',
        'popular': '-views_count',
        'duration': '-duration_seconds',
    }
    videos = videos.order_by(sort_map.get(sort_by, '-created_at'))
    paginator = Paginator(videos, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    transcript_hits = VideoAIIntelligenceService.search_transcripts(user, q) if q else []
    continue_watching = VideoProgress.objects.filter(
        user=user, is_completed=False, last_position_seconds__gt=0
    ).select_related('video_asset', 'video_asset__course')[:4]
    recently_watched = VideoProgress.objects.filter(user=user).select_related('video_asset', 'video_asset__course')[:6]

    bcast_scope = Broadcast.objects.select_related('course', 'host')
    if not user.is_superadmin:
        bcast_scope = bcast_scope.filter(course__in=enrolled_courses)

    live_now = bcast_scope.filter(status__in=[Broadcast.Status.LIVE, Broadcast.Status.PAUSED])[:6]
    starting_soon = bcast_scope.filter(
        status=Broadcast.Status.SCHEDULED,
        scheduled_at__gte=timezone.now(),
        scheduled_at__lte=timezone.now() + timedelta(hours=24)
    ).order_by('scheduled_at')[:6]
    upcoming_lectures = bcast_scope.filter(status=Broadcast.Status.SCHEDULED).order_by('scheduled_at')[:10]

    attended_lc_ids = LiveClassParticipant.objects.filter(user=user).values_list('live_class_id', flat=True)
    missed_lectures = bcast_scope.filter(
        status=Broadcast.Status.ENDED, live_class__isnull=False
    ).exclude(live_class_id__in=attended_lc_ids)[:6]

    saved_qs = SavedLecture.objects.filter(user=user)
    saved_ids = set(saved_qs.filter(is_saved=True).values_list('video_asset_id', flat=True))
    favorite_ids = set(saved_qs.filter(is_favorite=True).values_list('video_asset_id', flat=True))
    playlists = VideoPlaylist.objects.filter(user=user).prefetch_related('items__video_asset')[:10]
    my_bookmarks = VideoNote.objects.filter(user=user, is_bookmark=True).select_related('video_asset')[:6]
    my_notes = VideoNote.objects.filter(user=user, is_bookmark=False).select_related('video_asset')[:6]

    subjects = sorted({s for s in VideoAsset.objects.filter(course__in=enrolled_courses).exclude(subject_name__isnull=True).exclude(subject_name='').values_list('subject_name', flat=True)})
    teachers = enrolled_courses.values('instructor_id', 'instructor__username', 'instructor__first_name', 'instructor__last_name').distinct()
    total_watch_secs = VideoProgress.objects.filter(user=user).aggregate(s=Sum('watched_seconds'))['s'] or 0
    completed_count = VideoProgress.objects.filter(user=user, is_completed=True).count()

    context = {
        'active_menu': 'watch_hub',
        'videos': page_obj.object_list,
        'page_obj': page_obj,
        'enrolled_courses': enrolled_courses,
        'subjects': subjects,
        'teachers': teachers,
        'continue_watching': continue_watching,
        'recently_watched': recently_watched,
        'live_now': live_now,
        'starting_soon': starting_soon,
        'upcoming_lectures': upcoming_lectures,
        'missed_lectures': missed_lectures,
        'saved_ids': saved_ids,
        'favorite_ids': favorite_ids,
        'playlists': playlists,
        'my_bookmarks': my_bookmarks,
        'my_notes': my_notes,
        'transcript_hits': transcript_hits,
        'total_learning_hours': round(total_watch_secs / 3600, 1),
        'completed_count': completed_count,
        'query': q,
        'selected_course': course_id,
        'selected_subject': subject,
        'selected_teacher': teacher_id,
        'selected_date': date_filter,
        'selected_sort': sort_by,
        'active_tab': tab,
    }
    return render(request, 'streaming/watch_hub.html', context)


@login_required
def watch_video_view(request, asset_id):
    asset = get_object_or_404(VideoAsset.objects.select_related('course', 'uploaded_by', 'lesson'), id=asset_id)
    allowed, reason = SignedMediaService.can_access_video(request.user, asset)
    if not allowed:
        messages.error(request, reason)
        return redirect('watch_hub')

    playback_token = SignedMediaService.issue_playback_token(request.user, asset, request=request)
    progress, _ = VideoProgress.objects.get_or_create(user=request.user, video_asset=asset)

    start_at = int(request.GET.get('t') or progress.last_position_seconds or 0)
    asset.views_count += 1
    asset.save(update_fields=['views_count'])

    related_videos = VideoAsset.objects.filter(course=asset.course, status=VideoAsset.Status.PUBLISHED).exclude(id=asset.id)[:8]
    notes = VideoNote.objects.filter(user=request.user, video_asset=asset)
    chapters = asset.chapters.all()
    subtitles = asset.subtitles.all()
    checkpoints = asset.checkpoint_questions.all()

    policy = getattr(asset.institute, 'recording_policy', None) if asset.institute else None
    enable_watermark = policy.enable_watermark if policy else True
    saved_entry = SavedLecture.objects.filter(user=request.user, video_asset=asset).first()
    user_playlists = VideoPlaylist.objects.filter(user=request.user)
    is_teacher_or_admin = (request.user.is_superadmin or asset.uploaded_by_id == request.user.id or asset.course.instructor_id == request.user.id)
    can_download = bool(asset.allow_download or is_teacher_or_admin) and (not asset.download_expires_at or asset.download_expires_at >= timezone.now())

    context = {
        'active_menu': 'watch_hub',
        'asset': asset,
        'playback_token': playback_token,
        'progress': progress,
        'start_at': start_at,
        'related_videos': related_videos,
        'notes': notes,
        'chapters': chapters,
        'subtitles': subtitles,
        'checkpoints_json': json.dumps([
            {'id': cp.id, 'ts': cp.timestamp_seconds, 'q': cp.question_text, 'opts': cp.options_json, 'exp': cp.explanation or ''}
            for cp in checkpoints
        ]),
        'enable_watermark': enable_watermark,
        'saved_entry': saved_entry,
        'user_playlists': user_playlists,
        'can_download': can_download,
        'is_teacher_or_admin': is_teacher_or_admin,
    }
    return render(request, 'streaming/watch_video.html', context)


# ==========================================
# TEACHER VIDEO MANAGER & ADMIN VIDEO CENTER
# ==========================================
@login_required
@teacher_required
def teacher_videos_view(request):
    user = request.user
    courses = Course.objects.filter(instructor=user) if not user.is_superadmin else Course.objects.all()
    videos = VideoAsset.objects.filter(course__in=courses).select_related('course', 'lesson').prefetch_related('processing_jobs')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'upload_video':
            course = get_object_or_404(Course, id=request.POST.get('course_id'))
            vfile = request.FILES.get('video_file')
            tfile = request.FILES.get('thumbnail')

            policy = getattr(course.institute, 'recording_policy', None) if course.institute else None
            max_bytes = (policy.max_upload_mb if policy else 2048) * 1024 * 1024
            if vfile and vfile.size > max_bytes:
                messages.error(request, f"File exceeds max upload limit ({policy.max_upload_mb if policy else 2048} MB).")
                return redirect('teacher_videos')

            asset = VideoAsset.objects.create(
                institute=course.institute or getattr(user, 'institute', None),
                course=course,
                uploaded_by=user,
                title=request.POST.get('title'),
                description=request.POST.get('description', ''),
                subject_name=request.POST.get('subject_name', ''),
                chapter_name=request.POST.get('chapter_name', ''),
                tags=request.POST.get('tags', ''),
                duration_seconds=int(request.POST.get('duration_minutes', 15)) * 60,
                source_file=vfile,
                thumbnail=tfile,
                allow_download='allow_download' in request.POST,
                status=VideoAsset.Status.PROCESSING
            )
            VideoProcessingEngine.enqueue_processing(asset.id)
            messages.success(request, f"Video '{asset.title}' uploaded & processed cleanly inside EduSphere!")
        elif action == 'toggle_publish':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            if not (user.is_superadmin or asset.course.instructor_id == user.id):
                messages.error(request, "Unauthorized action.")
                return redirect('teacher_videos')
            asset.status = VideoAsset.Status.UNPUBLISHED if asset.status == VideoAsset.Status.PUBLISHED else VideoAsset.Status.PUBLISHED
            asset.save(update_fields=['status'])
            if asset.status == VideoAsset.Status.PUBLISHED:
                StreamingNotificationService.notify_enrolled_students(
                    asset.course, f"New Lecture Available: {asset.title}",
                    f"{asset.title} is now published in {asset.course.title}.",
                    f"/watch/{asset.id}/", notif_type='SUCCESS'
                )
            messages.success(request, f"Video status updated to {asset.get_status_display()}.")
        elif action == 'toggle_download':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            if not (user.is_superadmin or asset.course.instructor_id == user.id):
                messages.error(request, "Unauthorized action.")
                return redirect('teacher_videos')
            asset.allow_download = not asset.allow_download
            asset.save(update_fields=['allow_download'])
            messages.info(request, f"Offline download {'enabled' if asset.allow_download else 'disabled'} for '{asset.title}'.")
        elif action == 'generate_ai_pack':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            if not (user.is_superadmin or asset.course.instructor_id == user.id):
                messages.error(request, "Unauthorized action.")
                return redirect('teacher_videos')
            VideoAIIntelligenceService.generate_study_pack(asset, approve=False)
            messages.success(request, f"AI Summary, Revision Notes, Flashcards, Quiz & Multilingual Captions generated for '{asset.title}'. Review and approve to publish to students.")
        elif action == 'approve_ai_pack':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            if not (user.is_superadmin or asset.course.instructor_id == user.id):
                messages.error(request, "Unauthorized action.")
                return redirect('teacher_videos')
            asset.ai_approved_by_teacher = True
            asset.save(update_fields=['ai_approved_by_teacher'])
            StreamingNotificationService.notify_enrolled_students(
                asset.course, f"AI Notes Ready: {asset.title}",
                f"Teacher-approved AI revision notes & flashcards are ready for {asset.title}.",
                f"/watch/{asset.id}/", notif_type='INFO'
            )
            messages.success(request, f"AI study pack approved and published for '{asset.title}'.")
        elif action == 'add_chapter':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            if not (user.is_superadmin or asset.course.instructor_id == user.id):
                messages.error(request, "Unauthorized action.")
                return redirect('teacher_videos')
            VideoChapter.objects.create(
                video_asset=asset,
                title=request.POST.get('chapter_title'),
                start_seconds=int(request.POST.get('start_seconds', 0))
            )
            messages.success(request, "Video chapter marker added.")
        return redirect('teacher_videos')

    total_views = videos.aggregate(s=Sum('views_count'))['s'] or 0
    avg_completion = VideoProgress.objects.filter(video_asset__in=videos).aggregate(a=Avg('completed_percentage'))['a'] or 0
    return render(request, 'streaming/teacher_videos.html', {
        'active_menu': 'teacher_videos',
        'courses': courses,
        'videos': videos,
        'total_views': total_views,
        'avg_completion': round(avg_completion, 1),
        'total_recordings': videos.filter(recording__isnull=False).count(),
        'ffmpeg_ready': VideoProcessingEngine.has_ffmpeg(),
    })


@login_required
@superadmin_required
def admin_video_control_view(request):
    inst = getattr(request, 'active_institute', None)
    policy, _ = RecordingPolicy.objects.get_or_create(institute=inst) if inst else (None, False)

    videos = VideoAsset.objects.select_related('course', 'uploaded_by').all()
    jobs = VideoProcessingJob.objects.select_related('video_asset').all()[:20]
    broadcasts = Broadcast.objects.select_related('course', 'host').all()[:20]
    total_watch_secs = VideoProgress.objects.aggregate(s=Sum('watched_seconds'))['s'] or 0
    total_storage_bytes = VideoAsset.objects.aggregate(s=Sum('file_size_bytes'))['s'] or 0

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_policy' and policy:
            policy.retention_days = int(request.POST.get('retention_days', 180))
            policy.max_upload_mb = int(request.POST.get('max_upload_mb', 2048))
            policy.attendance_min_percent = int(request.POST.get('attendance_min_percent', 75))
            policy.auto_record_live = 'auto_record_live' in request.POST
            policy.enable_watermark = 'enable_watermark' in request.POST
            policy.save()
            messages.success(request, "Media & recording retention policy updated.")
        elif action == 'retry_job':
            job = get_object_or_404(VideoProcessingJob, id=request.POST.get('job_id'))
            VideoProcessingEngine.process_video_asset(job.video_asset_id)
            messages.info(request, "Re-ran video processing job.")
        elif action == 'suspend_video':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            asset.status = VideoAsset.Status.ARCHIVED
            asset.save(update_fields=['status'])
            log_audit_action(request.user, 'VIDEO_ARCHIVED', f"Archived VideoAsset #{asset.id} ({asset.title})", request)
            messages.warning(request, f"Video '{asset.title}' suspended/archived.")
        elif action == 'publish_video':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            asset.status = VideoAsset.Status.PUBLISHED
            asset.save(update_fields=['status'])
            log_audit_action(request.user, 'VIDEO_PUBLISHED', f"Published VideoAsset #{asset.id} ({asset.title})", request)
            messages.success(request, f"Video '{asset.title}' published.")
        elif action == 'unpublish_video':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            asset.status = VideoAsset.Status.UNPUBLISHED
            asset.save(update_fields=['status'])
            log_audit_action(request.user, 'VIDEO_UNPUBLISHED', f"Unpublished VideoAsset #{asset.id} ({asset.title})", request)
            messages.info(request, f"Video '{asset.title}' unpublished.")
        elif action == 'restore_video':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            asset.status = VideoAsset.Status.READY
            asset.save(update_fields=['status'])
            log_audit_action(request.user, 'VIDEO_RESTORED', f"Restored VideoAsset #{asset.id} ({asset.title})", request)
            messages.success(request, f"Video '{asset.title}' restored to Ready.")
        elif action == 'delete_video':
            asset = get_object_or_404(VideoAsset, id=request.POST.get('asset_id'))
            title = asset.title
            log_audit_action(request.user, 'VIDEO_DELETED', f"Deleted VideoAsset #{asset.id} ({title})", request)
            asset.delete()
            messages.warning(request, f"Video '{title}' permanently deleted per retention policy.")
        return redirect('admin_video_control')

    return render(request, 'streaming/admin_video_control.html', {
        'active_menu': 'admin_video_control',
        'policy': policy,
        'videos': videos[:30],
        'jobs': jobs,
        'egress_jobs': LiveEgressJob.objects.select_related('broadcast').order_by('-started_at')[:15],
        'access_logs': PlaybackAccessLog.objects.select_related('user', 'video_asset').order_by('-issued_at')[:20],
        'broadcasts': broadcasts,
        'total_watch_hours': round(total_watch_secs / 3600, 1),
        'storage_used_mb': round(total_storage_bytes / (1024 * 1024), 2),
        'active_broadcasts_count': Broadcast.objects.filter(status=Broadcast.Status.LIVE).count(),
        'failed_jobs_count': VideoProcessingJob.objects.filter(status=VideoProcessingJob.Status.FAILED).count(),
        'ffmpeg_ready': VideoProcessingEngine.has_ffmpeg(),
    })


# ==========================================
# STREAMING TELEMETRY, NOTES, CHAT & WEBHOOK APIs
# ==========================================
@login_required
def streaming_progress_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    asset = get_object_or_404(VideoAsset, id=data.get('video_id'))
    pos = max(0, int(data.get('position_seconds', 0)))
    delta = min(60, max(0, int(data.get('delta_seconds', 10))))
    ev_type = data.get('event_type', 'HEARTBEAT')

    prog, _ = VideoProgress.objects.get_or_create(user=request.user, video_asset=asset)
    prog.last_position_seconds = pos
    prog.watched_seconds += delta
    dur = max(1, asset.duration_seconds)
    prog.completed_percentage = min(100, int((max(pos, prog.watched_seconds) / dur) * 100))
    if prog.completed_percentage >= 90 or ev_type == 'ENDED':
        prog.is_completed = True
        if asset.lesson:
            enr = Enrollment.objects.filter(user=request.user, course=asset.course).first()
            if enr:
                lp, _ = LearningProgress.objects.get_or_create(enrollment=enr, lesson=asset.lesson)
                lp.is_completed = True
                lp.last_video_position = pos
                lp.completed_at = timezone.now()
                lp.save()
                enr.recalculate_progress()
    prog.save()

    VideoPlaybackEvent.objects.create(
        user=request.user, video_asset=asset, event_type=ev_type,
        position_seconds=pos, delta_watched_seconds=delta,
        quality=data.get('quality', 'Auto'), ip_address=get_client_ip(request)
    )
    return JsonResponse({'ok': True, 'completed_percentage': prog.completed_percentage, 'is_completed': prog.is_completed})


@login_required
def streaming_note_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    asset = get_object_or_404(VideoAsset, id=data.get('video_id'))
    ts = max(0, int(data.get('timestamp_seconds', 0)))
    note_txt = (data.get('content') or 'Bookmarked lecture point').strip()
    is_bm = str(data.get('is_bookmark', 'false')).lower() in ('true', '1', 'yes')

    note = VideoNote.objects.create(
        user=request.user, video_asset=asset,
        timestamp_seconds=ts, content=note_txt, is_bookmark=is_bm
    )
    return JsonResponse({'ok': True, 'note_id': note.id, 'timestamp_seconds': note.timestamp_seconds, 'content': note.content})


@login_required
def streaming_chat_api(request):
    bcast_id = request.GET.get('broadcast_id') or request.POST.get('broadcast_id')
    if request.method == 'POST':
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            data = request.POST
        bcast = get_object_or_404(Broadcast, id=data.get('broadcast_id'))
        if data.get('action') == 'delete' and (request.user == bcast.host or request.user.is_superadmin):
            LiveChatMessage.objects.filter(id=data.get('msg_id'), broadcast=bcast).update(is_deleted=True)
            return JsonResponse({'ok': True})
        if data.get('action') == 'pin' and (request.user == bcast.host or request.user.is_superadmin):
            LiveChatMessage.objects.filter(id=data.get('msg_id'), broadcast=bcast).update(is_pinned=True)
            return JsonResponse({'ok': True})
        if bcast.chat_muted and not (request.user == bcast.host or request.user.is_superadmin):
            return JsonResponse({'error': 'Chat is currently muted by the instructor.'}, status=403)
        msg_txt = (data.get('message') or '').strip()
        if not msg_txt:
            return JsonResponse({'error': 'Empty message'}, status=400)
        msg = LiveChatMessage.objects.create(
            broadcast=bcast, live_class=bcast.live_class, user=request.user,
            message=msg_txt[:500], is_anonymous=bool(data.get('anonymous', False))
        )
        return JsonResponse({
            'ok': True, 'id': msg.id,
            'sender': 'Anonymous' if msg.is_anonymous else (request.user.get_full_name() or request.user.username),
            'message': msg.message, 'created_at': msg.created_at.strftime('%H:%M')
        })

    bcast = get_object_or_404(Broadcast, id=bcast_id)
    msgs = bcast.chat_messages.filter(is_deleted=False).select_related('user')[:50]
    return JsonResponse({'messages': [
        {'id': m.id, 'sender': 'Anonymous' if m.is_anonymous else (m.user.get_full_name() or m.user.username), 'message': m.message, 'is_pinned': m.is_pinned, 'created_at': m.created_at.strftime('%H:%M')}
        for m in msgs
    ]})


@login_required
def streaming_attendance_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    lc = get_object_or_404(LiveClass, id=data.get('live_class_id'))
    watched_secs = max(0, int(data.get('watched_seconds', 60)))
    status, pct, rec = LiveKitEngine.calculate_eligible_attendance(request.user, lc, watched_secs)
    return JsonResponse({'ok': True, 'status': status, 'percentage': pct})


@csrf_exempt
def livekit_webhook_view(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    auth_hdr = request.META.get('HTTP_AUTHORIZATION', '').replace('Bearer ', '')
    ok, msg = LiveKitEngine.verify_webhook(request.body, auth_hdr)
    if not ok:
        return JsonResponse({'verified': False, 'message': msg}, status=403)
    try:
        payload = json.loads(request.body.decode('utf-8'))
        ev = payload.get('event')
        if ev == 'egress_ended':
            eid = payload.get('egressInfo', {}).get('egressId')
            job = LiveEgressJob.objects.filter(egress_id=eid).first()
            if job and job.status == LiveEgressJob.Status.RECORDING:
                LiveKitEngine.stop_egress_and_create_vod(job, job.broadcast.host, duration_seconds=int(payload.get('duration', 1800)))
    except Exception:
        pass
    return JsonResponse({'verified': True, 'message': msg})


# ==========================================
# V9.0 DOWNLOAD, SAVE/FAVORITE, PLAYLIST, COMPLETE & LIVE INTERACTION APIs
# ==========================================
@login_required
def video_download_view(request, asset_id):
    asset = get_object_or_404(VideoAsset, id=asset_id)
    dl_token, reason = SignedMediaService.issue_download_token(request.user, asset, request=request)
    if not dl_token:
        return HttpResponse(reason, status=403)

    file_field = asset.source_file or (asset.recording.video_file if asset.recording else None)
    if not file_field or not os.path.exists(file_field.path):
        return HttpResponse("Downloadable video file is not available on local storage.", status=404)

    dl_token.downloaded_at = timezone.now()
    dl_token.save(update_fields=['downloaded_at'])
    resp = FileResponse(open(file_field.path, 'rb'), as_attachment=True, filename=os.path.basename(file_field.path))
    resp['Cache-Control'] = 'private, no-store'
    return resp


@login_required
def streaming_save_toggle_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST
    asset = get_object_or_404(VideoAsset, id=data.get('video_id'))
    allowed, reason = SignedMediaService.can_access_video(request.user, asset)
    if not allowed:
        return JsonResponse({'error': reason}, status=403)

    mode = data.get('mode', 'save')  # 'save' or 'favorite'
    entry, created = SavedLecture.objects.get_or_create(user=request.user, video_asset=asset, defaults={'is_saved': True})
    if mode == 'favorite':
        entry.is_favorite = not entry.is_favorite if not created else True
    elif not created:
        entry.is_saved = not entry.is_saved
    entry.save()
    return JsonResponse({'ok': True, 'is_saved': entry.is_saved, 'is_favorite': entry.is_favorite})


@login_required
def streaming_playlist_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST
    action = data.get('action', 'create')

    if action == 'create':
        title = (data.get('title') or '').strip()
        if not title:
            return JsonResponse({'error': 'Playlist title is required.'}, status=400)
        pl = VideoPlaylist.objects.create(user=request.user, title=title[:150], description=(data.get('description') or '').strip())
        vid = data.get('video_id')
        if vid:
            asset = get_object_or_404(VideoAsset, id=vid)
            VideoPlaylistItem.objects.get_or_create(playlist=pl, video_asset=asset)
        return JsonResponse({'ok': True, 'playlist_id': pl.id, 'title': pl.title})

    if action == 'add_item':
        pl = get_object_or_404(VideoPlaylist, id=data.get('playlist_id'), user=request.user)
        asset = get_object_or_404(VideoAsset, id=data.get('video_id'))
        VideoPlaylistItem.objects.get_or_create(playlist=pl, video_asset=asset, defaults={'order': pl.items.count() + 1})
        return JsonResponse({'ok': True, 'playlist_id': pl.id})

    if action == 'remove_item':
        pl = get_object_or_404(VideoPlaylist, id=data.get('playlist_id'), user=request.user)
        VideoPlaylistItem.objects.filter(playlist=pl, video_asset_id=data.get('video_id')).delete()
        return JsonResponse({'ok': True})

    return JsonResponse({'error': 'Unknown playlist action'}, status=400)


@login_required
def streaming_mark_completed_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST
    asset = get_object_or_404(VideoAsset, id=data.get('video_id'))
    allowed, reason = SignedMediaService.can_access_video(request.user, asset)
    if not allowed:
        return JsonResponse({'error': reason}, status=403)

    prog, _ = VideoProgress.objects.get_or_create(user=request.user, video_asset=asset)
    prog.is_completed = True
    prog.completed_percentage = 100
    prog.last_position_seconds = max(prog.last_position_seconds, asset.duration_seconds)
    prog.save()
    if asset.lesson:
        enr = Enrollment.objects.filter(user=request.user, course=asset.course).first()
        if enr:
            lp, _ = LearningProgress.objects.get_or_create(enrollment=enr, lesson=asset.lesson)
            lp.is_completed = True
            lp.completed_at = timezone.now()
            lp.save()
            enr.recalculate_progress()
    return JsonResponse({'ok': True, 'is_completed': True, 'completed_percentage': 100})


@login_required
def streaming_interaction_api(request):
    if request.method == 'GET' and request.GET.get('action') == 'export_chat':
        bcast = get_object_or_404(Broadcast, id=request.GET.get('broadcast_id'))
        if not (request.user.is_superadmin or bcast.host_id == request.user.id or bcast.course.instructor_id == request.user.id):
            return HttpResponse("Unauthorized", status=403)
        lines = [
            f"[{m.created_at.strftime('%Y-%m-%d %H:%M')}] {'Anonymous' if m.is_anonymous else m.user.username}: {m.message}"
            for m in bcast.chat_messages.filter(is_deleted=False).select_related('user')
        ]
        resp = HttpResponse("\n".join(lines), content_type='text/plain; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="chat-{bcast.room_name}.txt"'
        return resp

    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    bcast = get_object_or_404(Broadcast, id=data.get('broadcast_id'))
    action = data.get('action')
    is_host = (request.user.is_superadmin or bcast.host_id == request.user.id or bcast.course.instructor_id == request.user.id)

    if action == 'raise_hand':
        rh, created = BroadcastRaiseHand.objects.get_or_create(broadcast=bcast, user=request.user, defaults={'is_active': True})
        if not created:
            rh.is_active = not rh.is_active
            rh.save(update_fields=['is_active', 'raised_at'])
        return JsonResponse({'ok': True, 'raised': rh.is_active})

    if action == 'ask_question' and bcast.live_class:
        q_txt = (data.get('question') or '').strip()
        if not q_txt:
            return JsonResponse({'error': 'Question cannot be empty.'}, status=400)
        qna = LiveQNA.objects.create(live_class=bcast.live_class, user=request.user, question_text=q_txt[:400])
        return JsonResponse({'ok': True, 'qna_id': qna.id, 'question': qna.question_text})

    if action == 'answer_qna' and is_host:
        qna = get_object_or_404(LiveQNA, id=data.get('qna_id'), live_class=bcast.live_class)
        qna.answer_text = (data.get('answer') or '').strip()
        qna.is_answered = True
        qna.save(update_fields=['answer_text', 'is_answered'])
        return JsonResponse({'ok': True})

    if action == 'create_poll' and is_host and bcast.live_class:
        opts = [o.strip() for o in (data.get('options') or '').split(',') if o.strip()] if isinstance(data.get('options'), str) else (data.get('options') or [])
        if not data.get('question') or len(opts) < 2:
            return JsonResponse({'error': 'Poll question and at least 2 options required.'}, status=400)
        poll = LivePoll.objects.create(live_class=bcast.live_class, created_by=request.user, question=data.get('question'), options_json=opts)
        return JsonResponse({'ok': True, 'poll_id': poll.id})

    if action == 'vote_poll' and bcast.live_class:
        poll = get_object_or_404(LivePoll, id=data.get('poll_id'), live_class=bcast.live_class)
        LivePollVote.objects.update_or_create(poll=poll, user=request.user, defaults={'selected_option_index': int(data.get('selected_option', 0))})
        return JsonResponse({'ok': True})

    return JsonResponse({'error': 'Invalid interaction action'}, status=400)
