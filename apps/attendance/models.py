from django.db import models
from django.conf import settings
from apps.courses.models import Course
from apps.batches.models import Batch
from apps.institutes.models import Branch
from apps.live_classes.models import LiveClass

class AttendanceRecord(models.Model):
    class UserType(models.TextChoices):
        STUDENT = 'STUDENT', 'Student Attendance'
        TEACHER = 'TEACHER', 'Teacher / Staff Attendance'

    class Mode(models.TextChoices):
        ONLINE = 'ONLINE', 'Online Session'
        OFFLINE = 'OFFLINE', 'Offline Classroom'

    class Status(models.TextChoices):
        PRESENT = 'PRESENT', 'Present'
        ABSENT = 'ABSENT', 'Absent'
        LATE = 'LATE', 'Late'
        EXCUSED = 'EXCUSED', 'Excused / Leave'

    class VerificationMethod(models.TextChoices):
        MANUAL = 'MANUAL', 'Teacher / Admin Marked'
        QR_CODE = 'QR_CODE', 'Scanned QR Code'
        SYSTEM_AUTO = 'SYSTEM_AUTO', 'System Auto Detected (Live Call / LMS)'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='attendance_records')
    user_type = models.CharField(max_length=15, choices=UserType.choices, default=UserType.STUDENT)
    mode = models.CharField(max_length=15, choices=Mode.choices, default=Mode.OFFLINE)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PRESENT)
    
    date = models.DateField()
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendance_records')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendance_records')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendance_records')
    live_class = models.ForeignKey(LiveClass, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendance_records')
    
    check_in_time = models.TimeField(blank=True, null=True)
    check_out_time = models.TimeField(blank=True, null=True)
    duration_minutes = models.PositiveIntegerField(default=60)
    
    verification_method = models.CharField(max_length=20, choices=VerificationMethod.choices, default=VerificationMethod.MANUAL)
    remarks = models.CharField(max_length=255, blank=True, null=True)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='marked_attendances')
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-check_in_time']
        unique_together = ('user', 'date', 'batch', 'live_class')

    def __str__(self):
        return f"{self.user.username} - {self.date} ({self.get_status_display()})"
