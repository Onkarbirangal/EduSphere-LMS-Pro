from django.contrib import admin
from apps.placement.models import PlacementCompany, JobListing, JobApplication, InterviewSchedule

admin.site.register(PlacementCompany)
admin.site.register(JobListing)
admin.site.register(JobApplication)
admin.site.register(InterviewSchedule)
