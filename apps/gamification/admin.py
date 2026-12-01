from django.contrib import admin
from apps.gamification.models import (
    GamificationRule, Badge, StudentAchievement, WeeklyChallenge,
    RewardTransaction, LearningActivity
)

admin.site.register(GamificationRule)
admin.site.register(Badge)
admin.site.register(StudentAchievement)
admin.site.register(WeeklyChallenge)
admin.site.register(RewardTransaction)
admin.site.register(LearningActivity)
