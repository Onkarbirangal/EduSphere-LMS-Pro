from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _
import uuid

class CustomRole(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120)
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True, related_name='custom_roles')
    description = models.TextField(blank=True, null=True)
    is_system = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('slug', 'institute')

    def __str__(self):
        return f"{self.name} ({self.institute.name if self.institute else 'Platform'})"


class RolePermission(models.Model):
    role = models.ForeignKey(CustomRole, on_delete=models.CASCADE, related_name='permissions')
    module_name = models.CharField(max_length=80, help_text="e.g. courses, payments, hr, placement, ai_assistant, students")
    can_read = models.BooleanField(default=True)
    can_write = models.BooleanField(default=False)
    can_update = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)
    branch_scoped = models.BooleanField(default=False)

    class Meta:
        unique_together = ('role', 'module_name')

    def __str__(self):
        return f"{self.role.name} -> {self.module_name}"


class User(AbstractUser):
    class Roles(models.TextChoices):
        SUPER_ADMIN = 'SUPER_ADMIN', _('Super Admin')
        SAAS_ADMIN = 'SAAS_ADMIN', _('SaaS Platform Admin')
        INSTITUTE_OWNER = 'INSTITUTE_OWNER', _('Institute Owner')
        INSTITUTE_ADMIN = 'INSTITUTE_ADMIN', _('Institute Admin')
        PRINCIPAL = 'PRINCIPAL', _('Principal / Dean')
        HOD = 'HOD', _('Head of Department (HOD)')
        BRANCH_ADMIN = 'BRANCH_ADMIN', _('Branch Admin')
        ACADEMIC_COORDINATOR = 'ACADEMIC_COORDINATOR', _('Academic Coordinator')
        TEACHER = 'TEACHER', _('Teacher / Lecturer')
        ASSISTANT_TEACHER = 'ASSISTANT_TEACHER', _('Assistant Teacher')
        STUDENT = 'STUDENT', _('Student')
        PARENT = 'PARENT', _('Parent / Guardian')
        RECRUITER = 'RECRUITER', _('Campus Recruiter')
        ACCOUNTANT = 'ACCOUNTANT', _('Accountant')
        LIBRARIAN = 'LIBRARIAN', _('Librarian')
        HR_MANAGER = 'HR_MANAGER', _('HR Manager')
        TRANSPORT_MANAGER = 'TRANSPORT_MANAGER', _('Transport Manager')
        HOSTEL_WARDEN = 'HOSTEL_WARDEN', _('Hostel Warden')
        SUPPORT_AGENT = 'SUPPORT_AGENT', _('Support Agent')
        SUPPORT_STAFF = 'SUPPORT_STAFF', _('Support Staff')
        PLACEMENT_OFFICER = 'PLACEMENT_OFFICER', _('Placement Officer')
        CONTENT_MANAGER = 'CONTENT_MANAGER', _('Content Manager')

    role = models.CharField(max_length=30, choices=Roles.choices, default=Roles.STUDENT)
    custom_role = models.ForeignKey(CustomRole, on_delete=models.SET_NULL, null=True, blank=True, related_name='users')
    institute = models.ForeignKey('institutes.Institute', on_delete=models.SET_NULL, null=True, blank=True, related_name='users')
    branch = models.ForeignKey('institutes.Branch', on_delete=models.SET_NULL, null=True, blank=True, related_name='users')

    phone = models.CharField(max_length=20, blank=True, null=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    bio = models.TextField(blank=True, null=True)
    date_of_birth = models.DateField(blank=True, null=True)
    gender = models.CharField(max_length=15, choices=[
        ('MALE', 'Male'), ('FEMALE', 'Female'), ('OTHER', 'Other')
    ], blank=True, null=True)
    is_verified = models.BooleanField(default=False)
    is_suspended = models.BooleanField(default=False)
    suspension_reason = models.CharField(max_length=255, blank=True, null=True)
    two_factor_enabled = models.BooleanField(default=False)
    last_activity = models.DateTimeField(blank=True, null=True)

    # Privacy & Consent
    consent_given = models.BooleanField(default=True)
    consent_timestamp = models.DateTimeField(blank=True, null=True)
    data_export_requested_at = models.DateTimeField(blank=True, null=True)
    deletion_requested_at = models.DateTimeField(blank=True, null=True)
    
    # Custom metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_joined']

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"

    @property
    def is_superadmin(self):
        return self.is_superuser or self.role in [self.Roles.SUPER_ADMIN, self.Roles.SAAS_ADMIN]

    @property
    def is_platform_admin(self):
        return self.is_superuser or self.role in [self.Roles.SUPER_ADMIN, self.Roles.SAAS_ADMIN]

    @property
    def is_admin_or_staff(self):
        return self.role in [
            self.Roles.SUPER_ADMIN,
            self.Roles.SAAS_ADMIN,
            self.Roles.INSTITUTE_OWNER,
            self.Roles.INSTITUTE_ADMIN,
            self.Roles.PRINCIPAL,
            self.Roles.HOD,
            self.Roles.BRANCH_ADMIN,
            self.Roles.ACADEMIC_COORDINATOR,
            self.Roles.ACCOUNTANT,
            self.Roles.LIBRARIAN,
            self.Roles.HR_MANAGER,
            self.Roles.TRANSPORT_MANAGER,
            self.Roles.HOSTEL_WARDEN,
            self.Roles.SUPPORT_AGENT,
            self.Roles.SUPPORT_STAFF,
            self.Roles.PLACEMENT_OFFICER,
            self.Roles.CONTENT_MANAGER,
        ] or self.is_staff or self.is_superuser

    @property
    def is_teacher_user(self):
        return self.role in [self.Roles.TEACHER, self.Roles.ASSISTANT_TEACHER]

    @property
    def is_student_user(self):
        return self.role == self.Roles.STUDENT

    @property
    def is_parent_user(self):
        return self.role == self.Roles.PARENT

    def has_module_permission(self, module_name, action='read'):
        if self.is_superadmin or self.role in [self.Roles.INSTITUTE_OWNER, self.Roles.INSTITUTE_ADMIN]:
            return True
        if self.custom_role:
            perm = self.custom_role.permissions.filter(module_name=module_name).first()
            if perm:
                return getattr(perm, f'can_{action}', False)
        return False

    @property
    def avatar_url(self):
        if self.avatar and hasattr(self.avatar, 'url'):
            return self.avatar.url
        return '/static/images/default-avatar.png'

    def get_dashboard_url(self):
        if self.is_superadmin or self.role in [
            self.Roles.INSTITUTE_OWNER, self.Roles.INSTITUTE_ADMIN,
            self.Roles.PRINCIPAL, self.Roles.HOD,
            self.Roles.BRANCH_ADMIN, self.Roles.ACADEMIC_COORDINATOR
        ]:
            return 'admin_dashboard'
        elif self.role == self.Roles.HR_MANAGER:
            return 'hr_dashboard'
        elif self.role in [self.Roles.PLACEMENT_OFFICER, self.Roles.RECRUITER]:
            return 'placement_portal'
        elif self.role == self.Roles.ACCOUNTANT:
            return 'finance_dashboard'
        elif self.role == self.Roles.LIBRARIAN:
            return 'admin_library'
        elif self.role == self.Roles.TRANSPORT_MANAGER:
            return 'transport_erp'
        elif self.role == self.Roles.HOSTEL_WARDEN:
            return 'hostel_erp'
        elif self.role in [self.Roles.SUPPORT_AGENT, self.Roles.SUPPORT_STAFF]:
            return 'help_center'
        elif self.role == self.Roles.CONTENT_MANAGER:
            return 'teacher_videos'
        elif self.is_teacher_user:
            return 'teacher_dashboard'
        elif self.is_parent_user:
            return 'parent_dashboard'
        return 'student_dashboard'


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    address = models.TextField(blank=True, null=True)
    city = models.CharField(max_length=100, blank=True, null=True)
    state = models.CharField(max_length=100, blank=True, null=True)
    country = models.CharField(max_length=100, default='India')
    postal_code = models.CharField(max_length=20, blank=True, null=True)
    emergency_contact = models.CharField(max_length=20, blank=True, null=True)
    id_proof = models.FileField(upload_to='id_proofs/', blank=True, null=True)
    language_preference = models.CharField(max_length=10, choices=[
        ('en', 'English'), ('mr', 'Marathi'), ('hi', 'Hindi')
    ], default='en')
    dark_mode = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user.username}"


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    roll_number = models.CharField(max_length=50, blank=True, null=True, unique=True)
    registration_number = models.CharField(max_length=50, blank=True, null=True, unique=True)
    academic_level = models.CharField(max_length=100, blank=True, null=True)
    admission_date = models.DateField(blank=True, null=True)
    parent_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='children_students')
    blood_group = models.CharField(max_length=10, blank=True, null=True)
    learning_streak = models.PositiveIntegerField(default=1)
    gamification_points = models.PositiveIntegerField(default=50)
    education_history = models.TextField(blank=True, null=True)
    skills = models.CharField(max_length=500, blank=True, null=True)
    resume_file = models.FileField(upload_to='students/resumes/', blank=True, null=True)
    qr_token = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)

    def __str__(self):
        return f"Student: {self.user.username} ({self.roll_number or 'Unassigned'})"


class TeacherProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    employee_id = models.CharField(max_length=50, blank=True, null=True, unique=True)
    qualification = models.CharField(max_length=255, blank=True, null=True)
    specialization = models.CharField(max_length=255, blank=True, null=True)
    skills = models.CharField(max_length=500, blank=True, null=True)
    years_of_experience = models.PositiveIntegerField(default=0)
    salary_or_hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    commission_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=10.00)
    joining_date = models.DateField(blank=True, null=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=5.00)
    onboarding_completed = models.BooleanField(default=True)

    def __str__(self):
        return f"Teacher: {self.user.get_full_name() or self.user.username} ({self.specialization or 'General'})"


class ParentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='parent_profile')
    occupation = models.CharField(max_length=100, blank=True, null=True)
    relationship = models.CharField(max_length=50, default='Guardian')
    alternate_phone = models.CharField(max_length=20, blank=True, null=True)

    def __str__(self):
        return f"Parent: {self.user.username}"


class LoginHistory(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='login_history')
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.CharField(max_length=255, blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='SUCCESS')

    class Meta:
        ordering = ['-timestamp']


class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    action = models.CharField(max_length=100)
    target_model = models.CharField(max_length=100, blank=True, null=True)
    target_id = models.CharField(max_length=100, blank=True, null=True)
    details = models.TextField(blank=True, null=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user} - {self.action} on {self.target_model} at {self.created_at}"


class UserSession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tracked_sessions')
    session_key = models.CharField(max_length=100, unique=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.CharField(max_length=255, blank=True, null=True)
    device_label = models.CharField(max_length=100, default='Web Browser')
    is_active = models.BooleanField(default=True)
    last_seen = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-last_seen']

    def __str__(self):
        return f"Session {self.session_key[:8]} for {self.user.username}"


class ParentStudentRelationship(models.Model):
    class RelationType(models.TextChoices):
        FATHER = 'FATHER', 'Father'
        MOTHER = 'MOTHER', 'Mother'
        GUARDIAN = 'GUARDIAN', 'Legal Guardian'

    parent = models.ForeignKey(User, on_delete=models.CASCADE, related_name='parent_links')
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='student_parent_links')
    relationship_type = models.CharField(max_length=20, choices=RelationType.choices, default=RelationType.GUARDIAN)
    is_primary = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=True)
    can_view_fees = models.BooleanField(default=True)
    can_view_results = models.BooleanField(default=True)
    can_view_attendance = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('parent', 'student')

    def __str__(self):
        return f"{self.parent.username} -> {self.student.username} ({self.get_relationship_type_display()})"


class StudentAdmission(models.Model):
    class Status(models.TextChoices):
        APPLIED = 'APPLIED', 'Application Submitted'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
        APPROVED = 'APPROVED', 'Admitted / Approved'
        ONBOARDED = 'ONBOARDED', 'Onboarding Completed'
        REJECTED = 'REJECTED', 'Rejected'

    application_number = models.CharField(max_length=50, unique=True)
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, related_name='admissions')
    branch = models.ForeignKey('institutes.Branch', on_delete=models.SET_NULL, null=True, blank=True)
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='admissions')
    target_course = models.ForeignKey('courses.Course', on_delete=models.SET_NULL, null=True, blank=True)
    target_batch = models.ForeignKey('batches.Batch', on_delete=models.SET_NULL, null=True, blank=True)

    guardian_name = models.CharField(max_length=150)
    guardian_phone = models.CharField(max_length=25)
    previous_education = models.TextField(blank=True, null=True)
    documents_verified = models.BooleanField(default=False)
    onboarding_completed = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.APPLIED)

    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_admissions')
    reviewed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f"Admission #{self.application_number} - {self.student.username} ({self.get_status_display()})"


class StudentDisciplinaryRecord(models.Model):
    class Severity(models.TextChoices):
        LOW = 'LOW', 'Minor Notice'
        MEDIUM = 'MEDIUM', 'Warning'
        HIGH = 'HIGH', 'Major Disciplinary Action'
        CRITICAL = 'CRITICAL', 'Suspension / Expulsion Review'

    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='disciplinary_records')
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    reported_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='reported_discipline')
    severity = models.CharField(max_length=15, choices=Severity.choices, default=Severity.LOW)
    title = models.CharField(max_length=200)
    description = models.TextField()
    action_taken = models.TextField(blank=True, null=True)
    is_confidential = models.BooleanField(default=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']

    def __str__(self):
        return f"[{self.severity}] {self.student.username}: {self.title}"


class StudentTransferLog(models.Model):
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='batch_transfers')
    from_batch = models.ForeignKey('batches.Batch', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    to_batch = models.ForeignKey('batches.Batch', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    transferred_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    reason = models.TextField(blank=True, null=True)
    is_promotion = models.BooleanField(default=False)
    transferred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-transferred_at']

    def __str__(self):
        return f"Transfer {self.student.username}: {self.from_batch} -> {self.to_batch}"


class UserVerificationToken(models.Model):
    class TokenType(models.TextChoices):
        EMAIL_VERIFY = 'EMAIL_VERIFY', 'Email Verification'
        PASSWORD_RESET = 'PASSWORD_RESET', 'Password Reset'
        TWO_FACTOR_OTP = 'TWO_FACTOR_OTP', 'Two-Factor Login OTP'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='verification_tokens')
    token_type = models.CharField(max_length=20, choices=TokenType.choices)
    token = models.CharField(max_length=100, unique=True)
    otp_code = models.CharField(max_length=10, blank=True, default='')
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} [{self.token_type}]"
