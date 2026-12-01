from django.db import transaction
from apps.gamification.models import Badge, StudentAchievement, RewardTransaction, LearningActivity

class GamificationService:
    @classmethod
    def award_points(cls, user, points, reason="Learning Milestone", reference_type="", reference_id=""):
        with transaction.atomic():
            RewardTransaction.objects.create(
                user=user,
                points=points,
                reason=reason,
                reference_type=reference_type,
                reference_id=str(reference_id)
            )
            profile = getattr(user, 'student_profile', None)
            if profile:
                profile.gamification_points = max(0, profile.gamification_points + points)
                profile.save(update_fields=['gamification_points'])
                cls.check_and_unlock_badges(user, profile.gamification_points)

    @staticmethod
    def check_and_unlock_badges(user, total_points):
        eligible = Badge.objects.filter(is_active=True, points_threshold__lte=total_points)
        unlocked = []
        for badge in eligible:
            obj, created = StudentAchievement.objects.get_or_create(
                student=user,
                badge=badge,
                defaults={'notes': f'Unlocked at {total_points} points'}
            )
            if created:
                unlocked.append(obj)
        return unlocked

    @staticmethod
    def log_activity(user, activity_type, description, course=None, duration_minutes=15):
        return LearningActivity.objects.create(
            user=user,
            course=course,
            activity_type=activity_type,
            description=description,
            duration_minutes=duration_minutes
        )

    @staticmethod
    def get_level_info(points):
        level = max(1, (points // 250) + 1)
        next_threshold = level * 250
        progress_pct = min(100, int(((points % 250) / 250) * 100))
        return {'level': level, 'next_threshold': next_threshold, 'progress_pct': progress_pct}
