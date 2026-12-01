import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone


# ==========================================
# A. STUDENT DOCUMENT CENTER
# ==========================================
class StudentDocument(models.Model):
    class DocumentType(models.TextChoices):
        MARKSHEET = 'MARKSHEET', 'Academic Marksheet / Transcript'
        TRANSFER_CERT = 'TRANSFER_CERT', 'Transfer / Leaving Certificate'
        ID_PROOF = 'ID_PROOF', 'Government Photo ID / Aadhaar'
        INCOME_CERT = 'INCOME_CERT', 'Income Certificate'
        CASTE_CERT = 'CASTE_CERT', 'Category / Caste Certificate'
        MEDICAL = 'MEDICAL', 'Medical Fitness Record'
        OTHER = 'OTHER', 'Other Academic Document'

    class VerificationStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending Verification'
        VERIFIED = 'VERIFIED', 'Verified & Approved'
        REJECTED = 'REJECTED', 'Rejected / Re-upload Required'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='campus_documents')
    document_type = models.CharField(max_length=25, choices=DocumentType.choices, default=DocumentType.MARKSHEET)
    title = models.CharField(max_length=200)
    document_file = models.FileField(upload_to='campus_ops/student_documents/')
    expiry_date = models.DateField(blank=True, null=True)
    verification_status = models.CharField(
        max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_documents'
    )
    verification_notes = models.CharField(max_length=255, blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-uploaded_at']

    @property
    def is_expired(self):
        return bool(self.expiry_date and self.expiry_date < timezone.now().date())

    @property
    def is_expiring_soon(self):
        if not self.expiry_date:
            return False
        delta = (self.expiry_date - timezone.now().date()).days
        return 0 <= delta <= 30

    def __str__(self):
        return f"{self.student.username} - {self.title} ({self.verification_status})"


# ==========================================
# B. DIGITAL ID CARDS (STUDENT / TEACHER / STAFF)
# ==========================================
class DigitalIDCard(models.Model):
    class CardType(models.TextChoices):
        STUDENT = 'STUDENT', 'Student ID Card'
        TEACHER = 'TEACHER', 'Faculty / Teacher ID Card'
        STAFF = 'STAFF', 'Institute Staff ID Card'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='digital_id_cards')
    card_type = models.CharField(max_length=15, choices=CardType.choices, default=CardType.STUDENT)
    card_number = models.CharField(max_length=50, unique=True)
    qr_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    department_or_batch = models.CharField(max_length=150, blank=True, default='')
    blood_group = models.CharField(max_length=10, blank=True, default='O+')
    emergency_contact = models.CharField(max_length=30, blank=True, default='')
    valid_until = models.DateField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-issued_at']

    def __str__(self):
        return f"{self.card_number} - {self.user.username} ({self.card_type})"


# ==========================================
# C. PARENT-TEACHER MEETINGS (PTM)
# ==========================================
class PTMAvailability(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ptm_slots')
    meeting_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    mode = models.CharField(max_length=20, choices=[('IN_PERSON', 'In-Person Campus'), ('NATIVE_LIVE', 'EduSphere Live Room')], default='NATIVE_LIVE')
    location_or_room = models.CharField(max_length=120, default='Faculty Room A')
    is_booked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['meeting_date', 'start_time']

    def __str__(self):
        return f"{self.teacher.get_full_name() or self.teacher.username} ({self.meeting_date} {self.start_time})"


class ParentTeacherMeeting(models.Model):
    class Status(models.TextChoices):
        BOOKED = 'BOOKED', 'Booked / Scheduled'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    availability = models.OneToOneField(PTMAvailability, on_delete=models.CASCADE, related_name='booking')
    parent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='booked_ptms')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='student_ptms')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='teacher_ptms')
    agenda = models.CharField(max_length=255, default='Academic Progress & Attendance Review')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.BOOKED)
    meeting_notes = models.TextField(blank=True, null=True)
    follow_up_task = models.CharField(max_length=255, blank=True, null=True)
    booked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-booked_at']

    def __str__(self):
        return f"PTM: {self.parent.username} <-> {self.teacher.username} for {self.student.username}"


# ==========================================
# D. ACADEMIC PROMOTION
# ==========================================
class AcademicPromotionRecord(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Promoted & Approved'
        HELD_BACK = 'HELD_BACK', 'Detained / Backlog Hold'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='promotion_records')
    from_term = models.CharField(max_length=100, help_text="e.g. Semester 1 / Grade 10")
    to_term = models.CharField(max_length=100, help_text="e.g. Semester 2 / Grade 11")
    from_batch = models.ForeignKey('batches.Batch', on_delete=models.SET_NULL, null=True, blank=True, related_name='promoted_from')
    to_batch = models.ForeignKey('batches.Batch', on_delete=models.SET_NULL, null=True, blank=True, related_name='promoted_to')
    backlog_count = models.PositiveIntegerField(default=0)
    attendance_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    gpa_or_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    remarks = models.TextField(blank=True, null=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_promotions'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.username}: {self.from_term} -> {self.to_term} ({self.status})"


# ==========================================
# E. SCHOLARSHIP MANAGEMENT
# ==========================================
class ScholarshipScheme(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=40, unique=True)
    description = models.TextField()
    concession_percent = models.DecimalField(max_digits=5, decimal_places=2, default=25.00)
    max_award_amount = models.DecimalField(max_digits=10, decimal_places=2, default=25000.00)
    min_attendance_pct = models.DecimalField(max_digits=5, decimal_places=2, default=75.00)
    min_exam_pct = models.DecimalField(max_digits=5, decimal_places=2, default=65.00)
    max_family_income = models.DecimalField(max_digits=12, decimal_places=2, default=800000.00)
    application_deadline = models.DateField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.concession_percent}% Concession)"


class ScholarshipApplication(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'SUBMITTED', 'Submitted'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Document Verification'
        APPROVED = 'APPROVED', 'Approved & Concession Applied'
        REJECTED = 'REJECTED', 'Rejected'

    scheme = models.ForeignKey(ScholarshipScheme, on_delete=models.CASCADE, related_name='applications')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='scholarship_applications')
    supporting_document = models.ForeignKey(StudentDocument, on_delete=models.SET_NULL, null=True, blank=True)
    declared_family_income = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    statement_of_purpose = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    approved_concession_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    reviewer_notes = models.TextField(blank=True, null=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_scholarships'
    )
    applied_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-applied_at']

    def __str__(self):
        return f"{self.student.username} -> {self.scheme.name} ({self.status})"


# ==========================================
# F. LABORATORY MANAGEMENT
# ==========================================
class Laboratory(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    branch = models.ForeignKey('institutes.Branch', on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=40, unique=True)
    lab_type = models.CharField(max_length=80, default='Computer & AI Lab')
    capacity = models.PositiveIntegerField(default=30)
    in_charge = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.code})"


class LabEquipment(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        ALLOCATED = 'ALLOCATED', 'Allocated to Session'
        MAINTENANCE = 'MAINTENANCE', 'Under Maintenance'

    laboratory = models.ForeignKey(Laboratory, on_delete=models.CASCADE, related_name='equipment_items')
    name = models.CharField(max_length=150)
    asset_tag = models.CharField(max_length=60, unique=True)
    quantity = models.PositiveIntegerField(default=1)
    allocated_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE)

    def __str__(self):
        return f"{self.name} [{self.asset_tag}]"


class LabSchedule(models.Model):
    laboratory = models.ForeignKey(Laboratory, on_delete=models.CASCADE, related_name='schedules')
    course = models.ForeignKey('courses.Course', on_delete=models.SET_NULL, null=True, blank=True)
    batch = models.ForeignKey('batches.Batch', on_delete=models.SET_NULL, null=True, blank=True)
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    session_title = models.CharField(max_length=200)
    scheduled_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-scheduled_date', 'start_time']

    def __str__(self):
        return f"{self.session_title} in {self.laboratory.code}"


class LabPracticalRecord(models.Model):
    schedule = models.ForeignKey(LabSchedule, on_delete=models.CASCADE, related_name='practical_records')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='lab_practicals')
    attended = models.BooleanField(default=True)
    experiment_title = models.CharField(max_length=200)
    score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    remarks = models.CharField(max_length=255, blank=True, null=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.username} - {self.experiment_title} ({self.score})"


class LabMaintenanceLog(models.Model):
    equipment = models.ForeignKey(LabEquipment, on_delete=models.CASCADE, related_name='maintenance_logs')
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    issue_summary = models.CharField(max_length=255)
    is_resolved = models.BooleanField(default=False)
    resolved_notes = models.TextField(blank=True, null=True)
    reported_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Maintenance: {self.equipment.name} ({'Resolved' if self.is_resolved else 'Open'})"


# ==========================================
# G. STUDENT GRIEVANCE MANAGEMENT
# ==========================================
class GrievanceTicket(models.Model):
    class Category(models.TextChoices):
        ACADEMIC = 'ACADEMIC', 'Academic / Grading'
        FACILITY = 'FACILITY', 'Campus Facility & Infrastructure'
        HARASSMENT = 'HARASSMENT', 'Safety / Conduct / Anti-Ragging'
        FEES = 'FEES', 'Fees & Billing'
        TRANSPORT_HOSTEL = 'TRANSPORT_HOSTEL', 'Transport or Hostel'
        OTHER = 'OTHER', 'Other Grievance'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Submitted / Open'
        INVESTIGATING = 'INVESTIGATING', 'Under Investigation'
        RESOLVED = 'RESOLVED', 'Resolved'
        CLOSED = 'CLOSED', 'Closed'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    ticket_code = models.CharField(max_length=40, unique=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='submitted_grievances')
    category = models.CharField(max_length=25, choices=Category.choices, default=Category.ACADEMIC)
    subject = models.CharField(max_length=255)
    description = models.TextField()
    is_confidential = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_grievances'
    )
    resolution_notes = models.TextField(blank=True, null=True)
    satisfaction_rating = models.PositiveSmallIntegerField(blank=True, null=True)
    feedback_comment = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.ticket_code} - {self.subject} ({self.status})"


# ==========================================
# H. VENDOR & PURCHASE MANAGEMENT (PROCUREMENT)
# ==========================================
class PurchaseRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='purchase_requests')
    item_name = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField(default=1)
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=2)
    justification = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_purchase_requests'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"PR #{self.id}: {self.item_name} x{self.quantity} ({self.status})"


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        ISSUED = 'ISSUED', 'PO Issued to Vendor'
        DELIVERED = 'DELIVERED', 'Delivered & Inspected'
        PAID = 'PAID', 'Vendor Paid'

    po_number = models.CharField(max_length=50, unique=True)
    purchase_request = models.ForeignKey(PurchaseRequest, on_delete=models.SET_NULL, null=True, blank=True, related_name='purchase_orders')
    vendor = models.ForeignKey('payments.Vendor', on_delete=models.CASCADE, related_name='purchase_orders')
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    expected_delivery = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ISSUED)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-issued_at']

    def __str__(self):
        return f"{self.po_number} -> {self.vendor.name} (₹{self.total_amount})"


class DeliveryRecord(models.Model):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name='deliveries')
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    received_date = models.DateField(default=timezone.localdate)
    condition_ok = models.BooleanField(default=True)
    challan_number = models.CharField(max_length=80, blank=True, null=True)
    remarks = models.TextField(blank=True, null=True)
    logged_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Delivery for {self.purchase_order.po_number} on {self.received_date}"


class VendorPayment(models.Model):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name='vendor_payments')
    vendor = models.ForeignKey('payments.Vendor', on_delete=models.CASCADE, related_name='vendor_payments')
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2)
    payment_reference = models.CharField(max_length=100)
    paid_date = models.DateField(default=timezone.localdate)
    linked_expense = models.ForeignKey('payments.Expense', on_delete=models.SET_NULL, null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Paid ₹{self.amount_paid} to {self.vendor.name} ({self.payment_reference})"


# ==========================================
# PWA OFFLINE SYNC STUDY NOTES
# ==========================================
class OfflineSyncNote(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='offline_notes')
    client_note_id = models.CharField(max_length=80)
    title = models.CharField(max_length=200)
    body = models.TextField()
    client_updated_at = models.DateTimeField()
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'client_note_id')
        ordering = ['-client_updated_at']

    def __str__(self):
        return f"Note({self.user.username}): {self.title}"


# ==========================================
# V5.0 PUBLIC WEBSITE & ONBOARDING MODELS
# ==========================================
class BlogPost(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    title = models.CharField(max_length=240)
    slug = models.SlugField(max_length=250, unique=True)
    category = models.CharField(max_length=100, default='EdTech & Pedagogy')
    excerpt = models.CharField(max_length=400)
    content = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    is_published = models.BooleanField(default=True)
    published_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-published_at']

    def __str__(self):
        return self.title


class DemoRequest(models.Model):
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=30)
    organization_name = models.CharField(max_length=200)
    student_volume = models.CharField(max_length=80, default='100-500 Students')
    message = models.TextField(blank=True, default='')
    request_type = models.CharField(max_length=20, choices=[('DEMO', 'Live Demo'), ('CONTACT', 'General Contact')], default='DEMO')
    is_contacted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.request_type}: {self.organization_name} ({self.full_name})"


class InstituteOnboardingRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Verification'
        APPROVED = 'APPROVED', 'Provisioned & Active'
        REJECTED = 'REJECTED', 'Declined'

    institute_name = models.CharField(max_length=200)
    institute_code = models.CharField(max_length=40)
    admin_name = models.CharField(max_length=150)
    admin_email = models.EmailField()
    admin_phone = models.CharField(max_length=30)
    city = models.CharField(max_length=100, default='Pune')
    desired_plan = models.CharField(max_length=30, default='PROFESSIONAL')
    affiliation_details = models.CharField(max_length=255, blank=True, default='')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.institute_name} ({self.status})"


# ==========================================
# V6.0 UNIVERSITY / COLLEGE GOVERNANCE & NEP/CBCS
# ==========================================
class UniversityAffiliation(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, related_name='affiliations')
    university_name = models.CharField(max_length=220)
    affiliation_code = models.CharField(max_length=80)
    accreditation_body = models.CharField(max_length=80, default='NAAC', help_text="NAAC, NBA, AICTE, UGC")
    accreditation_grade = models.CharField(max_length=30, default='A+', help_text="e.g. A++, A+, Tier-1")
    valid_until = models.DateField(blank=True, null=True)
    evidence_document = models.FileField(upload_to='campus_ops/accreditation/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.institute.name} -> {self.university_name} ({self.accreditation_body} {self.accreditation_grade})"


class AcademicProgram(models.Model):
    class Framework(models.TextChoices):
        NEP_2020 = 'NEP_2020', 'NEP 2020 Multidisciplinary Credit System'
        CBCS = 'CBCS', 'Choice Based Credit System (CBCS)'
        TRADITIONAL = 'TRADITIONAL', 'Annual / Traditional Curriculum'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, related_name='academic_programs')
    affiliation = models.ForeignKey(UniversityAffiliation, on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=40, unique=True)
    degree_level = models.CharField(max_length=60, default='Undergraduate (UG)')
    framework = models.CharField(max_length=20, choices=Framework.choices, default=Framework.NEP_2020)
    total_semesters = models.PositiveSmallIntegerField(default=8)
    total_credits = models.PositiveIntegerField(default=160)
    total_seats = models.PositiveIntegerField(default=120)
    reserved_quotas_json = models.JSONField(default=dict, blank=True, help_text="Category seat split e.g. GENERAL/OBC/SC/ST/EWS")
    syllabus_summary = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.code} - {self.get_framework_display()})"


class ResearchAndInternshipRecord(models.Model):
    class RecordType(models.TextChoices):
        RESEARCH = 'RESEARCH', 'Research Paper / Capstone Project'
        VIVA = 'VIVA', 'Viva / Practical Evaluation'
        INTERNSHIP = 'INTERNSHIP', 'Industry Internship Record'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    program = models.ForeignKey(AcademicProgram, on_delete=models.SET_NULL, null=True, blank=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='research_internships')
    mentor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='mentored_projects')
    record_type = models.CharField(max_length=20, choices=RecordType.choices, default=RecordType.RESEARCH)
    title = models.CharField(max_length=240)
    organization_or_journal = models.CharField(max_length=200, blank=True, default='')
    credits_earned = models.DecimalField(max_digits=4, decimal_places=1, default=4.0)
    score_or_grade = models.CharField(max_length=30, default='Pending Review')
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.username} - {self.title} ({self.record_type})"


# ==========================================
# V6.0 STUDENT HEALTH, SAFETY & SUPPORT SERVICES
# ==========================================
class EmergencyContact(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    service_name = models.CharField(max_length=150, help_text="Campus Medical Center, Security Desk, Anti-Ragging Helpline")
    phone = models.CharField(max_length=40)
    location = models.CharField(max_length=150, blank=True, default='')
    availability = models.CharField(max_length=80, default='24x7')

    def __str__(self):
        return f"{self.service_name}: {self.phone}"


class CounsellingAppointment(models.Model):
    class Status(models.TextChoices):
        REQUESTED = 'REQUESTED', 'Requested'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='counselling_appointments')
    counselor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_counselling')
    preferred_date = models.DateField()
    preferred_time = models.TimeField()
    support_topic = models.CharField(max_length=160, default='Academic & Wellness Counselling')
    is_accessibility_request = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    confidential_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class CampusIncidentReport(models.Model):
    class IncidentType(models.TextChoices):
        ANTI_RAGGING = 'ANTI_RAGGING', 'Anti-Ragging / Harassment Alert'
        SAFETY = 'SAFETY', 'Campus Safety / Security Incident'
        FIRST_AID = 'FIRST_AID', 'Medical / First-Aid Event'
        WELFARE = 'WELFARE', 'Student Welfare / Accessibility Concern'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Reported / Open'
        INVESTIGATING = 'INVESTIGATING', 'Under Authorized Review'
        RESOLVED = 'RESOLVED', 'Resolved'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    incident_code = models.CharField(max_length=40, unique=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reported_incidents')
    incident_type = models.CharField(max_length=25, choices=IncidentType.choices, default=IncidentType.SAFETY)
    location = models.CharField(max_length=150)
    description = models.TextField()
    is_confidential = models.BooleanField(default=True)
    assigned_officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_incidents')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    resolution_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


# ==========================================
# V6.0 SMART FACILITY / AUDITORIUM / SPORTS BOOKING
# ==========================================
class FacilityBooking(models.Model):
    class FacilityType(models.TextChoices):
        AUDITORIUM = 'AUDITORIUM', 'Main Auditorium'
        SMART_ROOM = 'SMART_ROOM', 'Smart Seminar / Conference Room'
        SPORTS_COMPLEX = 'SPORTS_COMPLEX', 'Sports Ground / Indoor Arena'
        LAB_HALL = 'LAB_HALL', 'Special Lab / Makerspace'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Confirmed & Booked'
        CANCELLED = 'CANCELLED', 'Cancelled'

    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    facility_type = models.CharField(max_length=25, choices=FacilityType.choices, default=FacilityType.SMART_ROOM)
    facility_name = models.CharField(max_length=150)
    booked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='facility_bookings')
    booking_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    purpose = models.CharField(max_length=220)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.APPROVED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['booking_date', 'start_time']


# ==========================================
# V6.0 DEVELOPER API KEYS & OUTGOING WEBHOOKS
# ==========================================
class PartnerAPIKey(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=150)
    key_prefix = models.CharField(max_length=20)
    key_hash = models.CharField(max_length=128, unique=True)
    scopes = models.CharField(max_length=255, default='read:courses,read:reports')
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    last_used_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.key_prefix}...)"


class WebhookEndpoint(models.Model):
    institute = models.ForeignKey('institutes.Institute', on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=150)
    target_url = models.URLField()
    subscribed_event = models.CharField(max_length=80, default='payment.captured')
    signing_secret_hash = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.subscribed_event})"


class WebhookDeliveryLog(models.Model):
    endpoint = models.ForeignKey(WebhookEndpoint, on_delete=models.CASCADE, related_name='deliveries')
    event_name = models.CharField(max_length=80)
    status_code = models.PositiveIntegerField(default=200)
    attempts = models.PositiveSmallIntegerField(default=1)
    success = models.BooleanField(default=True)
    response_summary = models.CharField(max_length=255, blank=True, default='Delivered')
    delivered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-delivered_at']
