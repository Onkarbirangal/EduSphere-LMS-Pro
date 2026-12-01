import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute, Branch
from apps.courses.models import Course, Lesson
from apps.batches.models import Batch
from apps.live_classes.models import LiveClass, LectureRecording


class RecordingPolicy(models.Model):
    institute = models.OneToOneField(Institute, on_delete=models.CASCADE, related_name='recording_policy')
    auto_record_live = models.BooleanField(default=True)
    require_consent = models.BooleanField(default=True)
    retention_days = models.PositiveIntegerField(default=180)
    max_upload_mb = models.PositiveIntegerField(default=2048, help_text="Max video upload size in MB")
    storage_quota_gb = models.PositiveIntegerField(default=100)
    allowed_qualities = models.CharField(max_length=120, default='240p,360p,480p,720p,1080p')
    attendance_min_percent = models.PositiveIntegerField(default=75, help_text="Minimum watch % required for Present status")
    enable_watermark = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Media Policy: {self.institute.name} ({self.retention_days}d retention)"


class Broadcast(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        LIVE = 'LIVE', 'Broadcasting Live'
        PAUSED = 'PAUSED', 'Paused'
        ENDED = 'ENDED', 'Ended'
        CANCELLED = 'CANCELLED', 'Cancelled'

    class Visibility(models.TextChoices):
        PRIVATE = 'PRIVATE', 'Private (Invite Only)'
        COURSE = 'COURSE', 'Enrolled Course Students'
        BATCH = 'BATCH', 'Specific Batch'
        BRANCH = 'BRANCH', 'Specific Branch'
        PUBLIC_INSTITUTE = 'PUBLIC_INSTITUTE', 'All Institute Members'

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='broadcasts')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='broadcasts')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True)
    live_class = models.OneToOneField(LiveClass, on_delete=models.SET_NULL, null=True, blank=True, related_name='broadcast_session')
    host = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hosted_broadcasts')

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    room_name = models.CharField(max_length=120, unique=True)
    visibility = models.CharField(max_length=25, choices=Visibility.choices, default=Visibility.COURSE)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)

    scheduled_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(blank=True, null=True)
    ended_at = models.DateTimeField(blank=True, null=True)

    hls_stream_path = models.CharField(max_length=255, blank=True, null=True, help_text="Internal LL-HLS stream endpoint")
    max_quality = models.CharField(max_length=15, default='1080p')
    viewer_count = models.PositiveIntegerField(default=0)
    peak_viewers = models.PositiveIntegerField(default=0)

    enable_chat = models.BooleanField(default=True)
    enable_qna = models.BooleanField(default=True)
    enable_polls = models.BooleanField(default=True)
    enable_captions = models.BooleanField(default=False)
    chat_muted = models.BooleanField(default=False)
    announcement_text = models.CharField(max_length=300, blank=True, null=True)
    is_recording_active = models.BooleanField(default=False)
    auto_publish_recording = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-scheduled_at']

    def __str__(self):
        return f"[{self.status}] {self.title} ({self.room_name})"


class LiveEgressJob(models.Model):
    class Status(models.TextChoices):
        RECORDING = 'RECORDING', 'Recording Live Stream'
        STOPPED = 'STOPPED', 'Stopped'
        PROCESSING = 'PROCESSING', 'Processing Recording'
        COMPLETED = 'COMPLETED', 'Saved & Packaged'
        FAILED = 'FAILED', 'Recording Failed'

    broadcast = models.ForeignKey(Broadcast, on_delete=models.CASCADE, related_name='egress_jobs')
    live_class = models.ForeignKey(LiveClass, on_delete=models.SET_NULL, null=True, blank=True, related_name='egress_jobs')
    egress_id = models.CharField(max_length=120, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECORDING)
    output_file = models.FileField(upload_to='recordings/egress/', blank=True, null=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    file_size_bytes = models.BigIntegerField(default=0)
    error_message = models.TextField(blank=True, null=True)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Egress {self.egress_id} ({self.status})"


class VideoAsset(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        UPLOADING = 'UPLOADING', 'Uploading'
        PROCESSING = 'PROCESSING', 'Processing (FFmpeg/HLS)'
        READY = 'READY', 'Ready for Review'
        PUBLISHED = 'PUBLISHED', 'Published'
        UNPUBLISHED = 'UNPUBLISHED', 'Unpublished'
        FAILED = 'FAILED', 'Processing Failed'
        ARCHIVED = 'ARCHIVED', 'Archived'

    asset_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='video_assets')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='video_assets')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='video_assets')
    lesson = models.ForeignKey(Lesson, on_delete=models.SET_NULL, null=True, blank=True, related_name='video_assets')
    recording = models.OneToOneField(LectureRecording, on_delete=models.SET_NULL, null=True, blank=True, related_name='video_asset')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='uploaded_videos')

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    subject_name = models.CharField(max_length=120, blank=True, null=True)
    chapter_name = models.CharField(max_length=120, blank=True, null=True)
    tags = models.CharField(max_length=255, blank=True, null=True)

    source_file = models.FileField(upload_to='videos/sources/', blank=True, null=True)
    hls_manifest_path = models.CharField(max_length=300, blank=True, null=True, help_text="Relative path inside MEDIA_ROOT to master.m3u8")
    thumbnail = models.ImageField(upload_to='videos/thumbnails/', blank=True, null=True)

    duration_seconds = models.PositiveIntegerField(default=600)
    file_size_bytes = models.BigIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PUBLISHED)
    allow_download = models.BooleanField(default=False)
    download_expires_at = models.DateTimeField(blank=True, null=True)
    access_expires_at = models.DateTimeField(blank=True, null=True)

    transcript_text = models.TextField(blank=True, null=True)
    ai_summary = models.TextField(blank=True, null=True)
    ai_revision_notes = models.TextField(blank=True, null=True)
    ai_flashcards_json = models.JSONField(default=list, blank=True)
    ai_quiz_json = models.JSONField(default=list, blank=True)
    ai_approved_by_teacher = models.BooleanField(default=False)
    views_count = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['course', 'status']),
            models.Index(fields=['institute', 'status']),
        ]

    def __str__(self):
        return f"{self.title} ({self.get_status_display()})"

    @property
    def duration_formatted(self):
        mins, secs = divmod(self.duration_seconds, 60)
        hrs, mins = divmod(mins, 60)
        return f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"

    @property
    def thumbnail_url(self):
        if self.thumbnail and hasattr(self.thumbnail, 'url'):
            return self.thumbnail.url
        return '/static/images/course-default.jpg'


class VideoProcessingJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = 'QUEUED', 'Queued'
        RUNNING = 'RUNNING', 'Processing'
        COMPLETED = 'COMPLETED', 'Completed'
        FAILED = 'FAILED', 'Failed'

    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='processing_jobs')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    ffmpeg_available = models.BooleanField(default=False)
    tasks_summary = models.TextField(blank=True, null=True)
    error_log = models.TextField(blank=True, null=True)
    retry_count = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class VideoRendition(models.Model):
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='renditions')
    quality_label = models.CharField(max_length=20, help_text="e.g. 1080p, 720p, 480p, 360p, 240p, Original")
    bitrate_kbps = models.PositiveIntegerField(default=1200)
    relative_path = models.CharField(max_length=300)
    is_hls = models.BooleanField(default=False)
    file_size_bytes = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('video_asset', 'quality_label')


class VideoSubtitle(models.Model):
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='subtitles')
    language_code = models.CharField(max_length=10, default='en')
    label = models.CharField(max_length=50, default='English')
    vtt_file = models.FileField(upload_to='videos/subtitles/', blank=True, null=True)
    vtt_content = models.TextField(blank=True, null=True, help_text="WebVTT formatted cues")

    class Meta:
        unique_together = ('video_asset', 'language_code')


class VideoChapter(models.Model):
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='chapters')
    title = models.CharField(max_length=200)
    start_seconds = models.PositiveIntegerField(default=0)
    order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['start_seconds', 'order']


class VideoProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='video_progress')
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='viewer_progress')
    last_position_seconds = models.PositiveIntegerField(default=0)
    watched_seconds = models.PositiveIntegerField(default=0)
    completed_percentage = models.PositiveIntegerField(default=0)
    is_completed = models.BooleanField(default=False)
    replay_count = models.PositiveIntegerField(default=0)
    last_watched_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'video_asset')
        ordering = ['-last_watched_at']


class VideoPlaybackEvent(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='playback_events')
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='playback_events')
    event_type = models.CharField(max_length=25, choices=[
        ('PLAY', 'Play'), ('PAUSE', 'Pause'), ('SEEK', 'Seek'),
        ('HEARTBEAT', 'Heartbeat'), ('ENDED', 'Ended'), ('ERROR', 'Playback Error')
    ])
    position_seconds = models.PositiveIntegerField(default=0)
    delta_watched_seconds = models.PositiveIntegerField(default=0)
    quality = models.CharField(max_length=20, default='Auto')
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['video_asset', 'created_at'])]


class VideoNote(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='video_notes')
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='student_notes')
    timestamp_seconds = models.PositiveIntegerField(default=0)
    content = models.TextField()
    is_bookmark = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp_seconds', '-created_at']


class VideoCheckpointQuestion(models.Model):
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='checkpoint_questions')
    timestamp_seconds = models.PositiveIntegerField(default=60)
    question_text = models.CharField(max_length=255)
    options_json = models.JSONField(default=list, help_text="List of {text, is_correct}")
    explanation = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['timestamp_seconds']


class PlaybackAccessLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='access_logs')
    token_id = models.CharField(max_length=80)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    expires_at = models.DateTimeField()
    issued_at = models.DateTimeField(auto_now_add=True)


class StreamQualityMetric(models.Model):
    broadcast = models.ForeignKey(Broadcast, on_delete=models.CASCADE, null=True, blank=True, related_name='quality_metrics')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    bitrate_kbps = models.PositiveIntegerField(default=1500)
    latency_ms = models.PositiveIntegerField(default=80)
    packet_loss_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    recorded_at = models.DateTimeField(auto_now_add=True)


class LiveChatMessage(models.Model):
    broadcast = models.ForeignKey(Broadcast, on_delete=models.CASCADE, null=True, blank=True, related_name='chat_messages')
    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, null=True, blank=True, related_name='chat_messages')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    message = models.TextField()
    is_pinned = models.BooleanField(default=False)
    is_deleted = models.BooleanField(default=False)
    is_anonymous = models.BooleanField(default=False)
    reaction_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_pinned', 'created_at']


class SavedLecture(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_lectures')
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='saved_by_users')
    is_saved = models.BooleanField(default=True)
    is_favorite = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'video_asset')
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.user.username} saved {self.video_asset.title}"


class VideoPlaylist(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='video_playlists')
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True, null=True)
    is_public = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.user.username})"


class VideoPlaylistItem(models.Model):
    playlist = models.ForeignKey(VideoPlaylist, on_delete=models.CASCADE, related_name='items')
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='playlist_entries')
    order = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('playlist', 'video_asset')
        ordering = ['order', 'added_at']


class VideoDownloadToken(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='video_download_tokens')
    video_asset = models.ForeignKey(VideoAsset, on_delete=models.CASCADE, related_name='download_tokens')
    token = models.CharField(max_length=80, unique=True)
    expires_at = models.DateTimeField()
    downloaded_at = models.DateTimeField(blank=True, null=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class BroadcastRaiseHand(models.Model):
    broadcast = models.ForeignKey(Broadcast, on_delete=models.CASCADE, related_name='raised_hands')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='raised_hands')
    is_active = models.BooleanField(default=True)
    raised_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('broadcast', 'user')
        ordering = ['-raised_at']
