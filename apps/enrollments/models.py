from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.courses.models import Course, Lesson
from apps.batches.models import Batch

class Enrollment(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        COMPLETED = 'COMPLETED', 'Completed'
        EXPIRED = 'EXPIRED', 'Expired'
        CANCELLED = 'CANCELLED', 'Cancelled'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='enrollments')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='enrollments')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='enrollments')
    
    enrollment_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    
    completion_percentage = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(blank=True, null=True)
    expires_at = models.DateTimeField(blank=True, null=True)
    last_accessed = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'course')
        ordering = ['-enrollment_date']

    def __str__(self):
        return f"{self.user.username} - {self.course.title} ({self.completion_percentage}%)"

    def recalculate_progress(self):
        total_lessons = Lesson.objects.filter(section__course=self.course, is_published=True).count()
        if total_lessons == 0:
            self.completion_percentage = 100
        else:
            completed_count = LearningProgress.objects.filter(
                enrollment=self,
                is_completed=True
            ).count()
            self.completion_percentage = int((completed_count / total_lessons) * 100)
            if self.completion_percentage >= 100 and not self.completed_at:
                self.completed_at = timezone.now()
                self.status = self.Status.COMPLETED
        self.save()
        return self.completion_percentage


class LearningProgress(models.Model):
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='progress_records')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='user_progress')
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(blank=True, null=True)
    last_video_position = models.PositiveIntegerField(default=0, help_text="Last playback position in seconds")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('enrollment', 'lesson')

    def __str__(self):
        return f"{self.enrollment.user.username} - {self.lesson.title}: {'Done' if self.is_completed else 'In Progress'}"


class LessonBookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='bookmarks')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='bookmarked_by')
    note = models.CharField(max_length=255, blank=True, null=True)
    timestamp_seconds = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Bookmark by {self.user.username} on {self.lesson.title}"
