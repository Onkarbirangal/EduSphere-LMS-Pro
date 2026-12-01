import json
from django.test import TestCase, Client, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User
from apps.institutes.models import Institute
from apps.courses.models import Course, CourseCategory, CourseSection, Lesson
from apps.enrollments.models import Enrollment
from apps.live_classes.models import LiveClass
from apps.attendance.models import AttendanceRecord
from apps.streaming.models import (
    RecordingPolicy, Broadcast, LiveEgressJob, VideoAsset,
    VideoProgress, VideoNote, LiveChatMessage
)
from apps.streaming.services import SignedMediaService, LiveKitEngine, VideoAIIntelligenceService


class NativeStreamingPlatformTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.inst = Institute.objects.create(name="Stream Academy", code="STRM", slug="strm", email="s@strm.in", phone="999", address="Pune")
        self.other_inst = Institute.objects.create(name="Other Inst", code="OTH", slug="oth", email="o@oth.in", phone="888", address="Mumbai")
        self.policy = RecordingPolicy.objects.create(institute=self.inst, attendance_min_percent=75, max_upload_mb=500)

        self.admin = User.objects.create_superuser(username="strm_admin", email="a@strm.in", password="pw", role=User.Roles.SUPER_ADMIN, institute=self.inst)
        self.teacher = User.objects.create_user(username="strm_teach", email="t@strm.in", password="pw", role=User.Roles.TEACHER, institute=self.inst)
        self.student = User.objects.create_user(username="strm_stud", email="st@strm.in", password="pw", role=User.Roles.STUDENT, institute=self.inst)
        self.outsider = User.objects.create_user(username="strm_out", email="out@oth.in", password="pw", role=User.Roles.STUDENT, institute=self.other_inst)

        self.cat = CourseCategory.objects.create(name="Streaming Tech", slug="streaming-tech")
        self.course = Course.objects.create(
            title="Native Streaming Engineering", slug="native-streaming", category=self.cat,
            instructor=self.teacher, institute=self.inst, short_description="HLS + LiveKit", description="No YouTube"
        )
        self.sec = CourseSection.objects.create(course=self.course, title="Section 1", order=1)
        self.lesson = Lesson.objects.create(section=self.sec, title="Django Middleware Explained", order=1, lesson_type=Lesson.LessonType.VIDEO)

    def test_studio_broadcast_egress_recording_and_vod_pipeline(self):
        self.client.force_login(self.teacher)
        res = self.client.post('/studio/', {
            'action': 'create_broadcast',
            'title': 'Live Studio Broadcast 1',
            'course_id': self.course.id,
            'visibility': 'COURSE',
            'max_quality': '1080p',
            'is_recorded': 'on',
            'go_live_now': '1',
            'enable_chat': 'on',
        })
        self.assertEqual(res.status_code, 302)
        bcast = Broadcast.objects.get(title='Live Studio Broadcast 1')
        self.assertEqual(bcast.status, Broadcast.Status.LIVE)

        res_studio = self.client.get('/studio/')
        self.assertEqual(res_studio.status_code, 200)

        # Start and Stop Egress recording
        self.client.post(f'/studio/{bcast.room_name}/', {'action': 'start_recording'})
        self.assertTrue(LiveEgressJob.objects.filter(broadcast=bcast, status=LiveEgressJob.Status.RECORDING).exists())

        self.client.post(f'/studio/{bcast.room_name}/', {'action': 'end_broadcast'})
        bcast.refresh_from_db()
        self.assertEqual(bcast.status, Broadcast.Status.ENDED)
        self.assertTrue(VideoAsset.objects.filter(course=self.course, title__icontains='Live Studio Broadcast 1').exists())

    def test_live_watch_enrollment_gate_no_secrets_and_no_youtube(self):
        lc = LiveClass.objects.create(title="Live Class X", course=self.course, instructor=self.teacher, scheduled_at=timezone.now(), room_name="room-x-99", duration_minutes=60)
        bcast = Broadcast.objects.create(institute=self.inst, course=self.course, live_class=lc, host=self.teacher, title="Live Class X", room_name="room-x-99", status=Broadcast.Status.LIVE)

        # Unenrolled outsider cannot enter
        self.client.force_login(self.outsider)
        res_denied = self.client.get('/live/watch/room-x-99/')
        self.assertEqual(res_denied.status_code, 302)

        # Enroll student & verify access + zero YouTube / zero secret leakage
        Enrollment.objects.create(user=self.student, course=self.course, status=Enrollment.Status.ACTIVE)
        self.client.force_login(self.student)
        res_ok = self.client.get('/live/watch/room-x-99/')
        self.assertEqual(res_ok.status_code, 200)
        html = res_ok.content.decode('utf-8').lower()
        self.assertNotIn('youtube.com', html)
        self.assertNotIn('meet.jit.si', html)
        self.assertNotIn('rzp_test', html)

        # Eligible attendance rule: 52/60 mins -> PRESENT, 10/60 mins -> ABSENT
        res_att_low = self.client.post('/api/v1/streaming/attendance/', {'live_class_id': lc.id, 'watched_seconds': 600})
        self.assertEqual(res_att_low.json()['status'], AttendanceRecord.Status.ABSENT)
        res_att_ok = self.client.post('/api/v1/streaming/attendance/', {'live_class_id': lc.id, 'watched_seconds': 3120})
        self.assertEqual(res_att_ok.json()['status'], AttendanceRecord.Status.PRESENT)

    def test_video_upload_signed_range_stream_notes_progress_and_ai_search(self):
        Enrollment.objects.create(user=self.student, course=self.course, status=Enrollment.Status.ACTIVE)
        self.client.force_login(self.teacher)
        fake_mp4 = SimpleUploadedFile("lecture_demo.mp4", b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" * 10, content_type="video/mp4")
        res_up = self.client.post('/teacher/videos/', {
            'action': 'upload_video',
            'title': 'Django Middleware Deep Dive',
            'course_id': self.course.id,
            'duration_minutes': '10',
            'video_file': fake_mp4,
            'description': 'Middleware pipeline explained'
        })
        self.assertEqual(res_up.status_code, 302)
        asset = VideoAsset.objects.get(title='Django Middleware Deep Dive')
        asset.lesson = self.lesson
        asset.transcript_text = "00:00 Intro\n04:20 Explain Django middleware execution order"
        asset.save()

        # Outsider blocked
        allowed_out, _ = SignedMediaService.can_access_video(self.outsider, asset)
        self.assertFalse(allowed_out)

        # Enrolled student opens /watch/<id>/ & course player
        self.client.force_login(self.student)
        res_watch = self.client.get(f'/watch/{asset.id}/')
        self.assertEqual(res_watch.status_code, 200)
        self.assertNotIn('youtube.com', res_watch.content.decode('utf-8').lower())

        # Signed proxy byte-range stream check
        tok = SignedMediaService.issue_playback_token(self.student, asset)
        res_stream = self.client.get(f'/streaming/media/{tok}/', HTTP_RANGE='bytes=0-15')
        self.assertEqual(res_stream.status_code, 206)

        # Invalid/expired token blocked
        res_bad = self.client.get('/streaming/media/invalid_token_abc/')
        self.assertEqual(res_bad.status_code, 403)

        # Heartbeat progress & notes API
        res_prog = self.client.post('/api/v1/streaming/progress/', json.dumps({'video_id': asset.id, 'position_seconds': 580, 'delta_seconds': 30, 'event_type': 'ENDED'}), content_type='application/json')
        self.assertTrue(res_prog.json()['is_completed'])
        res_note = self.client.post('/api/v1/streaming/note/', json.dumps({'video_id': asset.id, 'timestamp_seconds': 260, 'content': 'Important middleware note'}), content_type='application/json')
        self.assertTrue(res_note.json()['ok'])
        self.assertTrue(VideoNote.objects.filter(user=self.student, timestamp_seconds=260).exists())

        # AI transcript search timestamp match
        hits = VideoAIIntelligenceService.search_transcripts(self.student, "Django middleware")
        self.assertTrue(len(hits) > 0)
        self.assertEqual(hits[0]['timestamp_seconds'], 260)

    @override_settings(LIVEKIT_WEBHOOK_SECRET='lk_secret_test')
    def test_livekit_webhook_signature_and_admin_control_center(self):
        import jwt as pyjwt
        res_fail = self.client.post('/api/v1/streaming/livekit/webhook/', data=b'{}', content_type='application/json', HTTP_AUTHORIZATION='Bearer bad')
        self.assertEqual(res_fail.status_code, 403)

        good_jwt = pyjwt.encode({'iss': 'livekit'}, 'lk_secret_test', algorithm='HS256')
        res_ok = self.client.post('/api/v1/streaming/livekit/webhook/', data=json.dumps({'event': 'room_started'}).encode(), content_type='application/json', HTTP_AUTHORIZATION=f'Bearer {good_jwt}')
        self.assertEqual(res_ok.status_code, 200)

        self.client.force_login(self.admin)
        res_adm = self.client.get('/admin-portal/videos/')
        self.assertEqual(res_adm.status_code, 200)

    def test_v9_teacher_authorization_library_download_interactions_and_ai_approval(self):
        from apps.accounts.models import User
        from apps.streaming.models import Broadcast, SavedLecture, VideoPlaylist, VideoProgress
        from django.core.files.uploadedfile import SimpleUploadedFile

        # 1. Enroll self.student & verify unauthorized teacher cannot launch broadcast on self.course
        Enrollment.objects.create(user=self.student, course=self.course, status=Enrollment.Status.ACTIVE)
        other_teacher = User.objects.create_user(username='other_teach', password='p', role=User.Roles.TEACHER, institute=self.inst)
        self.client.force_login(other_teacher)
        self.client.post('/studio/', {'action': 'create_broadcast', 'title': 'Hijack Lecture', 'course_id': self.course.id, 'go_live_now': '1'})
        self.assertFalse(Broadcast.objects.filter(title='Hijack Lecture').exists())

        # 2. Authorized teacher launches live broadcast -> student receives notification
        self.client.force_login(self.teacher)
        self.client.post('/studio/', {
            'action': 'create_broadcast', 'title': 'V9 Live Lecture',
            'course_id': self.course.id, 'is_recorded': 'on', 'go_live_now': '1'
        })
        bcast = Broadcast.objects.get(title='V9 Live Lecture')
        self.assertEqual(bcast.status, Broadcast.Status.LIVE)
        self.assertTrue(bcast.is_recording_active)

        # 3. Live interactions: Raise Hand, Q&A, Poll, Chat Mute
        self.client.force_login(self.student)
        rh = self.client.post('/api/v1/streaming/interaction/', json.dumps({'broadcast_id': bcast.id, 'action': 'raise_hand'}), content_type='application/json')
        self.assertTrue(rh.json()['raised'])
        qna = self.client.post('/api/v1/streaming/interaction/', json.dumps({'broadcast_id': bcast.id, 'action': 'ask_question', 'question': 'What is ORM?'}), content_type='application/json')
        self.assertTrue(qna.json()['ok'])

        self.client.force_login(self.teacher)
        self.client.post(f'/studio/{bcast.room_name}/', {'action': 'toggle_chat_mute'})
        bcast.refresh_from_db()
        self.assertTrue(bcast.chat_muted)

        self.client.force_login(self.student)
        muted_chat = self.client.post('/api/v1/streaming/chat/', json.dumps({'broadcast_id': bcast.id, 'message': 'Blocked'}), content_type='application/json')
        self.assertEqual(muted_chat.status_code, 403)

        # 4. Upload video, test Save/Favorite/Playlist/Complete & Download gate
        self.client.force_login(self.teacher)
        fake_mp4 = SimpleUploadedFile('v9_lec.mp4', b'0000ftypisom' + b'\x00' * 128, content_type='video/mp4')
        self.client.post('/teacher/videos/', {'action': 'upload_video', 'title': 'V9 VOD Lecture', 'course_id': self.course.id, 'duration_minutes': '5', 'video_file': fake_mp4})
        asset = VideoAsset.objects.get(title='V9 VOD Lecture')

        # AI Study Pack requires teacher approval
        self.client.post('/teacher/videos/', {'action': 'generate_ai_pack', 'asset_id': asset.id})
        asset.refresh_from_db()
        self.assertFalse(asset.ai_approved_by_teacher)
        self.client.post('/teacher/videos/', {'action': 'approve_ai_pack', 'asset_id': asset.id})
        asset.refresh_from_db()
        self.assertTrue(asset.ai_approved_by_teacher)

        # Download blocked while allow_download=False, allowed after toggle
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f'/streaming/download/{asset.id}/').status_code, 403)
        self.client.force_login(self.teacher)
        self.client.post('/teacher/videos/', {'action': 'toggle_download', 'asset_id': asset.id})
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f'/streaming/download/{asset.id}/').status_code, 200)

        # Save, Favorite, Playlist, Mark Completed
        self.client.post('/api/v1/streaming/save/', json.dumps({'video_id': asset.id, 'mode': 'save'}), content_type='application/json')
        self.client.post('/api/v1/streaming/save/', json.dumps({'video_id': asset.id, 'mode': 'favorite'}), content_type='application/json')
        self.assertTrue(SavedLecture.objects.filter(user=self.student, video_asset=asset, is_saved=True, is_favorite=True).exists())

        pl = self.client.post('/api/v1/streaming/playlist/', json.dumps({'action': 'create', 'title': 'Exam Revision', 'video_id': asset.id}), content_type='application/json')
        self.assertTrue(VideoPlaylist.objects.filter(id=pl.json()['playlist_id'], user=self.student).exists())

        self.client.post('/api/v1/streaming/complete/', json.dumps({'video_id': asset.id}), content_type='application/json')
        self.assertTrue(VideoProgress.objects.get(user=self.student, video_asset=asset).is_completed)

        # Watch hub tabs render 200
        self.assertEqual(self.client.get('/watch/?tab=saved').status_code, 200)
        self.assertEqual(self.client.get('/watch/?tab=downloadable').status_code, 200)

    def test_end_to_end_teacher_live_to_student_recording_replay_workflow(self):
        from apps.communication.models import Notification
        from apps.live_classes.models import LectureRecording

        Enrollment.objects.create(user=self.student, course=self.course, status=Enrollment.Status.ACTIVE)

        # 1. Teacher launches one-click live lecture with auto-record & auto-publish
        self.client.force_login(self.teacher)
        self.client.post('/studio/', {
            'action': 'create_broadcast',
            'title': 'E2E Live & Replay Lecture',
            'course_id': self.course.id,
            'is_recorded': 'on',
            'auto_publish': 'on',
            'enable_chat': 'on',
            'go_live_now': '1',
        })
        bcast = Broadcast.objects.get(title='E2E Live & Replay Lecture')
        self.assertEqual(bcast.status, Broadcast.Status.LIVE)
        self.assertTrue(bcast.is_recording_active)
        self.assertTrue(Notification.objects.filter(user=self.student, title__icontains='Live Now').exists())

        # 2. Student joins live watch room inside EduSphere (no YouTube) + chats + attendance
        self.client.force_login(self.student)
        res_room = self.client.get(f'/live/watch/{bcast.room_name}/')
        self.assertEqual(res_room.status_code, 200)
        body = res_room.content.decode('utf-8').lower()
        self.assertNotIn('youtube.com', body)
        self.assertNotIn('youtu.be', body)

        chat_res = self.client.post('/api/v1/streaming/chat/', json.dumps({'broadcast_id': bcast.id, 'message': 'Present in live class!'}), content_type='application/json')
        self.assertTrue(chat_res.json()['ok'])

        att_res = self.client.post('/api/v1/streaming/attendance/', json.dumps({'live_class_id': bcast.live_class_id, 'watched_seconds': 3000}), content_type='application/json')
        self.assertEqual(att_res.json()['status'], AttendanceRecord.Status.PRESENT)

        # 3. Teacher ends live lecture with recorded MP4 -> recording finalized & published
        self.client.force_login(self.teacher)
        rec_blob = SimpleUploadedFile('e2e_recording.mp4', b'0000ftypisom' + b'\x00' * 256, content_type='video/mp4')
        self.client.post(f'/studio/{bcast.room_name}/', {'action': 'end_broadcast', 'recorded_blob': rec_blob})
        bcast.refresh_from_db()
        self.assertEqual(bcast.status, Broadcast.Status.ENDED)
        self.assertFalse(bcast.is_recording_active)

        rec = LectureRecording.objects.get(live_class=bcast.live_class)
        asset = VideoAsset.objects.get(recording=rec)
        self.assertEqual(asset.status, VideoAsset.Status.PUBLISHED)
        self.assertTrue(Notification.objects.filter(user=self.student, title__icontains='Replay Ready').exists())

        # 4. Student opens Video Library -> replays recording inside EduSphere -> bookmarks & completes
        self.client.force_login(self.student)
        self.assertEqual(self.client.get('/watch/?tab=recordings').status_code, 200)
        res_watch = self.client.get(f'/watch/{asset.id}/')
        self.assertEqual(res_watch.status_code, 200)
        self.assertNotIn('youtube.com', res_watch.content.decode('utf-8').lower())

        tok = SignedMediaService.issue_playback_token(self.student, asset)
        res_stream = self.client.get(f'/streaming/media/{tok}/', HTTP_RANGE='bytes=0-31')
        self.assertEqual(res_stream.status_code, 206)

        self.client.post('/api/v1/streaming/note/', json.dumps({'video_id': asset.id, 'timestamp_seconds': 45, 'content': 'Replay key point', 'is_bookmark': True}), content_type='application/json')
        self.assertTrue(VideoNote.objects.filter(user=self.student, video_asset=asset, is_bookmark=True).exists())

        prog_res = self.client.post('/api/v1/streaming/progress/', json.dumps({'video_id': asset.id, 'position_seconds': asset.duration_seconds, 'delta_seconds': 30, 'event_type': 'ENDED'}), content_type='application/json')
        self.assertTrue(prog_res.json()['is_completed'])
