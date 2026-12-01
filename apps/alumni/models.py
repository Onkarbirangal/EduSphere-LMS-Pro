from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute


class AlumniProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='alumni_profile')
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='alumni')
    graduation_year = models.PositiveIntegerField(default=2025)
    program_completed = models.CharField(max_length=200)
    current_company = models.CharField(max_length=150, blank=True, null=True)
    job_title = models.CharField(max_length=150, blank=True, null=True)
    linkedin_url = models.URLField(blank=True, null=True)
    is_available_for_mentorship = models.BooleanField(default=True)
    bio = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} (Class of {self.graduation_year})"


class AlumniReferral(models.Model):
    alumni = models.ForeignKey(AlumniProfile, on_delete=models.CASCADE, related_name='referrals')
    company_name = models.CharField(max_length=150)
    role_title = models.CharField(max_length=150)
    description = models.TextField()
    application_link_or_email = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    posted_at = models.DateTimeField(auto_now_add=True)


class AlumniDonation(models.Model):
    alumni = models.ForeignKey(AlumniProfile, on_delete=models.CASCADE, related_name='donations')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    purpose = models.CharField(max_length=200, default='Scholarship Endowment Fund')
    reference_id = models.CharField(max_length=100, unique=True)
    donated_on = models.DateField(default=timezone.now)
