from django.db import models
from django.conf import settings
from apps.courses.models import Course
from apps.institutes.models import Branch, Classroom, AcademicYear

class Batch(models.Model):
    class Mode(models.TextChoices):
        ONLINE = 'ONLINE', 'Online Batch'
        OFFLINE = 'OFFLINE', 'Offline Classroom Batch'
        HYBRID = 'HYBRID', 'Hybrid Batch'

    class Status(models.TextChoices):
        UPCOMING = 'UPCOMING', 'Upcoming'
        ONGOING = 'ONGOING', 'Ongoing / Active'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=50, unique=True)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='batches')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name='batches')
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True, related_name='batches')
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.SET_NULL, null=True, blank=True)
    
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.ONLINE)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ONGOING)
    
    start_date = models.DateField()
    end_date = models.DateField(blank=True, null=True)
    schedule_description = models.CharField(max_length=255, help_text="e.g. Mon-Wed-Fri, 10:00 AM - 12:00 PM")
    
    max_capacity = models.PositiveIntegerField(default=50)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Batches'
        ordering = ['-start_date']

    def __str__(self):
        return f"{self.name} ({self.code}) - {self.get_mode_display()}"

    @property
    def current_students_count(self):
        return self.students.filter(is_active=True).count()

    @property
    def is_full(self):
        return self.current_students_count >= self.max_capacity


class BatchStudent(models.Model):
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name='students')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enrolled_batches')
    roll_number = models.CharField(max_length=50, blank=True, null=True)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('batch', 'student')

    def __str__(self):
        return f"{self.student.username} in {self.batch.name}"


class BatchTeacher(models.Model):
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name='teachers')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assigned_batches')
    is_primary = models.BooleanField(default=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('batch', 'teacher')

    def __str__(self):
        return f"{self.teacher.username} assigned to {self.batch.name}"
