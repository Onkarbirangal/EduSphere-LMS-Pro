from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute, Branch

class Department(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='departments')
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=30)
    head = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='headed_departments')

    class Meta:
        unique_together = ('institute', 'code')

    def __str__(self):
        return f"{self.name} ({self.institute.code})"


class Designation(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='designations')
    title = models.CharField(max_length=150)
    level = models.PositiveSmallIntegerField(default=1)

    def __str__(self):
        return self.title


class StaffProfile(models.Model):
    class EmploymentType(models.TextChoices):
        FULL_TIME = 'FULL_TIME', 'Full Time'
        PART_TIME = 'PART_TIME', 'Part Time'
        VISITING = 'VISITING', 'Visiting / Guest Faculty'
        CONTRACT = 'CONTRACT', 'Contract Staff'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='staff_profile')
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='staff_members')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    designation = models.ForeignKey(Designation, on_delete=models.SET_NULL, null=True, blank=True)

    employee_code = models.CharField(max_length=40, unique=True)
    employment_type = models.CharField(max_length=20, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME)
    shift_start = models.TimeField(default='09:00')
    shift_end = models.TimeField(default='18:00')
    joining_date = models.DateField(default=timezone.now)
    base_salary = models.DecimalField(max_digits=10, decimal_places=2, default=35000.00)
    bank_account_last4 = models.CharField(max_length=10, blank=True, null=True)
    pan_number = models.CharField(max_length=20, blank=True, null=True)
    onboarding_completed = models.BooleanField(default=True)
    document_file = models.FileField(upload_to='hr/documents/', blank=True, null=True)

    def __str__(self):
        return f"{self.employee_code} - {self.user.get_full_name() or self.user.username}"


class TeacherPayroll(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        APPROVED = 'APPROVED', 'Approved'
        PAID = 'PAID', 'Paid / Disbursed'

    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payroll_records')
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='payrolls')
    month = models.PositiveSmallIntegerField()
    year = models.PositiveIntegerField()

    basic_pay = models.DecimalField(max_digits=10, decimal_places=2)
    allowances = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    incentives = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    deductions = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    net_salary = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    paid_on = models.DateField(blank=True, null=True)
    transaction_ref = models.CharField(max_length=100, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('employee', 'month', 'year')
        ordering = ['-year', '-month']

    def save(self, *args, **kwargs):
        from decimal import Decimal
        b = Decimal(str(self.basic_pay or 0))
        a = Decimal(str(self.allowances or 0))
        i = Decimal(str(self.incentives or 0))
        d = Decimal(str(self.deductions or 0))
        self.net_salary = max(Decimal('0.00'), (b + a + i) - d)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Payroll {self.month}/{self.year} - {self.employee.username}: ₹{self.net_salary}"


class EmployeePerformanceReview(models.Model):
    employee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='performance_reviews')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='conducted_reviews')
    review_period = models.CharField(max_length=50, help_text="e.g. Q1 2026")
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=4.5)
    strengths = models.TextField()
    areas_for_improvement = models.TextField(blank=True, null=True)
    reviewed_at = models.DateField(default=timezone.now)

    class Meta:
        ordering = ['-reviewed_at']

    def __str__(self):
        return f"Review ({self.review_period}) - {self.employee.username}: {self.rating}/5"
