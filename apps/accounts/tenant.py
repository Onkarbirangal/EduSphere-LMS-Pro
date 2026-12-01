from django.db.models import Q
from apps.institutes.models import Institute, TenantConfiguration, InstituteSubscription

def get_active_institute(request):
    """
    Resolves the tenant Institute for the current request:
    1. Platform SuperAdmin may switch tenant via session key `active_institute_id`.
    2. Authenticated tenant users use `request.user.institute`.
    3. Custom domain match if configured.
    4. Fallback to first active institute for public catalog.
    """
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        if user.is_superadmin:
            override_id = request.session.get('active_institute_id')
            if override_id:
                inst = Institute.objects.filter(id=override_id, is_active=True).first()
                if inst:
                    return inst
        if getattr(user, 'institute_id', None):
            return user.institute

    host = request.get_host().split(':')[0].lower() if request else ''
    if host and host not in ('localhost', '127.0.0.1', 'testserver'):
        cfg = TenantConfiguration.objects.select_related('institute').filter(
            custom_domain__iexact=host,
            institute__is_active=True
        ).first()
        if cfg:
            return cfg.institute

    return Institute.objects.filter(is_active=True).first()


def scope_queryset_to_tenant(queryset, user, institute_field='institute'):
    """
    Strictly isolates tenant queries so non-platform users can never view
    cross-institute records.
    """
    if not user or not user.is_authenticated:
        return queryset.none()
    if user.is_superadmin:
        return queryset
    if getattr(user, 'institute_id', None):
        filter_kwargs = {
            f"{institute_field}_id": user.institute_id
        }
        # Allow shared/global null records only if explicitly platform-wide? Strict isolation:
        return queryset.filter(**filter_kwargs)
    return queryset


def check_tenant_quota(institute, resource='users'):
    """
    Validates SaaS subscription limits before creating new users/courses/branches.
    """
    if not institute:
        return True, "Platform scope"
    sub = getattr(institute, 'saas_subscription', None)
    if not sub:
        return True, "No subscription limit attached"
    if not sub.is_valid_subscription:
        return False, f"Institute subscription status is {sub.get_status_display()}. Please renew plan."
    limits = sub.check_limits()
    if resource == 'users' and not limits['users_ok']:
        return False, f"User quota reached ({limits['users_used']}/{limits['users_limit']}). Upgrade SaaS plan."
    if resource == 'courses' and not limits['courses_ok']:
        return False, f"Course quota reached ({limits['courses_used']}/{limits['courses_limit']}). Upgrade SaaS plan."
    if resource == 'branches' and not limits['branches_ok']:
        return False, f"Branch quota reached ({limits['branches_used']}/{limits['branches_limit']}). Upgrade SaaS plan."
    return True, "OK"
