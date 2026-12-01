from django.conf import settings
from apps.communication.models import Notification
from apps.portal.localization import get_ui_labels

def edusphere_context(request):
    unread_notifications_count = 0
    notifications_list = []
    if request.user.is_authenticated:
        unread_notifications_count = Notification.objects.filter(user=request.user, is_read=False).count()
        notifications_list = Notification.objects.filter(user=request.user)[:5]

    ui_lang = getattr(request, 'ui_lang', 'en')
    active_inst = getattr(request, 'active_institute', None)
    tenant_config = getattr(active_inst, 'config', None) if active_inst else None

    return {
        'SITE_NAME': active_inst.name if active_inst else 'EduSphere LMS Pro',
        'SITE_TAGLINE': tenant_config.tagline if tenant_config else 'Ultimate Enterprise Educational Platform',
        'RAZORPAY_KEY_ID': getattr(settings, 'RAZORPAY_KEY_ID', ''),
        'LIVE_CLASS_PROVIDER': getattr(settings, 'LIVE_CLASS_PROVIDER', 'livekit'),
        'unread_notifications_count': unread_notifications_count,
        'recent_notifications': notifications_list,
        'ui_lang': ui_lang,
        'ui_labels': get_ui_labels(ui_lang),
        'active_institute': active_inst,
        'tenant_config': tenant_config,
    }
