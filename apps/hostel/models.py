from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute, Branch


class HostelBuilding(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='hostels')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=150)
    gender_policy = models.CharField(max_length=20, choices=[('BOYS', 'Boys Hostel'), ('GIRLS', 'Girls Hostel'), ('CO_ED', 'Co-Ed / Executive')], default='CO_ED')
    warden = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    total_floors = models.PositiveIntegerField(default=3)
    address = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.name} ({self.get_gender_policy_display()})"


class HostelRoom(models.Model):
    building = models.ForeignKey(HostelBuilding, on_delete=models.CASCADE, related_name='rooms')
    floor_number = models.PositiveIntegerField(default=1)
    room_number = models.CharField(max_length=30)
    bed_capacity = models.PositiveIntegerField(default=2)
    monthly_rent = models.DecimalField(max_digits=8, decimal_places=2, default=4500.00)
    has_ac = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('building', 'room_number')

    @property
    def current_occupancy(self):
        return self.allocations.filter(is_active=True).count()

    @property
    def available_beds(self):
        return max(0, self.bed_capacity - self.current_occupancy)

    def __str__(self):
        return f"{self.building.name} - Room {self.room_number} ({self.available_beds}/{self.bed_capacity} free)"


class HostelAllocation(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hostel_allocations')
    room = models.ForeignKey(HostelRoom, on_delete=models.CASCADE, related_name='allocations')
    bed_label = models.CharField(max_length=20, default='Bed-A')
    security_deposit = models.DecimalField(max_digits=8, decimal_places=2, default=5000.00)
    check_in_date = models.DateField(default=timezone.now)
    check_out_date = models.DateField(blank=True, null=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.student.username} -> {self.room} ({self.bed_label})"


class HostelVisitorLog(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hostel_visitors')
    visitor_name = models.CharField(max_length=150)
    relation = models.CharField(max_length=60)
    phone = models.CharField(max_length=25)
    check_in = models.DateTimeField(default=timezone.now)
    check_out = models.DateTimeField(blank=True, null=True)


class HostelMaintenanceRequest(models.Model):
    room = models.ForeignKey(HostelRoom, on_delete=models.CASCADE, related_name='maintenance_requests')
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    issue_title = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=[('OPEN', 'Open'), ('IN_PROGRESS', 'In Progress'), ('RESOLVED', 'Resolved')], default='OPEN')
    created_at = models.DateTimeField(auto_now_add=True)


class MessSchedule(models.Model):
    building = models.ForeignKey(HostelBuilding, on_delete=models.CASCADE, related_name='mess_schedules')
    day_of_week = models.CharField(max_length=20)
    breakfast = models.CharField(max_length=200)
    lunch = models.CharField(max_length=200)
    dinner = models.CharField(max_length=200)
