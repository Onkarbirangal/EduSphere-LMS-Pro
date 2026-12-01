from django.contrib import admin
from apps.admissions.models import Inquiry, LeadFollowUp, AdmissionDocument

@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'email', 'phone', 'lead_source', 'stage', 'counselor', 'created_at')
    list_filter = ('stage', 'lead_source')
    search_fields = ('full_name', 'email', 'phone')

admin.site.register(LeadFollowUp)
admin.site.register(AdmissionDocument)
