import uuid
from django.db import models
from django.conf import settings
from django.urls import reverse
from apps.courses.models import Course
from apps.examinations.models import Examination

class CertificateTemplate(models.Model):
    class TemplateType(models.TextChoices):
        COURSE_COMPLETION = 'COURSE_COMPLETION', 'Course Completion Certificate'
        EXAM_MERIT = 'EXAM_MERIT', 'Examination Merit Certificate'
        PARTICIPATION = 'PARTICIPATION', 'Event / Class Participation'
        ACHIEVEMENT = 'ACHIEVEMENT', 'Excellence & Achievement'

    title = models.CharField(max_length=150)
    template_type = models.CharField(max_length=25, choices=TemplateType.choices, default=TemplateType.COURSE_COMPLETION)
    header_text = models.CharField(max_length=200, default='Certificate of Completion')
    sub_text = models.TextField(default='This is proudly presented to certify that the recipient has successfully fulfilled all educational requirements.')
    signatory_name = models.CharField(max_length=100, default='Academic Director')
    signatory_title = models.CharField(max_length=100, default='Head of Institute')
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.title} ({self.get_template_type_display()})"


class Certificate(models.Model):
    certificate_number = models.CharField(max_length=50, unique=True)
    verification_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='certificates')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='issued_certificates')
    examination = models.ForeignKey(Examination, on_delete=models.SET_NULL, null=True, blank=True, related_name='issued_certificates')
    template = models.ForeignKey(CertificateTemplate, on_delete=models.SET_NULL, null=True, blank=True)
    
    title = models.CharField(max_length=255)
    grade = models.CharField(max_length=10, default='Distinction')
    issue_date = models.DateField(auto_now_add=True)
    
    qr_code_image = models.ImageField(upload_to='certificates/qrcodes/', blank=True, null=True)
    pdf_file = models.FileField(upload_to='certificates/pdfs/', blank=True, null=True)
    
    is_valid = models.BooleanField(default=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='authorized_certificates')

    class Meta:
        ordering = ['-issue_date']

    def __str__(self):
        return f"Certificate {self.certificate_number} - {self.student.get_full_name() or self.student.username}"

    def get_verification_url(self):
        return f"/certificates/verify/{self.verification_uuid}/"
