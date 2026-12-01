from django.db import models
from django.conf import settings
from apps.institutes.models import Institute

class PlacementCompany(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='placement_companies')
    name = models.CharField(max_length=200)
    industry = models.CharField(max_length=120)
    website = models.URLField(blank=True, null=True)
    hr_contact_name = models.CharField(max_length=120, blank=True, null=True)
    hr_contact_email = models.EmailField(blank=True, null=True)
    city = models.CharField(max_length=100, default='Pune')
    description = models.TextField(blank=True, null=True)
    is_verified_partner = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.industry})"


class JobListing(models.Model):
    class JobType(models.TextChoices):
        FULL_TIME = 'FULL_TIME', 'Full-Time Role'
        INTERNSHIP = 'INTERNSHIP', 'Internship'
        APPRENTICE = 'APPRENTICE', 'Apprenticeship'

    company = models.ForeignKey(PlacementCompany, on_delete=models.CASCADE, related_name='jobs')
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='job_listings')
    title = models.CharField(max_length=200)
    job_type = models.CharField(max_length=20, choices=JobType.choices, default=JobType.FULL_TIME)
    location = models.CharField(max_length=150, default='Hybrid / Remote')
    package_ctc = models.CharField(max_length=100, help_text="e.g. ₹6.5 - 9.0 LPA or ₹25k/mo stipend")
    skills_required = models.CharField(max_length=400)
    eligibility_criteria = models.TextField(default='Minimum 60% in enrolled course evaluations & 75% attendance')
    application_deadline = models.DateField()
    is_open = models.BooleanField(default=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} at {self.company.name}"


class JobApplication(models.Model):
    class Status(models.TextChoices):
        APPLIED = 'APPLIED', 'Applied'
        SHORTLISTED = 'SHORTLISTED', 'Shortlisted'
        INTERVIEW_SCHEDULED = 'INTERVIEW_SCHEDULED', 'Interview Scheduled'
        OFFERED = 'OFFERED', 'Offer Extended'
        HIRED = 'HIRED', 'Placed / Hired'
        REJECTED = 'REJECTED', 'Not Selected'

    job = models.ForeignKey(JobListing, on_delete=models.CASCADE, related_name='applications')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='job_applications')
    resume_file = models.FileField(upload_to='placement/resumes/', blank=True, null=True)
    cover_note = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.APPLIED)
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('job', 'student')
        ordering = ['-applied_at']

    def __str__(self):
        return f"{self.student.username} -> {self.job.title} ({self.get_status_display()})"


class InterviewSchedule(models.Model):
    application = models.ForeignKey(JobApplication, on_delete=models.CASCADE, related_name='interviews')
    scheduled_at = models.DateTimeField()
    mode = models.CharField(max_length=30, choices=[('ONLINE', 'Video Interview'), ('ONSITE', 'On-Campus / Office')], default='ONLINE')
    meeting_link_or_venue = models.CharField(max_length=255)
    interviewer_name = models.CharField(max_length=150)
    feedback = models.TextField(blank=True, null=True)
    outcome = models.CharField(max_length=50, default='Pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Interview for {self.application.student.username} ({self.scheduled_at})"


class CareerProfile(models.Model):
    student = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='career_profile')
    headline = models.CharField(max_length=200, default='Aspiring Software & Data Professional')
    summary = models.TextField(blank=True, default='')
    skills = models.CharField(max_length=400, default='Python, SQL, Problem Solving')
    projects_summary = models.TextField(blank=True, default='')
    certifications_summary = models.TextField(blank=True, default='')
    preferred_roles = models.CharField(max_length=255, default='Software Engineer, Analyst')
    aptitude_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    mock_interview_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    resume_file = models.FileField(upload_to='placement/profiles/', blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"CareerProfile: {self.student.username}"
