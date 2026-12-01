from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute, Branch
from apps.courses.models import Course
from apps.accounts.models import StudentAdmission


class Inquiry(models.Model):
    class LeadSource(models.TextChoices):
        WEBSITE = 'WEBSITE', 'Website Inquiry Form'
        WALK_IN = 'WALK_IN', 'Campus Walk-In'
        REFERRAL = 'REFERRAL', 'Student / Alumni Referral'
        SOCIAL_MEDIA = 'SOCIAL_MEDIA', 'Social Media Campaign'
        EVENT = 'EVENT', 'Workshop / Seminar'

    class PipelineStage(models.TextChoices):
        NEW_INQUIRY = 'NEW_INQUIRY', 'New Inquiry'
        CONTACTED = 'CONTACTED', 'Contacted'
        INTERESTED = 'INTERESTED', 'Interested'
        APPLICATION_STARTED = 'APPLICATION_STARTED', 'Application Started'
        DOCUMENTS_SUBMITTED = 'DOCUMENTS_SUBMITTED', 'Documents Submitted'
        VERIFIED = 'VERIFIED', 'Verified'
        APPROVED = 'APPROVED', 'Approved'
        FEE_PAID = 'FEE_PAID', 'Fee Paid'
        ENROLLED = 'ENROLLED', 'Enrolled / Converted'
        REJECTED = 'REJECTED', 'Rejected / Closed'

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='inquiries')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=25)
    interested_course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    lead_source = models.CharField(max_length=25, choices=LeadSource.choices, default=LeadSource.WEBSITE)
    stage = models.CharField(max_length=30, choices=PipelineStage.choices, default=PipelineStage.NEW_INQUIRY)
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_leads')
    notes = models.TextField(blank=True, null=True)
    rejection_reason = models.CharField(max_length=255, blank=True, null=True)
    linked_admission = models.OneToOneField(StudentAdmission, on_delete=models.SET_NULL, null=True, blank=True, related_name='crm_inquiry')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Inquiries & Leads'

    def __str__(self):
        return f"{self.full_name} ({self.get_stage_display()})"


class LeadFollowUp(models.Model):
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name='follow_ups')
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    scheduled_at = models.DateTimeField()
    channel = models.CharField(max_length=20, choices=[('CALL', 'Phone Call'), ('EMAIL', 'Email'), ('MEETING', 'Campus Visit')], default='CALL')
    summary = models.TextField()
    is_completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-scheduled_at']


class AdmissionDocument(models.Model):
    admission = models.ForeignKey(StudentAdmission, on_delete=models.CASCADE, related_name='uploaded_documents')
    document_type = models.CharField(max_length=80, help_text="e.g. Marksheet, Aadhar/ID, Photo")
    file = models.FileField(upload_to='admissions/documents/')
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.document_type} - {self.admission.application_number}"
