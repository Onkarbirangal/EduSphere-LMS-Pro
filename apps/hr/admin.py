from django.contrib import admin
from apps.hr.models import Department, Designation, StaffProfile, TeacherPayroll, EmployeePerformanceReview

admin.site.register(Department)
admin.site.register(Designation)
admin.site.register(StaffProfile)
admin.site.register(TeacherPayroll)
admin.site.register(EmployeePerformanceReview)
