from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute, Branch, Classroom
from apps.payments.models import Vendor


class AssetCategory(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Asset Categories'

    def __str__(self):
        return self.name


class CampusAsset(models.Model):
    class Condition(models.TextChoices):
        GOOD = 'GOOD', 'Operational / Good'
        MAINTENANCE = 'MAINTENANCE', 'Under Maintenance'
        DAMAGED = 'DAMAGED', 'Damaged'
        DISPOSED = 'DISPOSED', 'Disposed / Retired'

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='assets')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    category = models.ForeignKey(AssetCategory, on_delete=models.SET_NULL, null=True, blank=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.SET_NULL, null=True, blank=True)

    asset_tag = models.CharField(max_length=60, unique=True)
    name = models.CharField(max_length=200)
    serial_number = models.CharField(max_length=120, blank=True, null=True)
    quantity = models.PositiveIntegerField(default=1)
    purchase_date = models.DateField(default=timezone.now)
    purchase_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    warranty_expiry = models.DateField(blank=True, null=True)
    condition = models.CharField(max_length=20, choices=Condition.choices, default=Condition.GOOD)
    assigned_classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.asset_tag}] {self.name} ({self.get_condition_display()})"


class StockMovement(models.Model):
    asset = models.ForeignKey(CampusAsset, on_delete=models.CASCADE, related_name='movements')
    movement_type = models.CharField(max_length=20, choices=[('IN', 'Stock In'), ('OUT', 'Issued / Assigned'), ('REPAIR', 'Sent for Repair'), ('DISPOSE', 'Disposed')])
    quantity = models.PositiveIntegerField(default=1)
    remarks = models.CharField(max_length=255)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    moved_at = models.DateTimeField(auto_now_add=True)
