from django.db import models
from django.conf import settings
from django.utils import timezone
from apps.institutes.models import Institute, Branch, Classroom, AcademicYear
from apps.courses.models import Course
from apps.batches.models import Batch

class AcademicCalendar(models.Model):
    name = models.CharField(max_length=200)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name='calendars')
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='calendars')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name='calendars')
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.academic_year.name})"


class CalendarEvent(models.Model):
    class EventType(models.TextChoices):
        LIVE_CLASS = 'LIVE_CLASS', 'Live Online Class'
        OFFLINE_CLASS = 'OFFLINE_CLASS', 'Offline Classroom Session'
        HYBRID_CLASS = 'HYBRID_CLASS', 'Hybrid Cohort Class'
        EXAMINATION = 'EXAMINATION', 'Examination / Quiz'
        ASSIGNMENT_DEADLINE = 'ASSIGNMENT_DEADLINE', 'Assignment / Homework Due'
        HOLIDAY = 'HOLIDAY', 'Public / Academic Holiday'
        INSTITUTE_EVENT = 'INSTITUTE_EVENT', 'Institute Event / Seminar'
        WORKSHOP = 'WORKSHOP', 'Workshop & Hackathon'
        FEE_DEADLINE = 'FEE_DEADLINE', 'Tuition Fee Deadline'
        MEETING = 'MEETING', 'Faculty / Parent Meeting'

    calendar = models.ForeignKey(AcademicCalendar, on_delete=models.SET_NULL, null=True, blank=True, related_name='events')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    event_type = models.CharField(max_length=30, choices=EventType.choices, default=EventType.LIVE_CLASS)
    color_code = models.CharField(max_length=20, default='#2563eb', help_text="HEX color code for calendar badge")
    
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    is_all_day = models.BooleanField(default=False)
    
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='calendar_events')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='calendar_events')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='created_events')
    
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name='calendar_participations')
    location = models.CharField(max_length=255, blank=True, null=True, help_text="Classroom or Online URL")
    meeting_link = models.URLField(blank=True, null=True)
    
    is_recurring = models.BooleanField(default=False)
    recurrence_rule = models.CharField(max_length=100, blank=True, null=True, help_text="e.g. DAILY, WEEKLY")
    is_approved = models.BooleanField(default=True)
    attachment = models.FileField(upload_to='calendar/attachments/', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_time']

    def __str__(self):
        return f"{self.title} ({self.get_event_type_display()}) on {self.start_time.strftime('%Y-%m-%d %H:%M')}"


class ClassSession(models.Model):
    class Mode(models.TextChoices):
        ONLINE = 'ONLINE', '100% Online'
        OFFLINE = 'OFFLINE', 'Offline Classroom'
        HYBRID = 'HYBRID', 'Hybrid'

    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        LIVE_NOW = 'LIVE_NOW', 'Live In-Progress'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        RESCHEDULED = 'RESCHEDULED', 'Rescheduled'

    title = models.CharField(max_length=255)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='scheduled_sessions')
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name='scheduled_sessions')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='conducted_sessions')
    substitute_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='substitute_sessions'
    )
    
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.ONLINE)
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name='class_sessions')
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True, related_name='class_sessions')
    
    session_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    duration_minutes = models.PositiveIntegerField(default=60)
    
    meeting_link = models.URLField(blank=True, null=True)
    room_name = models.CharField(max_length=100, blank=True, null=True)
    is_recorded = models.BooleanField(default=True)
    
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    topics_covered = models.TextField(blank=True, null=True, help_text="Topics logged by teacher upon completion")
    teacher_notes = models.TextField(blank=True, null=True)
    attached_material = models.FileField(upload_to='sessions/materials/', blank=True, null=True)
    cancelled_reason = models.TextField(blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['session_date', 'start_time']

    def __str__(self):
        return f"{self.title} - {self.course.title} ({self.session_date} {self.start_time.strftime('%H:%M')})"


class ClassReschedule(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Approved & Rescheduled'
        REJECTED = 'REJECTED', 'Rejected'

    class_session = models.ForeignKey(ClassSession, on_delete=models.CASCADE, related_name='reschedule_logs')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='requested_reschedules')
    
    old_date = models.DateField()
    new_date = models.DateField()
    old_start_time = models.TimeField()
    new_start_time = models.TimeField()
    old_end_time = models.TimeField(blank=True, null=True)
    new_end_time = models.TimeField(blank=True, null=True)
    
    old_classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    new_classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_reschedules'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Reschedule for {self.class_session.title}: {self.old_date} -> {self.new_date}"


class ScheduleConflict(models.Model):
    class ConflictType(models.TextChoices):
        TEACHER_OVERLAP = 'TEACHER_OVERLAP', 'Teacher Double Booking Overlap'
        CLASSROOM_DOUBLE_BOOKING = 'CLASSROOM_DOUBLE_BOOKING', 'Physical Classroom Double Booking'
        BATCH_OVERLAP = 'BATCH_OVERLAP', 'Student Batch Timetable Conflict'
        DUPLICATE_SESSION = 'DUPLICATE_SESSION', 'Identical Duplicate Session'

    conflict_type = models.CharField(max_length=35, choices=ConflictType.choices)
    description = models.TextField()
    session_a = models.ForeignKey(ClassSession, on_delete=models.CASCADE, related_name='conflicts_as_a')
    session_b = models.ForeignKey(ClassSession, on_delete=models.SET_NULL, null=True, blank=True, related_name='conflicts_as_b')
    
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True)
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True)
    
    is_resolved = models.BooleanField(default=False)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_conflicts'
    )
    resolution_notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_conflict_type_display()}] {self.description[:60]}"


class TeacherAvailability(models.Model):
    DAYS = [
        (0, 'Monday'), (1, 'Tuesday'), (2, 'Wednesday'),
        (3, 'Thursday'), (4, 'Friday'), (5, 'Saturday'), (6, 'Sunday')
    ]
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='availabilities')
    day_of_week = models.IntegerField(choices=DAYS)
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_available = models.BooleanField(default=True)

    class Meta:
        unique_together = ('teacher', 'day_of_week', 'start_time')

    def __str__(self):
        return f"{self.teacher.username} - {self.get_day_of_week_display()} ({self.start_time}-{self.end_time})"


class LeaveRequest(models.Model):
    class LeaveType(models.TextChoices):
        CASUAL = 'CASUAL', 'Casual Leave'
        MEDICAL = 'MEDICAL', 'Medical Leave'
        ACADEMIC = 'ACADEMIC', 'Academic / Research Duty'
        EMERGENCY = 'EMERGENCY', 'Family Emergency'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='leave_requests')
    leave_type = models.CharField(max_length=20, choices=LeaveType.choices, default=LeaveType.CASUAL)
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField()
    
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_leaves'
    )
    substitute_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='substitute_leave_coverages'
    )
    admin_remarks = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.get_leave_type_display()} ({self.start_date} to {self.end_date})"


class Task(models.Model):
    class Category(models.TextChoices):
        STUDENT_ASSIGNMENT = 'STUDENT_ASSIGNMENT', 'Student Academic Assignment'
        TEACHER_TASK = 'TEACHER_TASK', 'Teacher Faculty Task'
        ADMIN_TASK = 'ADMIN_TASK', 'Admin Operational Task'
        INSTITUTE_TASK = 'INSTITUTE_TASK', 'Institute Event Task'
        PERSONAL_STUDY = 'PERSONAL_STUDY', 'Personal Student Study Goal'
        PROJECT_SUBMISSION = 'PROJECT_SUBMISSION', 'Capstone / Lab Project'

    class Priority(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        URGENT = 'URGENT', 'Urgent'

    class Status(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Not Started'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
        COMPLETED = 'COMPLETED', 'Completed'
        OVERDUE = 'OVERDUE', 'Overdue'
        CANCELLED = 'CANCELLED', 'Cancelled'

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.STUDENT_ASSIGNMENT)
    priority = models.CharField(max_length=15, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assigned_tasks')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='created_tasks')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks')
    
    start_date = models.DateField(default=timezone.now)
    due_date = models.DateField()
    due_time = models.TimeField(blank=True, null=True)
    reminder_date = models.DateTimeField(blank=True, null=True)
    
    progress_percentage = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(blank=True, null=True)
    attachment = models.FileField(upload_to='tasks/attachments/', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['due_date', '-priority']

    def __str__(self):
        return f"{self.title} ({self.get_status_display()}) - Due: {self.due_date}"

    @property
    def is_past_due(self):
        if self.status in [self.Status.COMPLETED, self.Status.CANCELLED]:
            return False
        return self.due_date < timezone.now().date()

    def check_and_update_overdue(self):
        if self.is_past_due and self.status != self.Status.OVERDUE:
            self.status = self.Status.OVERDUE
            self.save(update_fields=['status'])
            return True
        return False


class TaskComment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comments')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} on Task {self.task.id}: {self.comment[:30]}"


class ReminderRule(models.Model):
    class EventType(models.TextChoices):
        CLASS_STARTING = 'CLASS_STARTING', 'Upcoming Class Starting Soon'
        CLASS_RESCHEDULED = 'CLASS_RESCHEDULED', 'Class Session Rescheduled'
        ASSIGNMENT_DEADLINE = 'ASSIGNMENT_DEADLINE', 'Assignment / Homework Due'
        EXAM_UPCOMING = 'EXAM_UPCOMING', 'Examination Scheduled Tomorrow'
        PAYMENT_DUE = 'PAYMENT_DUE', 'Fee Installment / Payment Deadline'
        SUBSCRIPTION_EXPIRY = 'SUBSCRIPTION_EXPIRY', 'Platform Subscription Expiring'
        LOW_ATTENDANCE = 'LOW_ATTENDANCE', 'Low Student Attendance Warning'
        TASK_OVERDUE = 'TASK_OVERDUE', 'Task Overdue Notice'

    class Interval(models.TextChoices):
        SEVEN_DAYS = '7_DAYS_BEFORE', '7 Days Before'
        THREE_DAYS = '3_DAYS_BEFORE', '3 Days Before'
        ONE_DAY = '1_DAY_BEFORE', '1 Day Before'
        ONE_HOUR = '1_HOUR_BEFORE', '1 Hour Before'
        FIFTEEN_MINS = '15_MINS_BEFORE', '15 Minutes Before'

    class Channel(models.TextChoices):
        IN_APP = 'IN_APP', 'In-App Notification'
        EMAIL = 'EMAIL', 'Email Message'
        SMS = 'SMS', 'SMS Alert'
        WHATSAPP = 'WHATSAPP', 'WhatsApp Message'

    event_type = models.CharField(max_length=30, choices=EventType.choices)
    interval = models.CharField(max_length=20, choices=Interval.choices, default=Interval.ONE_HOUR)
    channel = models.CharField(max_length=15, choices=Channel.choices, default=Channel.IN_APP)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('event_type', 'interval', 'channel')

    def __str__(self):
        return f"Rule: {self.get_event_type_display()} via {self.get_channel_display()} ({self.get_interval_display()})"


class NotificationDelivery(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='delivered_reminders')
    event_type = models.CharField(max_length=35)
    object_id = models.CharField(max_length=100)
    channel = models.CharField(max_length=20, default='IN_APP')
    interval = models.CharField(max_length=25, default='1_HOUR_BEFORE')
    sent_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='SENT')

    class Meta:
        unique_together = ('user', 'event_type', 'object_id', 'channel', 'interval')
        ordering = ['-sent_at']

    def __str__(self):
        return f"Delivered {self.event_type} to {self.user.username} via {self.channel}"


class ScheduledJobLog(models.Model):
    job_name = models.CharField(max_length=100)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(blank=True, null=True)
    items_processed = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, default='SUCCESS')
    message = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f"Job {self.job_name} ({self.status}) at {self.started_at}"


class ActivityLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='scheduling_activities')
    action = models.CharField(max_length=100)
    module = models.CharField(max_length=50, default='SCHEDULING')
    object_ref = models.CharField(max_length=150, blank=True, null=True)
    old_value = models.TextField(blank=True, null=True)
    new_value = models.TextField(blank=True, null=True)
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.user} - {self.action} on {self.object_ref} at {self.timestamp}"
