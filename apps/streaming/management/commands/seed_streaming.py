import os
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User
from apps.institutes.models import Institute
from apps.courses.models import Course, Lesson
from apps.live_classes.models import LiveClass, LectureRecording
from apps.streaming.models import (
    RecordingPolicy, Broadcast, VideoAsset, VideoChapter, VideoCheckpointQuestion
)
from apps.streaming.services import VideoProcessingEngine


class Command(BaseCommand):
    help = 'Seeds native streaming broadcasts, VOD assets, checkpoints, and cleans legacy external URLs.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding EduSphere Native Streaming & VOD Platform...")
        inst = Institute.objects.first()
        teacher = User.objects.filter(username='teacher').first() or User.objects.filter(is_superuser=True).first()
        course = Course.objects.first()

        if inst:
            RecordingPolicy.objects.get_or_create(
                institute=inst,
                defaults={'auto_record_live': True, 'attendance_min_percent': 75, 'enable_watermark': True}
            )

        # Clean any legacy external youtube URLs from seeded DB records
        Lesson.objects.filter(video_url__icontains='youtube').update(video_url='')
        LectureRecording.objects.filter(video_url__icontains='youtube').update(video_url='')

        if course and teacher:
            lc, _ = LiveClass.objects.get_or_create(
                room_name='edusphere-native-studio-2027',
                defaults={
                    'title': 'Django Architecture & Live Streaming Deep Dive',
                    'course': course,
                    'instructor': teacher,
                    'provider': LiveClass.Provider.LIVEKIT,
                    'scheduled_at': timezone.now() + timedelta(hours=2),
                    'duration_minutes': 60,
                    'is_recorded': True,
                }
            )
            bcast, _ = Broadcast.objects.get_or_create(
                room_name=lc.room_name,
                defaults={
                    'institute': inst,
                    'course': course,
                    'live_class': lc,
                    'host': teacher,
                    'title': lc.title,
                    'description': 'Interactive LiveKit broadcast inside EduSphere Native Studio.',
                    'status': Broadcast.Status.LIVE,
                    'started_at': timezone.now(),
                    'max_quality': '1080p'
                }
            )

            # Create a minimal valid MP4 container box (ftyp + moov header bytes) for local byte-range & Video.js testing
            sample_mp4_bytes = (
                b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom'
                b'\x00\x00\x00\x08free'
                b'\x00\x00\x00\x1cmoov\x00\x00\x00\x14mvhd\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x03\xe8'
            )

            first_lesson = Lesson.objects.filter(section__course=course).first()
            asset, created = VideoAsset.objects.get_or_create(
                title='Lecture 1: Django ORM, Middleware & Native Video Architecture',
                course=course,
                defaults={
                    'institute': inst,
                    'lesson': first_lesson,
                    'uploaded_by': teacher,
                    'subject_name': 'Backend Engineering',
                    'chapter_name': 'Module 1: Core Architecture',
                    'tags': 'django,middleware,orm,streaming',
                    'duration_seconds': 1800,
                    'status': VideoAsset.Status.PUBLISHED,
                    'transcript_text': (
                        "00:00 Welcome to EduSphere Native Video Platform.\n"
                        "03:20 Explain Django middleware request/response lifecycle and tenant isolation.\n"
                        "12:45 Database indexing, QuerySet optimization, and Video.js HLS playback."
                    ),
                }
            )
            if created or not asset.source_file:
                asset.source_file.save('sample_edusphere_lecture.mp4', ContentFile(sample_mp4_bytes), save=True)
                VideoProcessingEngine.process_video_asset(asset.id)

            VideoCheckpointQuestion.objects.get_or_create(
                video_asset=asset,
                timestamp_seconds=15,
                defaults={
                    'question_text': 'Where does EduSphere authenticate and sign short-lived LiveKit & video playback tokens?',
                    'options_json': [
                        {'text': 'Strictly on the Django Backend Server', 'is_correct': True},
                        {'text': 'Hardcoded in public browser JavaScript', 'is_correct': False},
                    ],
                    'explanation': 'API secrets must never be exposed to browsers; Django issues short-lived signed JWTs.'
                }
            )

        self.stdout.write(self.style.SUCCESS("Native Streaming & VOD Platform seeded cleanly!"))
