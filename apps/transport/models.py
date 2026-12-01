from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute, Branch


class Driver(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='drivers')
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=25)
    license_number = models.CharField(max_length=60, unique=True)
    license_expiry = models.DateField()
    tracking_consent_signed = models.BooleanField(default=False, help_text="Explicit driver consent if telemetry is enabled")
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.full_name} ({self.license_number})"


class Vehicle(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='vehicles')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    registration_number = models.CharField(max_length=40, unique=True)
    vehicle_model = models.CharField(max_length=100, default='School / Campus Bus')
    capacity = models.PositiveIntegerField(default=40)
    driver = models.ForeignKey(Driver, on_delete=models.SET_NULL, null=True, blank=True, related_name='vehicles')
    insurance_expiry = models.DateField()
    last_maintenance_date = models.DateField(blank=True, null=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.registration_number} ({self.vehicle_model}, Cap {self.capacity})"


class TransportRoute(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='transport_routes')
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=40, unique=True)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.SET_NULL, null=True, blank=True, related_name='routes')
    monthly_fee = models.DecimalField(max_digits=8, decimal_places=2, default=1500.00)
    morning_departure = models.TimeField(default='07:30')
    evening_departure = models.TimeField(default='16:30')
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.code} - {self.name}"


class TransportStop(models.Model):
    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name='stops')
    stop_name = models.CharField(max_length=150)
    sequence_order = models.PositiveIntegerField(default=1)
    pickup_time = models.TimeField()
    drop_time = models.TimeField()

    class Meta:
        ordering = ['sequence_order']

    def __str__(self):
        return f"{self.route.code} #{self.sequence_order}: {self.stop_name}"


class StudentTransportAllocation(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='transport_allocations')
    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name='student_allocations')
    stop = models.ForeignKey(TransportStop, on_delete=models.SET_NULL, null=True, blank=True)
    guardian_tracking_consent = models.BooleanField(default=False)
    fee_paid = models.BooleanField(default=False)
    allocated_on = models.DateField(default=timezone.now)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('student', 'route')

    def __str__(self):
        return f"{self.student.username} -> {self.route.name}"


class VehicleMaintenanceLog(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='maintenance_logs')
    service_date = models.DateField(default=timezone.now)
    description = models.CharField(max_length=255)
    fuel_liters = models.DecimalField(max_digits=7, decimal_places=2, default=0.00)
    cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)


class TransportAttendance(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='transport_attendance')
    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE)
    date = models.DateField(default=timezone.now)
    boarded_morning = models.BooleanField(default=True)
    boarded_evening = models.BooleanField(default=True)

    class Meta:
        unique_together = ('student', 'route', 'date')
