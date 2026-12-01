from django.http import HttpResponse
from django.utils import timezone, translation
from apps.accounts.tenant import get_active_institute
from apps.portal.localization import SUPPORTED_LANGUAGES


class EnterpriseSecurityAndTenantMiddleware:
    """
    Sets active tenant & UI language (EN / MR / HI) on request, activates Django
    locale formatting, tracks last_activity, and respects tenant maintenance_mode.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.active_institute = get_active_institute(request)
        lang = request.session.get('edusphere_lang')
        if not lang and request.user.is_authenticated:
            prof = getattr(request.user, 'profile', None)
            if prof and prof.language_preference in SUPPORTED_LANGUAGES:
                lang = prof.language_preference
        if not lang and request.active_institute and hasattr(request.active_institute, 'config'):
            lang = request.active_institute.config.default_language
        ui_lang = lang if lang in SUPPORTED_LANGUAGES else 'en'
        request.ui_lang = ui_lang
        translation.activate(ui_lang)

        if request.user.is_authenticated:
            if not request.user.last_activity or (timezone.now() - request.user.last_activity).seconds > 300:
                request.user.last_activity = timezone.now()
                request.user.save(update_fields=['last_activity'])

            if request.active_institute and hasattr(request.active_institute, 'config'):
                if request.active_institute.config.maintenance_mode:
                    allowed_paths = ('/login/', '/logout/', '/control-center/', '/branding/', '/django-admin/', '/static/')
                    if not request.user.is_superadmin and not request.path.startswith(allowed_paths):
                        return HttpResponse(
                            "<div style='font-family:sans-serif;text-align:center;padding:60px;'>"
                            "<h2>Scheduled Maintenance</h2>"
                            "<p>This institute portal is undergoing scheduled upgrades. Please check back shortly.</p>"
                            "</div>",
                            status=503
                        )

        response = self.get_response(request)
        response['X-Content-Type-Options'] = 'nosniff'
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        translation.deactivate()
        return response
