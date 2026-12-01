from django.db import models
from django.conf import settings
from apps.courses.models import Course
from apps.batches.models import Batch

class LiveClass(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        LIVE = 'LIVE', 'Live Now'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    class Provider(models.TextChoices):
        JITSI = 'JITSI', 'Jitsi Meet (WebRTC)'
        LIVEKIT = 'LIVEKIT', 'LiveKit SFU Server'

    title = models.CharField(max_length=200)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='live_classes')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='live_classes')
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hosted_live_classes')
    provider = models.CharField(max_length=20, choices=Provider.choices, default=Provider.JITSI)
    
    scheduled_at = models.DateTimeField()
    duration_minutes = models.PositiveIntegerField(default=60)
    
    room_name = models.CharField(max_length=100, unique=True, help_text="Unique room name for Jitsi/WebRTC")
    meeting_url = models.URLField(blank=True, null=True)
    meeting_password = models.CharField(max_length=50, blank=True, null=True)
    
    agenda = models.TextField(blank=True, null=True)
    instructions = models.TextField(blank=True, null=True)
    
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    actual_started_at = models.DateTimeField(blank=True, null=True)
    actual_ended_at = models.DateTimeField(blank=True, null=True)
    
    is_recorded = models.BooleanField(default=True)
    recording_consent_required = models.BooleanField(default=True)
    recording_retention_days = models.PositiveIntegerField(default=180)
    allow_whiteboard = models.BooleanField(default=True)
    allow_breakout_rooms = models.BooleanField(default=True)
    lecture_notes_summary = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['scheduled_at']

    def __str__(self):
        return f"{self.title} - {self.course.title} ({self.get_status_display()})"

    @property
    def jitsi_url(self):
        domain = getattr(settings, 'JITSI_DOMAIN', 'meet.jit.si')
        return f"https://{domain}/{self.room_name}"


class LiveClassParticipant(models.Model):
    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, related_name='participants')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='attended_live_sessions')
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(blank=True, null=True)
    duration_minutes = models.PositiveIntegerField(default=0)
    is_host = models.BooleanField(default=False)

    class Meta:
        ordering = ['-joined_at']

    def __str__(self):
        return f"{self.user.username} in {self.live_class.title}"


class LectureRecording(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='recordings')
    live_class = models.ForeignKey(LiveClass, on_delete=models.SET_NULL, null=True, blank=True, related_name='recording_files')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='recordings')
    
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    video_url = models.URLField(blank=True, null=True, help_text="Direct link or embed link")
    video_file = models.FileField(upload_to='recordings/', blank=True, null=True)
    thumbnail = models.ImageField(upload_to='recordings/thumbnails/', blank=True, null=True)
    
    duration_minutes = models.PositiveIntegerField(default=45)
    views_count = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    require_enrollment = models.BooleanField(default=True)
    retention_expires_at = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.course.title})"


class LivePoll(models.Model):
    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, related_name='polls')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    question = models.CharField(max_length=255)
    options_json = models.JSONField(default=list, help_text="List of option strings")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Poll: {self.question}"


class LivePollVote(models.Model):
    poll = models.ForeignKey(LivePoll, on_delete=models.CASCADE, related_name='votes')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    selected_option_index = models.PositiveIntegerField()
    voted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('poll', 'user')


class LiveQNA(models.Model):
    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, related_name='qna_items')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    question_text = models.TextField()
    answer_text = models.TextField(blank=True, null=True)
    is_answered = models.BooleanField(default=False)
    upvotes = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-upvotes', 'created_at']


class RecordingConsentLog(models.Model):
    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, related_name='consent_logs')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    consented = models.BooleanField(default=True)
    consented_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('live_class', 'user')


class ClassFeedback(models.Model):
    live_class = models.ForeignKey(LiveClass, on_delete=models.CASCADE, related_name='feedbacks')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    rating = models.PositiveSmallIntegerField(default=5)
    comment = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('live_class', 'student')
