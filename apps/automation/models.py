from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute

class AutomationRule(models.Model):
    class TriggerEvent(models.TextChoices):
        STUDENT_REGISTERED = 'STUDENT_REGISTERED', 'Student Registration'
        PAYMENT_SUCCESS = 'PAYMENT_SUCCESS', 'Payment Successful'
        PAYMENT_FAILED = 'PAYMENT_FAILED', 'Payment Failed'
        COURSE_ENROLLED = 'COURSE_ENROLLED', 'New Course Enrollment'
        LIVE_CLASS_SCHEDULED = 'LIVE_CLASS_SCHEDULED', 'Live Class Scheduled'
        LIVE_CLASS_RESCHEDULED = 'LIVE_CLASS_RESCHEDULED', 'Live Class Rescheduled'
        ASSIGNMENT_DEADLINE = 'ASSIGNMENT_DEADLINE', 'Assignment Deadline Approaching'
        EXAM_ANNOUNCED = 'EXAM_ANNOUNCED', 'Examination Announced'
        LOW_ATTENDANCE = 'LOW_ATTENDANCE', 'Low Attendance Alert (<75%)'
        COURSE_COMPLETED = 'COURSE_COMPLETED', 'Course Completed'
        SUBSCRIPTION_EXPIRY = 'SUBSCRIPTION_EXPIRY', 'SaaS Subscription Expiring'

    class ActionType(models.TextChoices):
        SEND_NOTIFICATION = 'SEND_NOTIFICATION', 'Create In-App Notification'
        SEND_EMAIL = 'SEND_EMAIL', 'Send Automated Email'
        SEND_SMS = 'SEND_SMS', 'Send SMS Dispatch'
        SEND_PUSH = 'SEND_PUSH', 'Send Web Push Alert'
        SEND_WHATSAPP = 'SEND_WHATSAPP', 'WhatsApp Business API Alert'
        CREATE_TASK = 'CREATE_TASK', 'Create Follow-Up Task'
        GENERATE_REPORT = 'GENERATE_REPORT', 'Generate Summary Log'
        AWARD_POINTS = 'AWARD_POINTS', 'Award Gamification Points'

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='automation_rules')
    name = models.CharField(max_length=200)
    trigger_event = models.CharField(max_length=35, choices=TriggerEvent.choices)
    action_type = models.CharField(max_length=30, choices=ActionType.choices, default=ActionType.SEND_NOTIFICATION)
    action_config = models.JSONField(default=dict, help_text="Template title, message, target_role, points")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['trigger_event', 'name']

    def __str__(self):
        return f"Rule: {self.name} ({self.get_trigger_event_display()} -> {self.get_action_type_display()})"


class AutomationExecution(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        SUCCESS = 'SUCCESS', 'Success'
        FAILED = 'FAILED', 'Failed'
        SKIPPED_DUPLICATE = 'SKIPPED_DUPLICATE', 'Skipped (Idempotent Duplicate)'

    rule = models.ForeignKey(AutomationRule, on_delete=models.CASCADE, related_name='executions')
    idempotency_key = models.CharField(max_length=150, unique=True)
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    payload_json = models.JSONField(default=dict)
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=1)
    error_message = models.TextField(blank=True, null=True)
    executed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-executed_at']

    def __str__(self):
        return f"Exec [{self.status}] {self.rule.name} ({self.idempotency_key[:30]})"


class NotificationPreference(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notification_preferences')
    in_app_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=True)
    sms_enabled = models.BooleanField(default=False)
    push_enabled = models.BooleanField(default=True)
    whatsapp_enabled = models.BooleanField(default=False)
    exam_reminders = models.BooleanField(default=True)
    fee_reminders = models.BooleanField(default=True)
    class_reminders = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"NotifPrefs: {self.user.username}"
