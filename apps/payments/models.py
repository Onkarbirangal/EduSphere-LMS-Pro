from django.db import models
from django.conf import settings
from apps.courses.models import Course
from apps.institutes.models import Institute, Branch, AcademicYear

class PaymentOrder(models.Model):
    class Purpose(models.TextChoices):
        COURSE_PURCHASE = 'COURSE_PURCHASE', 'Course Enrollment Purchase'
        BOOK_PURCHASE = 'BOOK_PURCHASE', 'Book Store Purchase'
        OFFLINE_FEE = 'OFFLINE_FEE', 'Offline Batch Tuition Fee'
        HOSTEL_FEE = 'HOSTEL_FEE', 'Hostel Accommodation Fee'
        TRANSPORT_FEE = 'TRANSPORT_FEE', 'Campus Transport Fee'
        SUBSCRIPTION = 'SUBSCRIPTION', 'Platform Subscription Plan'
        EXAM_FEE = 'EXAM_FEE', 'Certification / Exam Fee'

    class Status(models.TextChoices):
        CREATED = 'CREATED', 'Order Created'
        AUTHORIZED = 'AUTHORIZED', 'Authorized'
        SUCCESS = 'SUCCESS', 'Payment Success / Captured'
        FAILED = 'FAILED', 'Payment Failed'
        REFUNDED = 'REFUNDED', 'Refunded'

    order_id = models.CharField(max_length=100, unique=True, help_text="EduSphere internal order reference")
    razorpay_order_id = models.CharField(max_length=100, blank=True, null=True, unique=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_signature = models.CharField(max_length=255, blank=True, null=True)
    
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payments')
    purpose = models.CharField(max_length=25, choices=Purpose.choices, default=Purpose.COURSE_PURCHASE)
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='payment_records')
    book_order = models.ForeignKey('library.BookOrder', on_delete=models.SET_NULL, null=True, blank=True, related_name='payment_records')
    
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default='INR')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CREATED)
    
    payment_method = models.CharField(max_length=50, blank=True, null=True, help_text="e.g. UPI, NetBanking, Card")
    notes = models.TextField(blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.order_id} - {self.user.username} (₹{self.amount}) - {self.get_status_display()}"


class Invoice(models.Model):
    invoice_number = models.CharField(max_length=60, unique=True)
    payment = models.OneToOneField(PaymentOrder, on_delete=models.CASCADE, related_name='invoice')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='invoices')
    
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=18.00, help_text="GST / Tax percentage")
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    
    pdf_file = models.FileField(upload_to='invoices/', blank=True, null=True)
    gstin = models.CharField(max_length=30, blank=True, null=True)
    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True)
    issued_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-issued_date']

    def __str__(self):
        return f"Invoice #{self.invoice_number} - ₹{self.total_amount}"


class Refund(models.Model):
    class Status(models.TextChoices):
        REQUESTED = 'REQUESTED', 'Refund Requested'
        APPROVED = 'APPROVED', 'Approved by Admin'
        PROCESSED = 'PROCESSED', 'Processed / Refunded'
        REJECTED = 'REJECTED', 'Rejected'

    payment = models.ForeignKey(PaymentOrder, on_delete=models.CASCADE, related_name='refunds')
    refund_id = models.CharField(max_length=100, unique=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    admin_notes = models.TextField(blank=True, null=True)
    requested_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Refund #{self.refund_id} for Payment {self.payment.order_id} (₹{self.amount})"


class FeeStructure(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='fee_structures')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='fee_structures')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='fee_structures')
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE)
    
    total_fee = models.DecimalField(max_digits=10, decimal_places=2)
    admission_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    installment_count = models.PositiveIntegerField(default=3)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.course.title} Fee Structure - {self.branch.name} (₹{self.total_fee})"


class FeeInstallment(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PARTIAL = 'PARTIAL', 'Partially Paid'
        PAID = 'PAID', 'Fully Paid'
        OVERDUE = 'OVERDUE', 'Overdue'

    class PaymentMode(models.TextChoices):
        CASH = 'CASH', 'Cash'
        UPI = 'UPI', 'UPI / QR'
        BANK_TRANSFER = 'BANK_TRANSFER', 'Bank Transfer'
        CARD = 'CARD', 'Credit / Debit Card'
        RAZORPAY = 'RAZORPAY', 'Razorpay Online'

    fee_structure = models.ForeignKey(FeeStructure, on_delete=models.CASCADE, related_name='installments')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='fee_installments')
    installment_number = models.PositiveIntegerField(default=1)
    
    amount_due = models.DecimalField(max_digits=10, decimal_places=2)
    late_fee_applied = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    due_date = models.DateField()
    paid_date = models.DateField(blank=True, null=True)
    
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    payment_mode = models.CharField(max_length=20, choices=PaymentMode.choices, default=PaymentMode.UPI)
    receipt_number = models.CharField(max_length=60, blank=True, null=True, unique=True)
    remarks = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['due_date']

    def __str__(self):
        return f"Inst #{self.installment_number} for {self.student.username}: ₹{self.amount_paid}/{self.amount_due}"


class SubscriptionPlan(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    duration_days = models.PositiveIntegerField(default=30, help_text="e.g. 30 for Monthly, 365 for Yearly")
    features_list = models.TextField(help_text="One feature per line")
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} (₹{self.price} / {self.duration_days} days)"


class UserSubscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='subscriptions')
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.CASCADE, related_name='subscriptions')
    start_date = models.DateField(auto_now_add=True)
    end_date = models.DateField()
    is_active = models.BooleanField(default=True)
    payment = models.ForeignKey(PaymentOrder, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.plan.name} (Expires: {self.end_date})"


class Vendor(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='vendors')
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100, default='Infrastructure / Services')
    contact_person = models.CharField(max_length=150, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=25, blank=True, null=True)
    gst_number = models.CharField(max_length=30, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.category})"


class Expense(models.Model):
    class Category(models.TextChoices):
        INFRASTRUCTURE = 'INFRASTRUCTURE', 'Campus & Classroom Rent'
        FACULTY_PAYOUT = 'FACULTY_PAYOUT', 'Teacher / Staff Payroll'
        SOFTWARE_CLOUD = 'SOFTWARE_CLOUD', 'Cloud, AI & Streaming'
        MARKETING = 'MARKETING', 'Admissions & Marketing'
        LIBRARY_STOCK = 'LIBRARY_STOCK', 'Library Books & Equipment'
        UTILITIES = 'UTILITIES', 'Electricity & Internet'
        OTHER = 'OTHER', 'Miscellaneous'

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='expenses')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.SET_NULL, null=True, blank=True, related_name='expenses')
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=25, choices=Category.choices, default=Category.OTHER)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField()
    reference_number = models.CharField(max_length=100, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-expense_date']

    def __str__(self):
        return f"{self.title} - ₹{self.amount} ({self.expense_date})"


class PaymentReconciliation(models.Model):
    class Status(models.TextChoices):
        MATCHED = 'MATCHED', 'Matched & Reconciled'
        DISCREPANCY = 'DISCREPANCY', 'Discrepancy Flagged'
        PENDING = 'PENDING', 'Pending Settlement'

    payment = models.OneToOneField(PaymentOrder, on_delete=models.CASCADE, related_name='reconciliation')
    gateway_settlement_id = models.CharField(max_length=120, blank=True, null=True)
    settled_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    gateway_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    tax_on_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.MATCHED)
    reconciled_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Reconcile {self.payment.order_id}: {self.status}"


class BudgetAllocation(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='budgets')
    department_name = models.CharField(max_length=150)
    category = models.CharField(max_length=25, choices=Expense.Category.choices, default=Expense.Category.INFRASTRUCTURE)
    fiscal_year = models.CharField(max_length=20, default='2026-2027')
    allocated_amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Budget {self.department_name} ({self.fiscal_year}): ₹{self.allocated_amount}"
