from django.contrib import admin
from apps.institutes.models import (
    Institute, Branch, Classroom, AcademicYear, Timetable,
    TenantConfiguration, InstituteSubscription
)

@admin.register(Institute)
class InstituteAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'email', 'is_active')
    search_fields = ('name', 'code')

admin.site.register(Branch)
admin.site.register(Classroom)
admin.site.register(AcademicYear)
admin.site.register(Timetable)
admin.site.register(TenantConfiguration)
admin.site.register(InstituteSubscription)
