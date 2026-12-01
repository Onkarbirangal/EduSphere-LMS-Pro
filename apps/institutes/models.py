from django.db import models
from django.conf import settings

class Institute(models.Model):
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=200, unique=True)
    logo = models.ImageField(upload_to='institutes/logos/', blank=True, null=True)
    website = models.URLField(blank=True, null=True)
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    address = models.TextField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class Branch(models.Model):
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='branches')
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=50, unique=True)
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    branch_admin = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='administered_branches'
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Branches'

    def __str__(self):
        return f"{self.name} - {self.city} ({self.code})"


class Classroom(models.Model):
    class RoomType(models.TextChoices):
        LECTURE_HALL = 'LECTURE_HALL', 'Lecture Hall'
        LAB = 'LAB', 'Computer/Science Lab'
        SEMINAR_ROOM = 'SEMINAR_ROOM', 'Seminar Room'
        STUDY_ROOM = 'STUDY_ROOM', 'Study Room'
        VIRTUAL = 'VIRTUAL', 'Virtual Classroom'

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='classrooms')
    room_number = models.CharField(max_length=30)
    name = models.CharField(max_length=100)
    capacity = models.PositiveIntegerField(default=40)
    room_type = models.CharField(max_length=30, choices=RoomType.choices, default=RoomType.LECTURE_HALL)
    has_projector = models.BooleanField(default=True)
    has_camera = models.BooleanField(default=False)
    has_air_conditioning = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} (Room {self.room_number}) - Cap: {self.capacity}"


class AcademicYear(models.Model):
    name = models.CharField(max_length=50, help_text="e.g. 2026-2027")
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} {'(Current)' if self.is_current else ''}"


class Timetable(models.Model):
    DAYS_OF_WEEK = [
        (0, 'Monday'),
        (1, 'Tuesday'),
        (2, 'Wednesday'),
        (3, 'Thursday'),
        (4, 'Friday'),
        (5, 'Saturday'),
        (6, 'Sunday'),
    ]
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='timetables')
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE)
    day_of_week = models.IntegerField(choices=DAYS_OF_WEEK)
    start_time = models.TimeField()
    end_time = models.TimeField()
    subject = models.CharField(max_length=150)
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='timetable_entries'
    )
    batch_name = models.CharField(max_length=100, blank=True, null=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['day_of_week', 'start_time']

    def __str__(self):
        return f"{self.get_day_of_week_display()}: {self.subject} ({self.start_time.strftime('%H:%M')} - {self.end_time.strftime('%H:%M')})"


class TenantConfiguration(models.Model):
    institute = models.OneToOneField(Institute, on_delete=models.CASCADE, related_name='config')
    primary_color = models.CharField(max_length=20, default='#2563eb')
    accent_color = models.CharField(max_length=20, default='#0ea5e9')
    tagline = models.CharField(max_length=255, default='Enterprise Learning & Institute Platform')
    custom_domain = models.CharField(max_length=255, blank=True, null=True)
    gstin = models.CharField(max_length=30, blank=True, null=True, help_text="Institute GST Identification Number")

    # Tenant payment config (server-side only, never exposed raw)
    use_custom_razorpay = models.BooleanField(default=False)
    razorpay_key_id = models.CharField(max_length=120, blank=True, null=True)
    razorpay_key_secret = models.CharField(max_length=255, blank=True, null=True)

    # AI & Storage Policies
    ai_enabled = models.BooleanField(default=True)
    ai_daily_requests_per_user = models.PositiveIntegerField(default=30)
    storage_limit_mb = models.PositiveIntegerField(default=5120, help_text="Default 5 GB")
    storage_used_mb = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

    # Localization & Operations
    default_language = models.CharField(max_length=10, choices=[('en', 'English'), ('mr', 'Marathi'), ('hi', 'Hindi')], default='en')
    contact_email = models.EmailField(blank=True, null=True)
    contact_phone = models.CharField(max_length=30, blank=True, null=True)
    certificate_subtitle = models.CharField(max_length=255, default='Verified Academic Achievement')
    email_footer_text = models.CharField(max_length=255, default='Sent via EduSphere LMS Pro')
    allow_self_registration = models.BooleanField(default=True)
    maintenance_mode = models.BooleanField(default=False)
    data_retention_days = models.PositiveIntegerField(default=1825, help_text="Default 5 years retention policy")

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Tenant Config: {self.institute.name}"


class InstituteSubscription(models.Model):
    class PlanTier(models.TextChoices):
        FREE = 'FREE', 'Free Plan'
        BASIC = 'BASIC', 'Basic Plan'
        STARTER = 'STARTER', 'Starter Plan'
        PROFESSIONAL = 'PROFESSIONAL', 'Professional Plan'
        BUSINESS = 'BUSINESS', 'Business Plan'
        ENTERPRISE = 'ENTERPRISE', 'Enterprise Plan'

    class BillingCycle(models.TextChoices):
        MONTHLY = 'MONTHLY', 'Monthly Billing'
        ANNUAL = 'ANNUAL', 'Annual Billing'

    class Status(models.TextChoices):
        TRIAL = 'TRIAL', 'Trial Active'
        ACTIVE = 'ACTIVE', 'Active Subscription'
        PAST_DUE = 'PAST_DUE', 'Past Due'
        EXPIRED = 'EXPIRED', 'Expired'
        CANCELLED = 'CANCELLED', 'Cancelled'

    institute = models.OneToOneField(Institute, on_delete=models.CASCADE, related_name='saas_subscription')
    plan_tier = models.CharField(max_length=20, choices=PlanTier.choices, default=PlanTier.PROFESSIONAL)
    billing_cycle = models.CharField(max_length=15, choices=BillingCycle.choices, default=BillingCycle.MONTHLY)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    price_amount = models.DecimalField(max_digits=10, decimal_places=2, default=4999.00)
    trial_ends_at = models.DateField(blank=True, null=True)
    start_date = models.DateField()
    end_date = models.DateField()
    auto_renew = models.BooleanField(default=True)

    # Usage Quotas
    max_users = models.PositiveIntegerField(default=500)
    max_courses = models.PositiveIntegerField(default=50)
    max_branches = models.PositiveIntegerField(default=5)
    max_storage_mb = models.PositiveIntegerField(default=10240)
    ai_monthly_token_limit = models.PositiveIntegerField(default=500000)

    last_invoice_number = models.CharField(max_length=80, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.institute.name} - {self.get_plan_tier_display()} ({self.get_status_display()})"

    @property
    def is_valid_subscription(self):
        from django.utils import timezone
        today = timezone.now().date()
        return self.status in [self.Status.ACTIVE, self.Status.TRIAL] and self.end_date >= today

    def check_limits(self):
        from apps.accounts.models import User
        from apps.courses.models import Course
        user_count = User.objects.filter(institute=self.institute).count()
        course_count = Course.objects.filter(institute=self.institute).count()
        branch_count = self.institute.branches.count()
        return {
            'users_used': user_count,
            'users_limit': self.max_users,
            'users_ok': user_count < self.max_users,
            'courses_used': course_count,
            'courses_limit': self.max_courses,
            'courses_ok': course_count < self.max_courses,
            'branches_used': branch_count,
            'branches_limit': self.max_branches,
            'branches_ok': branch_count < self.max_branches,
        }
