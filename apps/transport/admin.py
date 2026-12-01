from django.contrib import admin
from apps.transport.models import (
    Driver, Vehicle, TransportRoute, TransportStop,
    StudentTransportAllocation, VehicleMaintenanceLog, TransportAttendance
)

admin.site.register(Driver)
admin.site.register(Vehicle)
admin.site.register(TransportRoute)
admin.site.register(TransportStop)
admin.site.register(StudentTransportAllocation)
admin.site.register(VehicleMaintenanceLog)
admin.site.register(TransportAttendance)
