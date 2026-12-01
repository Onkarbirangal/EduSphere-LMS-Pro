from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from apps.accounts.models import AuditLog, LoginHistory, UserSession, User

def role_required(allowed_roles):
    """
    Decorator to restrict view access to specific user roles.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                messages.warning(request, "Please log in to access this portal.")
                return redirect('login')

            if getattr(request.user, 'is_suspended', False):
                messages.error(request, f"Your account is suspended: {request.user.suspension_reason or 'Contact administrator'}.")
                return redirect('home')

            if request.user.is_superuser or request.user.role in ['SUPER_ADMIN', 'SAAS_ADMIN']:
                return view_func(request, *args, **kwargs)

            if request.user.role not in allowed_roles:
                messages.error(request, "Access denied. You do not have permission for this portal.")
                return redirect(request.user.get_dashboard_url())

            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


def module_permission_required(module_name, action='read'):
    """
    Checks built-in role OR CustomRole RolePermission matrix.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            if request.user.is_superadmin or request.user.role in ['INSTITUTE_OWNER', 'INSTITUTE_ADMIN']:
                return view_func(request, *args, **kwargs)
            if request.user.has_module_permission(module_name, action):
                return view_func(request, *args, **kwargs)
            messages.error(request, f"Permission denied for {module_name} ({action}).")
            return redirect(request.user.get_dashboard_url())
        return _wrapped_view
    return decorator


def superadmin_required(view_func):
    return role_required([
        'SUPER_ADMIN', 'SAAS_ADMIN', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN',
        'PRINCIPAL', 'HOD', 'BRANCH_ADMIN', 'ACADEMIC_COORDINATOR'
    ])(view_func)

def platform_admin_required(view_func):
    return role_required(['SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def teacher_required(view_func):
    return role_required([
        'TEACHER', 'ASSISTANT_TEACHER', 'CONTENT_MANAGER',
        'SUPER_ADMIN', 'SAAS_ADMIN', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'ACADEMIC_COORDINATOR'
    ])(view_func)

def student_required(view_func):
    return role_required(['STUDENT', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def parent_required(view_func):
    return role_required(['PARENT', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def hr_required(view_func):
    return role_required(['HR_MANAGER', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def placement_required(view_func):
    return role_required(['PLACEMENT_OFFICER', 'RECRUITER', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'PRINCIPAL', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def finance_required(view_func):
    return role_required(['ACCOUNTANT', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def librarian_required(view_func):
    return role_required(['LIBRARIAN', 'BRANCH_ADMIN', 'ACADEMIC_COORDINATOR', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def support_required(view_func):
    return role_required(['SUPPORT_AGENT', 'SUPPORT_STAFF', 'BRANCH_ADMIN', 'ACADEMIC_COORDINATOR', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def transport_manager_required(view_func):
    return role_required(['TRANSPORT_MANAGER', 'BRANCH_ADMIN', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)

def hostel_warden_required(view_func):
    return role_required(['HOSTEL_WARDEN', 'BRANCH_ADMIN', 'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'SUPER_ADMIN', 'SAAS_ADMIN'])(view_func)


def get_client_ip(request):
    if not request:
        return None
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def log_audit_action(user, action, target_model='', target_id='', details='', request=None):
    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        details=details,
        ip_address=get_client_ip(request)
    )


def record_user_login(user, request, status='SUCCESS'):
    ip = get_client_ip(request)
    ua = (request.META.get('HTTP_USER_AGENT', '') or '')[:250]
    LoginHistory.objects.create(user=user, ip_address=ip, user_agent=ua, status=status)
    if status == 'SUCCESS' and request and hasattr(request, 'session'):
        if not request.session.session_key:
            request.session.save()
        if request.session.session_key:
            UserSession.objects.update_or_create(
                session_key=request.session.session_key,
                defaults={
                    'user': user,
                    'ip_address': ip,
                    'user_agent': ua,
                    'is_active': True,
                }
            )
