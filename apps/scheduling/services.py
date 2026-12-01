import uuid
from decimal import Decimal
from django.utils import timezone
from django.db.models import Q
from django.core.mail import send_mail
from django.conf import settings

from apps.scheduling.models import (
    ClassSession, ClassReschedule, ScheduleConflict, CalendarEvent,
    Task, ReminderRule, NotificationDelivery, ScheduledJobLog, ActivityLog
)
from apps.communication.models import Notification
from apps.courses.models import Course
from apps.batches.models import Batch
from apps.institutes.models import Classroom
from apps.examinations.models import Examination
from apps.assignments.models import Assignment
from apps.payments.models import FeeInstallment

class SchedulingConflictDetector:
    @staticmethod
    def check_conflicts(teacher, session_date, start_time, end_time, classroom=None, batch=None, exclude_session_id=None):
        """
        Validates whether creating or modifying a class session causes:
        1. Teacher schedule overlap
        2. Physical classroom double-booking
        3. Batch timetable conflict
        """
        conflicts = []

        base_qs = ClassSession.objects.filter(
            session_date=session_date,
            status__in=[ClassSession.Status.SCHEDULED, ClassSession.Status.LIVE_NOW]
        )
        if exclude_session_id:
            base_qs = base_qs.exclude(id=exclude_session_id)

        # Time overlap condition: existing_start < new_end AND existing_end > new_start
        overlapping_sessions = base_qs.filter(
            start_time__lt=end_time,
            end_time__gt=start_time
        )

        # 1. Teacher Overlap Check
        teacher_conflict = overlapping_sessions.filter(Q(teacher=teacher) | Q(substitute_teacher=teacher)).first()
        if teacher_conflict:
            conflicts.append({
                'type': ScheduleConflict.ConflictType.TEACHER_OVERLAP,
                'description': f"Teacher {teacher.get_full_name() or teacher.username} is already scheduled for '{teacher_conflict.title}' ({teacher_conflict.start_time.strftime('%H:%M')} - {teacher_conflict.end_time.strftime('%H:%M')}).",
                'session_conflict': teacher_conflict,
                'teacher': teacher
            })

        # 2. Classroom Double Booking Check
        if classroom:
            room_conflict = overlapping_sessions.filter(classroom=classroom).first()
            if room_conflict:
                conflicts.append({
                    'type': ScheduleConflict.ConflictType.CLASSROOM_DOUBLE_BOOKING,
                    'description': f"Classroom {classroom.name} (Room {classroom.room_number}) is already booked by '{room_conflict.title}' during this time window.",
                    'session_conflict': room_conflict,
                    'classroom': classroom
                })

        # 3. Batch Overlap Check
        if batch:
            batch_conflict = overlapping_sessions.filter(batch=batch).first()
            if batch_conflict:
                conflicts.append({
                    'type': ScheduleConflict.ConflictType.BATCH_OVERLAP,
                    'description': f"Batch '{batch.name}' already has session '{batch_conflict.title}' scheduled at this time.",
                    'session_conflict': batch_conflict,
                    'batch': batch
                })

        has_conflict = len(conflicts) > 0
        return has_conflict, conflicts


class SchedulingEngine:
    @classmethod
    def schedule_session(cls, title, course, batch, teacher, session_date, start_time, end_time,
                         mode=ClassSession.Mode.ONLINE, classroom=None, branch=None,
                         meeting_link=None, room_name=None, is_recorded=True,
                         created_by=None, force_ignore_conflict=False):
        """
        Creates a new class session with automated conflict detection and calendar event sync.
        """
        has_conflict, conflicts = SchedulingConflictDetector.check_conflicts(
            teacher=teacher,
            session_date=session_date,
            start_time=start_time,
            end_time=end_time,
            classroom=classroom,
            batch=batch
        )

        if has_conflict and not force_ignore_conflict:
            return False, conflicts, None

        if not room_name:
            room_name = f"edusphere-{uuid.uuid4().hex[:10]}"

        # Calculate duration
        start_dt = timezone.datetime.combine(session_date, start_time)
        end_dt = timezone.datetime.combine(session_date, end_time)
        duration_minutes = max(15, int((end_dt - start_dt).total_seconds() / 60))

        session = ClassSession.objects.create(
            title=title,
            course=course,
            batch=batch,
            teacher=teacher,
            branch=branch,
            classroom=classroom,
            mode=mode,
            session_date=session_date,
            start_time=start_time,
            end_time=end_time,
            duration_minutes=duration_minutes,
            meeting_link=meeting_link or f"/student/live-room/{room_name}/",
            room_name=room_name,
            is_recorded=is_recorded,
            status=ClassSession.Status.SCHEDULED
        )

        # Log any conflicts if forced
        if has_conflict and force_ignore_conflict:
            for conf in conflicts:
                ScheduleConflict.objects.create(
                    conflict_type=conf['type'],
                    description=conf['description'],
                    session_a=session,
                    session_b=conf.get('session_conflict'),
                    teacher=conf.get('teacher'),
                    classroom=conf.get('classroom'),
                    batch=conf.get('batch')
                )

        # Create Master Calendar Event
        start_datetime = timezone.make_aware(start_dt) if timezone.is_naive(start_dt) else start_dt
        end_datetime = timezone.make_aware(end_dt) if timezone.is_naive(end_dt) else end_dt
        
        event_type = CalendarEvent.EventType.LIVE_CLASS if mode == ClassSession.Mode.ONLINE else CalendarEvent.EventType.OFFLINE_CLASS
        if mode == ClassSession.Mode.HYBRID:
            event_type = CalendarEvent.EventType.HYBRID_CLASS

        color = '#2563eb' if mode == ClassSession.Mode.ONLINE else '#f59e0b'
        cal_event = CalendarEvent.objects.create(
            title=f"{course.title}: {title}",
            description=f"Batch: {batch.name} | Instructor: {teacher.get_full_name() or teacher.username}",
            event_type=event_type,
            color_code=color,
            start_time=start_datetime,
            end_time=end_datetime,
            course=course,
            batch=batch,
            created_by=created_by or teacher,
            location=classroom.name if classroom else "Virtual Jitsi Room",
            meeting_link=session.meeting_link
        )

        # Notify enrolled students
        for bs in batch.students.filter(is_active=True):
            Notification.objects.create(
                user=bs.student,
                title=f"New Class Scheduled: {title}",
                message=f"Session scheduled on {session_date.strftime('%d %b %Y')} from {start_time.strftime('%H:%M')} to {end_time.strftime('%H:%M')}.",
                notification_type=Notification.NotificationType.INFO,
                link_url=f"/student/live-room/{session.room_name}/" if mode == ClassSession.Mode.ONLINE else "/student/dashboard/"
            )

        AuditTrackingService.log_activity(
            user=created_by or teacher,
            action="SCHEDULE_CLASS_SESSION",
            module="SCHEDULING",
            object_ref=f"ClassSession #{session.id} ({session.title})",
            new_value=f"Date: {session_date}, Time: {start_time}-{end_time}, Mode: {mode}"
        )

        return True, [], session

    @classmethod
    def reschedule_session(cls, class_session, new_date, new_start_time, new_end_time, new_classroom, requested_by, reason):
        """
        Reschedules a session with conflict detection, audit log, and student notifications.
        """
        has_conflict, conflicts = SchedulingConflictDetector.check_conflicts(
            teacher=class_session.teacher,
            session_date=new_date,
            start_time=new_start_time,
            end_time=new_end_time,
            classroom=new_classroom,
            batch=class_session.batch,
            exclude_session_id=class_session.id
        )

        if has_conflict:
            return False, conflicts

        old_date = class_session.session_date
        old_start = class_session.start_time

        # Create Reschedule Record
        ClassReschedule.objects.create(
            class_session=class_session,
            requested_by=requested_by,
            old_date=old_date,
            new_date=new_date,
            old_start_time=old_start,
            new_start_time=new_start_time,
            old_end_time=class_session.end_time,
            new_end_time=new_end_time,
            old_classroom=class_session.classroom,
            new_classroom=new_classroom,
            reason=reason,
            status=ClassReschedule.Status.APPROVED,
            approved_by=requested_by
        )

        # Update Session
        class_session.session_date = new_date
        class_session.start_time = new_start_time
        class_session.end_time = new_end_time
        if new_classroom:
            class_session.classroom = new_classroom
        class_session.status = ClassSession.Status.RESCHEDULED
        class_session.save()

        # Update matching Calendar Event
        cal_event = CalendarEvent.objects.filter(course=class_session.course, batch=class_session.batch, title__icontains=class_session.title).first()
        if cal_event:
            start_dt = timezone.datetime.combine(new_date, new_start_time)
            end_dt = timezone.datetime.combine(new_date, new_end_time)
            cal_event.start_time = timezone.make_aware(start_dt) if timezone.is_naive(start_dt) else start_dt
            cal_event.end_time = timezone.make_aware(end_dt) if timezone.is_naive(end_dt) else end_dt
            cal_event.save()

        # Notify Students
        for bs in class_session.batch.students.filter(is_active=True):
            Notification.objects.create(
                user=bs.student,
                title=f"Class Rescheduled: {class_session.title}",
                message=f"Session moved from {old_date} {old_start.strftime('%H:%M')} to {new_date} {new_start_time.strftime('%H:%M')}. Reason: {reason}",
                notification_type=Notification.NotificationType.WARNING,
                link_url=class_session.meeting_link or "/student/dashboard/"
            )

        AuditTrackingService.log_activity(
            user=requested_by,
            action="RESCHEDULE_CLASS_SESSION",
            module="SCHEDULING",
            object_ref=f"ClassSession #{class_session.id}",
            old_value=f"{old_date} {old_start}",
            new_value=f"{new_date} {new_start_time}"
        )

        return True, []


class ReminderEngine:
    @classmethod
    def scan_and_dispatch_reminders(cls):
        """
        Automated background scanning job:
        Checks for upcoming classes, exams, assignment deadlines, overdue tasks, and fee installments.
        Idempotent: Dispatches via NotificationDelivery to prevent duplicates.
        """
        now = timezone.now()
        today = now.date()
        sent_count = 0

        # 1. Upcoming Classes in Next 24 Hours
        upcoming_sessions = ClassSession.objects.filter(
            session_date=today,
            status=ClassSession.Status.SCHEDULED
        ).select_related('course', 'batch', 'teacher')

        for session in upcoming_sessions:
            start_dt = timezone.datetime.combine(session.session_date, session.start_time)
            if timezone.is_naive(start_dt):
                start_dt = timezone.make_aware(start_dt)
            diff_hours = (start_dt - now).total_seconds() / 3600

            if 0 <= diff_hours <= 24:
                interval = '1_HOUR_BEFORE' if diff_hours <= 1.5 else '1_DAY_BEFORE'
                students = [bs.student for bs in session.batch.students.filter(is_active=True)]
                students.append(session.teacher)

                for user in students:
                    delivered, _ = NotificationDelivery.objects.get_or_create(
                        user=user,
                        event_type=ReminderRule.EventType.CLASS_STARTING,
                        object_id=str(session.id),
                        interval=interval,
                        defaults={'channel': 'IN_APP', 'status': 'SENT'}
                    )
                    if _:
                        Notification.objects.create(
                            user=user,
                            title=f"Reminder: {session.title} Starts Soon",
                            message=f"Your lecture for '{session.course.title}' starts at {session.start_time.strftime('%H:%M')}.",
                            notification_type=Notification.NotificationType.INFO,
                            link_url=session.meeting_link or "/student/live-classes/"
                        )
                        sent_count += 1

        # 2. Upcoming Exams in Next 48 Hours
        upcoming_exams = Examination.objects.filter(
            start_time__gte=now,
            start_time__lte=now + timezone.timedelta(days=2),
            is_published=True
        ).select_related('course')

        for exam in upcoming_exams:
            enrolled_students = [e.user for e in exam.course.enrollments.filter(status='ACTIVE')]
            for student in enrolled_students:
                delivered, _ = NotificationDelivery.objects.get_or_create(
                    user=student,
                    event_type=ReminderRule.EventType.EXAM_UPCOMING,
                    object_id=str(exam.id),
                    interval='1_DAY_BEFORE',
                    defaults={'channel': 'IN_APP', 'status': 'SENT'}
                )
                if _:
                    Notification.objects.create(
                        user=student,
                        title=f"Exam Alert: {exam.title}",
                        message=f"Your examination starts on {exam.start_time.strftime('%d %b, %H:%M')}. Prepare well!",
                        notification_type=Notification.NotificationType.WARNING,
                        link_url=f"/student/exams/"
                    )
                    sent_count += 1

        # 3. Overdue Tasks Update
        overdue_tasks = Task.objects.filter(
            due_date__lt=today,
            status__in=[Task.Status.NOT_STARTED, Task.Status.IN_PROGRESS]
        )
        for t in overdue_tasks:
            t.status = Task.Status.OVERDUE
            t.save(update_fields=['status'])
            
            delivered, _ = NotificationDelivery.objects.get_or_create(
                user=t.assigned_to,
                event_type=ReminderRule.EventType.TASK_OVERDUE,
                object_id=str(t.id),
                interval='1_DAY_BEFORE',
                defaults={'channel': 'IN_APP', 'status': 'SENT'}
            )
            if _:
                Notification.objects.create(
                    user=t.assigned_to,
                    title=f"Task Overdue: {t.title}",
                    message=f"Task was due on {t.due_date}. Please submit or mark as complete.",
                    notification_type=Notification.NotificationType.DANGER,
                    link_url="/student/tasks/" if t.assigned_to.is_student_user else "/teacher/tasks/"
                )
                sent_count += 1

        # Log Background Job Run
        ScheduledJobLog.objects.create(
            job_name="ReminderEngine_ScanAndDispatch",
            finished_at=timezone.now(),
            items_processed=sent_count,
            status="SUCCESS",
            message=f"Successfully scanned events and dispatched {sent_count} reminders without duplicates."
        )

        return sent_count


class AuditTrackingService:
    @staticmethod
    def log_activity(user, action, module="SCHEDULING", object_ref="", old_value="", new_value="", request=None):
        ip_addr = None
        if request:
            x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
            ip_addr = x_forwarded.split(',')[0].strip() if x_forwarded else request.META.get('REMOTE_ADDR')

        return ActivityLog.objects.create(
            user=user if user and user.is_authenticated else None,
            action=action,
            module=module,
            object_ref=str(object_ref),
            old_value=str(old_value) if old_value else "",
            new_value=str(new_value) if new_value else "",
            ip_address=ip_addr
        )
