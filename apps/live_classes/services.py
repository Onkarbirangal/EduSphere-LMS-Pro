import os
import time
import jwt
from django.conf import settings
from apps.enrollments.models import Enrollment

class LiveClassroomProviderService:
    @staticmethod
    def can_user_join_class(user, live_class):
        if user.is_superadmin or live_class.instructor_id == user.id:
            return True, "HOST"
        if Enrollment.objects.filter(user=user, course=live_class.course, status=Enrollment.Status.ACTIVE).exists():
            return True, "PARTICIPANT"
        return False, "UNAUTHORIZED"

    @classmethod
    def generate_room_token(cls, user, live_class, is_host=False):
        """
        Generates a signed JWT meeting token for Jitsi JWT auth or LiveKit rooms.
        Never falls back to exposing API secrets.
        """
        now = int(time.time())
        exp = now + (live_class.duration_minutes * 60) + 1800

        if live_class.provider == 'LIVEKIT':
            api_key = os.getenv('LIVEKIT_API_KEY', 'devkey')
            api_secret = os.getenv('LIVEKIT_API_SECRET', 'secret_dev_key_min_32_chars_long_12345')
            payload = {
                'iss': api_key,
                'sub': str(user.id),
                'name': user.get_full_name() or user.username,
                'nbf': now,
                'exp': exp,
                'video': {
                    'roomJoin': True,
                    'room': live_class.room_name,
                    'canPublish': True,
                    'canSubscribe': True,
                    'roomAdmin': is_host,
                }
            }
            return jwt.encode(payload, api_secret, algorithm='HS256')

        # Jitsi JWT format
        app_id = os.getenv('JITSI_APP_ID', 'edusphere_pro')
        app_secret = os.getenv('JITSI_APP_SECRET', settings.SECRET_KEY)
        payload = {
            'aud': 'jitsi',
            'iss': app_id,
            'sub': getattr(settings, 'JITSI_DOMAIN', 'meet.jit.si'),
            'room': live_class.room_name,
            'exp': exp,
            'context': {
                'user': {
                    'name': user.get_full_name() or user.username,
                    'email': user.email or '',
                    'moderator': is_host,
                }
            }
        }
        return jwt.encode(payload, app_secret, algorithm='HS256')
