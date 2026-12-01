import uuid
from django.db import models
from django.conf import settings
from apps.institutes.models import Institute, Branch


class CampusEvent(models.Model):
    class EventCategory(models.TextChoices):
        WORKSHOP = 'WORKSHOP', 'Hands-On Workshop'
        SEMINAR = 'SEMINAR', 'Seminar'
        WEBINAR = 'WEBINAR', 'Live Webinar'
        COMPETITION = 'COMPETITION', 'Technical / Coding Competition'
        CONFERENCE = 'CONFERENCE', 'Annual Tech Conference'

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='campus_events')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=EventCategory.choices, default=EventCategory.WORKSHOP)
    speaker_name = models.CharField(max_length=150)
    speaker_bio = models.CharField(max_length=255, blank=True, null=True)
    description = models.TextField()
    start_datetime = models.DateTimeField()
    end_datetime = models.DateTimeField()
    venue_or_link = models.CharField(max_length=255)
    max_participants = models.PositiveIntegerField(default=100)
    ticket_price = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    estimated_budget = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    is_published = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['start_datetime']

    def __str__(self):
        return f"{self.title} ({self.get_category_display()})"


class EventRegistration(models.Model):
    event = models.ForeignKey(CampusEvent, on_delete=models.CASCADE, related_name='registrations')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='event_registrations')
    ticket_code = models.CharField(max_length=40, unique=True, default=uuid.uuid4)
    attended = models.BooleanField(default=False)
    certificate_issued = models.BooleanField(default=False)
    feedback_rating = models.PositiveSmallIntegerField(blank=True, null=True)
    feedback_comment = models.TextField(blank=True, null=True)
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('event', 'user')

    def save(self, *args, **kwargs):
        if not self.ticket_code:
            self.ticket_code = f"EVT-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)
