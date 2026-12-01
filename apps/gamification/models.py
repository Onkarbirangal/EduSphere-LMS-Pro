from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute
from apps.courses.models import Course

class GamificationRule(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='gamification_rules')
    action_key = models.CharField(max_length=60, unique=True, help_text="e.g. LESSON_COMPLETE, EXAM_PASS, DAILY_LOGIN, ASSIGNMENT_ON_TIME")
    title = models.CharField(max_length=150)
    points_awarded = models.PositiveIntegerField(default=20)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.title} (+{self.points_awarded} pts)"


class Badge(models.Model):
    class Tier(models.TextChoices):
        BRONZE = 'BRONZE', 'Bronze'
        SILVER = 'SILVER', 'Silver'
        GOLD = 'GOLD', 'Gold'
        PLATINUM = 'PLATINUM', 'Platinum'

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField()
    icon_class = models.CharField(max_length=60, default='bi-award-fill')
    tier = models.CharField(max_length=15, choices=Tier.choices, default=Tier.SILVER)
    points_threshold = models.PositiveIntegerField(default=100)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.tier})"


class StudentAchievement(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='achievements')
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name='awarded_to')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    awarded_at = models.DateTimeField(auto_now_add=True)
    notes = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        unique_together = ('student', 'badge')
        ordering = ['-awarded_at']

    def __str__(self):
        return f"{self.student.username} earned {self.badge.name}"


class WeeklyChallenge(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField()
    target_count = models.PositiveIntegerField(default=5, help_text="e.g. Complete 5 lessons or 2 mock exams")
    reward_points = models.PositiveIntegerField(default=150)
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.title} (+{self.reward_points} pts)"


class RewardTransaction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reward_transactions')
    points = models.IntegerField()
    reason = models.CharField(max_length=200)
    reference_type = models.CharField(max_length=60, blank=True, null=True)
    reference_id = models.CharField(max_length=60, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username}: {self.points:+} pts ({self.reason})"


class LearningActivity(models.Model):
    class ActivityType(models.TextChoices):
        LESSON_VIEW = 'LESSON_VIEW', 'Watched / Read Lesson'
        LIVE_JOIN = 'LIVE_JOIN', 'Attended Live Class'
        EXAM_SUBMIT = 'EXAM_SUBMIT', 'Completed Examination'
        ASSIGNMENT_SUBMIT = 'ASSIGNMENT_SUBMIT', 'Submitted Assignment'
        AI_STUDY = 'AI_STUDY', 'Used AI Tutor / Notes'
        LOGIN = 'LOGIN', 'Platform Check-in'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='learning_activities')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    activity_type = models.CharField(max_length=30, choices=ActivityType.choices)
    description = models.CharField(max_length=255)
    duration_minutes = models.PositiveIntegerField(default=10)
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-recorded_at']

    def __str__(self):
        return f"{self.user.username} - {self.activity_type} ({self.duration_minutes}m)"
