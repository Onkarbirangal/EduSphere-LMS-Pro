from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from apps.accounts.models import (
    User, UserProfile, StudentProfile, TeacherProfile, ParentProfile,
    CustomRole, RolePermission, LoginHistory, AuditLog, UserSession,
    ParentStudentRelationship, StudentAdmission, StudentDisciplinaryRecord, StudentTransferLog
)

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'role', 'institute', 'is_active', 'is_suspended')
    list_filter = ('role', 'is_active', 'is_suspended', 'institute')
    fieldsets = UserAdmin.fieldsets + (
        ('Enterprise Role & Tenant', {'fields': ('role', 'custom_role', 'institute', 'branch', 'phone', 'is_verified', 'is_suspended', 'suspension_reason')}),
    )

admin.site.register(UserProfile)
admin.site.register(StudentProfile)
admin.site.register(TeacherProfile)
admin.site.register(ParentProfile)
admin.site.register(CustomRole)
admin.site.register(RolePermission)
admin.site.register(LoginHistory)
admin.site.register(AuditLog)
admin.site.register(UserSession)
admin.site.register(ParentStudentRelationship)
admin.site.register(StudentAdmission)
admin.site.register(StudentDisciplinaryRecord)
admin.site.register(StudentTransferLog)
