from django.db import models
from django.conf import settings
from apps.courses.models import Course
from apps.batches.models import Batch

class MaterialCategory(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Material Categories'

    def __str__(self):
        return self.name


class StudyMaterial(models.Model):
    class FileType(models.TextChoices):
        PDF = 'PDF', 'PDF Document'
        DOCX = 'DOCX', 'Word Document'
        PPTX = 'PPTX', 'Presentation Slides'
        XLSX = 'XLSX', 'Spreadsheet / Dataset'
        IMAGE = 'IMAGE', 'Diagram / Infographic'
        ZIP = 'ZIP', 'Code / Resource Archive'
        TEXT = 'TEXT', 'Text Note'

    title = models.CharField(max_length=200)
    category = models.ForeignKey(MaterialCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='materials')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='materials')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='materials')
    
    subject = models.CharField(max_length=100, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    file = models.FileField(upload_to='materials/', blank=True, null=True)
    file_type = models.CharField(max_length=15, choices=FileType.choices, default=FileType.PDF)
    text_content = models.TextField(blank=True, null=True, help_text="Direct notes if no file attached")
    
    download_allowed = models.BooleanField(default=True)
    views_count = models.PositiveIntegerField(default=0)
    downloads_count = models.PositiveIntegerField(default=0)
    
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='uploaded_materials')
    is_approved = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.get_file_type_display()}) - {self.course.title}"
