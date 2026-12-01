from django.contrib import admin
from apps.hostel.models import (
    HostelBuilding, HostelRoom, HostelAllocation,
    HostelVisitorLog, HostelMaintenanceRequest, MessSchedule
)

admin.site.register(HostelBuilding)
admin.site.register(HostelRoom)
admin.site.register(HostelAllocation)
admin.site.register(HostelVisitorLog)
admin.site.register(HostelMaintenanceRequest)
admin.site.register(MessSchedule)
