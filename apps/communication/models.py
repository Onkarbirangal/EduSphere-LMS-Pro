from django.db import models
from django.conf import settings
from apps.courses.models import Course

class Notification(models.Model):
    class NotificationType(models.TextChoices):
        INFO = 'INFO', 'Information'
        SUCCESS = 'SUCCESS', 'Success'
        WARNING = 'WARNING', 'Warning'
        DANGER = 'DANGER', 'Critical / Alert'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(max_length=15, choices=NotificationType.choices, default=NotificationType.INFO)
    link_url = models.CharField(max_length=255, blank=True, null=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Notification for {self.user.username}: {self.title}"


class DirectMessage(models.Model):
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sent_messages')
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='received_messages')
    subject = models.CharField(max_length=200)
    body = models.TextField()
    is_read = models.BooleanField(default=False)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-sent_at']

    def __str__(self):
        return f"Msg from {self.sender.username} to {self.recipient.username}: {self.subject}"


class CourseDiscussion(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='discussions')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='discussions')
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='replies')
    title = models.CharField(max_length=255, blank=True, null=True)
    content = models.TextField()
    upvotes_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.user.username} on {self.course.title}: {self.content[:40]}"


class SupportTicket(models.Model):
    class Category(models.TextChoices):
        TECHNICAL = 'TECHNICAL', 'Technical / Platform Issue'
        ACADEMIC = 'ACADEMIC', 'Academic / Course Query'
        PAYMENT = 'PAYMENT', 'Billing / Razorpay Payment'
        GENERAL = 'GENERAL', 'General Inquiry'

    class Priority(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        URGENT = 'URGENT', 'Urgent'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        RESOLVED = 'RESOLVED', 'Resolved'
        CLOSED = 'CLOSED', 'Closed'

    ticket_id = models.CharField(max_length=50, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_tickets')
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.GENERAL)
    priority = models.CharField(max_length=15, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    
    subject = models.CharField(max_length=255)
    message = models.TextField()
    resolution_notes = models.TextField(blank=True, null=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_tickets')
    response_deadline = models.DateTimeField(blank=True, null=True)
    first_responded_at = models.DateTimeField(blank=True, null=True)
    resolved_at = models.DateTimeField(blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Ticket #{self.ticket_id} ({self.get_status_display()}): {self.subject}"


class MessageThread(models.Model):
    class ThreadType(models.TextChoices):
        DIRECT = 'DIRECT', 'Direct Message'
        BATCH_GROUP = 'BATCH_GROUP', 'Batch Group Chat'
        DOUBT_SOLVING = 'DOUBT_SOLVING', 'Doubt Solving Thread'

    title = models.CharField(max_length=200, blank=True, null=True)
    thread_type = models.CharField(max_length=20, choices=ThreadType.choices, default=ThreadType.DIRECT)
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='message_threads')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    is_locked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return self.title or f"Thread #{self.id} ({self.thread_type})"


class Message(models.Model):
    thread = models.ForeignKey(MessageThread, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='thread_messages')
    body = models.TextField()
    attachment = models.FileField(upload_to='messages/attachments/', blank=True, null=True)
    is_flagged_abuse = models.BooleanField(default=False)
    abuse_reason = models.CharField(max_length=255, blank=True, null=True)
    is_deleted_by_mod = models.BooleanField(default=False)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sent_at']

    def __str__(self):
        return f"{self.sender.username}: {self.body[:40]}"


class UserBlock(models.Model):
    blocker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='blocked_users')
    blocked = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='blocked_by')
    reason = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('blocker', 'blocked')


class FAQItem(models.Model):
    category = models.CharField(max_length=100, default='General')
    question = models.CharField(max_length=255)
    answer = models.TextField()
    language = models.CharField(max_length=10, default='en')
    order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.question


class KnowledgeBaseArticle(models.Model):
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=260, unique=True)
    category = models.CharField(max_length=100, default='Platform Guide')
    content = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    views_count = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class PushSubscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='push_subscriptions')
    endpoint = models.URLField(max_length=500, unique=True)
    p256dh = models.CharField(max_length=255, blank=True, null=True)
    auth_key = models.CharField(max_length=255, blank=True, null=True)
    consent_granted = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Push Sub for {self.user.username}"


class DeviceRegistration(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='registered_devices')
    device_token = models.CharField(max_length=255, unique=True)
    platform = models.CharField(max_length=30, choices=[('WEB_PWA', 'Web PWA'), ('ANDROID', 'Android'), ('IOS', 'iOS')], default='WEB_PWA')
    device_name = models.CharField(max_length=120, blank=True, null=True)
    last_active = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.username} ({self.platform})"


class HelpTutorial(models.Model):
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=100, default='Getting Started')
    summary = models.TextField()
    steps_markdown = models.TextField(blank=True, null=True)
    video_asset = models.ForeignKey(
        'streaming.VideoAsset',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='help_tutorials'
    )
    target_role = models.CharField(max_length=40, default='ALL')
    language = models.CharField(max_length=10, default='en')
    order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.title} ({self.target_role})"
