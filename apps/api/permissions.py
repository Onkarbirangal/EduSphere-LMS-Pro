from rest_framework import permissions

class IsTenantAdminOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.is_superadmin or request.user.is_admin_or_staff or request.user.is_teacher_user


class IsAdminOrCoordinator(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and
            (request.user.is_superadmin or request.user.is_admin_or_staff)
        )
