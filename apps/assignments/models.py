from django.db import models
from django.conf import settings
from apps.courses.models import Course
from apps.batches.models import Batch

class Assignment(models.Model):
    title = models.CharField(max_length=255)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='assignments')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='assignments')
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='created_assignments')
    
    instructions = models.TextField()
    attachment = models.FileField(upload_to='assignments/briefs/', blank=True, null=True)
    
    max_marks = models.DecimalField(max_digits=5, decimal_places=2, default=50.00)
    passing_marks = models.DecimalField(max_digits=5, decimal_places=2, default=20.00)
    due_date = models.DateTimeField()
    allow_late_submission = models.BooleanField(default=True)
    is_published = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-due_date']

    def __str__(self):
        return f"{self.title} ({self.course.title}) - Due: {self.due_date.strftime('%d %b %Y')}"

    @property
    def submissions_count(self):
        return self.submissions.count()


class AssignmentSubmission(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'SUBMITTED', 'Submitted'
        GRADED = 'GRADED', 'Graded / Evaluated'
        RESUBMISSION_REQUIRED = 'RESUBMISSION_REQUIRED', 'Resubmission Required'

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assignment_submissions')
    
    submitted_file = models.FileField(upload_to='assignments/submissions/', blank=True, null=True)
    text_content = models.TextField(blank=True, null=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    is_late = models.BooleanField(default=False)
    
    marks_obtained = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    feedback = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.SUBMITTED)
    
    evaluated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='evaluated_assignments')
    evaluated_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        unique_together = ('assignment', 'student')
        ordering = ['-submitted_at']

    def __str__(self):
        return f"{self.student.username} - {self.assignment.title} ({self.get_status_display()})"
