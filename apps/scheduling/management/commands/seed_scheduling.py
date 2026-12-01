from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.accounts.models import User
from apps.courses.models import Course
from apps.batches.models import Batch
from apps.institutes.models import Classroom, Branch, AcademicYear, Institute
from apps.scheduling.models import (
    AcademicCalendar, CalendarEvent, ClassSession, ClassReschedule,
    ScheduleConflict, Task, LeaveRequest, ReminderRule
)
from apps.scheduling.services import SchedulingEngine, ReminderEngine

class Command(BaseCommand):
    help = "Seeds comprehensive demonstration data for the Tracking & Scheduling module"

    def handle(self, *args, **options):
        self.stdout.write("Seeding Smart Tracking & Scheduling Data...")

        teacher = User.objects.filter(role=User.Roles.TEACHER).first()
        student = User.objects.filter(role=User.Roles.STUDENT).first()
        admin_user = User.objects.filter(role=User.Roles.SUPER_ADMIN).first()

        course = Course.objects.first()
        batch = Batch.objects.first()
        classroom = Classroom.objects.first()
        branch = Branch.objects.first()
        acad_year = AcademicYear.objects.first()
        inst = Institute.objects.first()

        today = timezone.now().date()
        now = timezone.now()

        # 1. Academic Calendar
        calendar, _ = AcademicCalendar.objects.get_or_create(
            name="2026 Master Institutional Academic Calendar",
            academic_year=acad_year,
            institute=inst,
            branch=branch,
            defaults={'is_published': True}
        )

        # 2. Calendar Events
        CalendarEvent.objects.get_or_create(
            title="National Science & Innovation Day",
            event_type=CalendarEvent.EventType.HOLIDAY,
            color_code="#10b981",
            start_time=now + timezone.timedelta(days=5),
            end_time=now + timezone.timedelta(days=5, hours=8),
            defaults={'is_all_day': True, 'created_by': admin_user, 'description': "Campus-wide holiday"}
        )

        CalendarEvent.objects.get_or_create(
            title="Mid-Term Examination: Python & Full-Stack",
            event_type=CalendarEvent.EventType.EXAMINATION,
            color_code="#ef4444",
            start_time=now + timezone.timedelta(days=3, hours=2),
            end_time=now + timezone.timedelta(days=3, hours=5),
            defaults={'course': course, 'batch': batch, 'created_by': teacher, 'description': "Computer-based testing"}
        )

        CalendarEvent.objects.get_or_create(
            title="Tuition Fee Installment 2 Deadline",
            event_type=CalendarEvent.EventType.FEE_DEADLINE,
            color_code="#f43f5e",
            start_time=now + timezone.timedelta(days=10),
            end_time=now + timezone.timedelta(days=10, hours=2),
            defaults={'created_by': admin_user, 'description': "Second installment payment due"}
        )

        # 3. Class Sessions (Today, Upcoming, and Completed)
        # Today's Morning Lecture
        session_today, _ = ClassSession.objects.get_or_create(
            title="High-Concurrency Database Architectures & Optimization",
            session_date=today,
            start_time=timezone.datetime.strptime("10:00", "%H:%M").time(),
            end_time=timezone.datetime.strptime("11:30", "%H:%M").time(),
            defaults={
                'course': course,
                'batch': batch,
                'teacher': teacher,
                'mode': ClassSession.Mode.ONLINE,
                'duration_minutes': 90,
                'meeting_link': "/student/live-room/edusphere-concurrency-room/",
                'room_name': "edusphere-concurrency-room",
                'status': ClassSession.Status.SCHEDULED
            }
        )

        # Completed Lecture with Topics Covered
        session_done, _ = ClassSession.objects.get_or_create(
            title="REST API Security & JWT Authentication Masterclass",
            session_date=today - timezone.timedelta(days=2),
            start_time=timezone.datetime.strptime("14:00", "%H:%M").time(),
            end_time=timezone.datetime.strptime("15:30", "%H:%M").time(),
            defaults={
                'course': course,
                'batch': batch,
                'teacher': teacher,
                'mode': ClassSession.Mode.HYBRID,
                'duration_minutes': 90,
                'classroom': classroom,
                'status': ClassSession.Status.COMPLETED,
                'topics_covered': "Configured JWT refresh tokens, rate limiting headers, and secure HTTP-only cookies.",
                'teacher_notes': "Assigned practical homework exercise 3.2 to batch."
            }
        )

        # Rescheduled Lecture
        session_resched, _ = ClassSession.objects.get_or_create(
            title="Offline Physical Lab: AWS Cloud Infrastructure",
            session_date=today + timezone.timedelta(days=2),
            start_time=timezone.datetime.strptime("11:00", "%H:%M").time(),
            end_time=timezone.datetime.strptime("12:30", "%H:%M").time(),
            defaults={
                'course': course,
                'batch': batch,
                'teacher': teacher,
                'mode': ClassSession.Mode.OFFLINE,
                'classroom': classroom,
                'duration_minutes': 90,
                'status': ClassSession.Status.RESCHEDULED
            }
        )
        ClassReschedule.objects.get_or_create(
            class_session=session_resched,
            defaults={
                'requested_by': teacher,
                'old_date': today,
                'new_date': today + timezone.timedelta(days=2),
                'old_start_time': timezone.datetime.strptime("11:00", "%H:%M").time(),
                'new_start_time': timezone.datetime.strptime("11:00", "%H:%M").time(),
                'reason': "Lab hardware server upgrade in Progress",
                'status': ClassReschedule.Status.APPROVED,
                'approved_by': admin_user
            }
        )

        # 4. Conflict Demonstration Record
        conflict_session, _ = ClassSession.objects.get_or_create(
            title="Overlapping Elective Seminar",
            session_date=today,
            start_time=timezone.datetime.strptime("10:30", "%H:%M").time(),
            end_time=timezone.datetime.strptime("11:45", "%H:%M").time(),
            defaults={
                'course': course,
                'batch': batch,
                'teacher': teacher,
                'mode': ClassSession.Mode.ONLINE,
                'duration_minutes': 75,
                'status': ClassSession.Status.SCHEDULED
            }
        )
        ScheduleConflict.objects.get_or_create(
            conflict_type=ScheduleConflict.ConflictType.TEACHER_OVERLAP,
            session_a=conflict_session,
            session_b=session_today,
            defaults={
                'teacher': teacher,
                'description': f"Teacher overlap: Dr. Rajesh Sharma is double-booked between 10:30 and 11:30.",
                'is_resolved': False
            }
        )

        # 5. Tasks across categories
        Task.objects.get_or_create(
            title="Grade Midterm Project Submissions for Batch 1",
            category=Task.Category.TEACHER_TASK,
            priority=Task.Priority.HIGH,
            due_date=today + timezone.timedelta(days=3),
            assigned_to=teacher,
            created_by=admin_user,
            defaults={'status': Task.Status.IN_PROGRESS, 'progress_percentage': 40}
        )

        Task.objects.get_or_create(
            title="Complete Practical Homework: Razorpay Payment Verification",
            category=Task.Category.STUDENT_ASSIGNMENT,
            priority=Task.Priority.URGENT,
            due_date=today + timezone.timedelta(days=4),
            assigned_to=student,
            created_by=teacher,
            defaults={'status': Task.Status.IN_PROGRESS, 'progress_percentage': 60}
        )

        Task.objects.get_or_create(
            title="Review Chapter 4 Django Models Documentation & Cheat Sheet",
            category=Task.Category.PERSONAL_STUDY,
            priority=Task.Priority.MEDIUM,
            due_date=today + timezone.timedelta(days=2),
            assigned_to=student,
            created_by=student,
            defaults={'status': Task.Status.NOT_STARTED}
        )

        Task.objects.get_or_create(
            title="Submit Q1 Branch Classroom Utilization Report",
            category=Task.Category.ADMIN_TASK,
            priority=Task.Priority.HIGH,
            due_date=today - timezone.timedelta(days=1),
            assigned_to=admin_user,
            created_by=admin_user,
            defaults={'status': Task.Status.OVERDUE, 'progress_percentage': 20}
        )

        # 6. Faculty Leave Request
        LeaveRequest.objects.get_or_create(
            user=teacher,
            start_date=today + timezone.timedelta(days=14),
            end_date=today + timezone.timedelta(days=16),
            defaults={
                'leave_type': LeaveRequest.LeaveType.ACADEMIC,
                'reason': "Attending International Conference on Scalable Systems in Bengaluru.",
                'status': LeaveRequest.Status.APPROVED,
                'reviewed_by': admin_user
            }
        )

        # 7. Reminder Rules
        ReminderRule.objects.get_or_create(
            event_type=ReminderRule.EventType.CLASS_STARTING,
            interval=ReminderRule.Interval.ONE_HOUR,
            channel=ReminderRule.Channel.IN_APP
        )
        ReminderRule.objects.get_or_create(
            event_type=ReminderRule.EventType.EXAM_UPCOMING,
            interval=ReminderRule.Interval.ONE_DAY,
            channel=ReminderRule.Channel.IN_APP
        )
        ReminderRule.objects.get_or_create(
            event_type=ReminderRule.EventType.TASK_OVERDUE,
            interval=ReminderRule.Interval.ONE_DAY,
            channel=ReminderRule.Channel.IN_APP
        )

        self.stdout.write(self.style.SUCCESS("Smart Tracking & Scheduling demonstration data seeded successfully!"))
