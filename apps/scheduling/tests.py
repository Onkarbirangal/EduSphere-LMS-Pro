from django.test import TestCase, Client
from django.utils import timezone
from datetime import timedelta, date, time
from apps.accounts.models import User
from apps.institutes.models import Institute, Branch, Classroom, AcademicYear
from apps.courses.models import Course
from apps.batches.models import Batch
from apps.scheduling.models import (
    AcademicCalendar, CalendarEvent, ClassSession, Task, ScheduleConflict
)
from apps.scheduling.services import SchedulingConflictDetector, SchedulingEngine, ReminderEngine

class SchedulingModuleTests(TestCase):
    def setUp(self):
        self.institute = Institute.objects.create(name="Apex Institute", code="APEX")
        self.branch = Branch.objects.create(institute=self.institute, name="Main Campus", code="MC")
        self.room1 = Classroom.objects.create(branch=self.branch, room_number="101", capacity=40)
        self.room2 = Classroom.objects.create(branch=self.branch, room_number="102", capacity=30)
        self.ay = AcademicYear.objects.create(
            name="2026-2027",
            start_date=date.today(), end_date=date.today() + timedelta(days=365),
            is_current=True
        )
        
        self.admin = User.objects.create_superuser(
            username="admin_test", email="admin@test.com", password="password123",
            role=User.Roles.SUPER_ADMIN
        )
        self.teacher1 = User.objects.create_user(
            username="teacher_test1", email="teacher1@test.com", password="password123",
            role=User.Roles.TEACHER
        )
        self.teacher2 = User.objects.create_user(
            username="teacher_test2", email="teacher2@test.com", password="password123",
            role=User.Roles.TEACHER
        )
        self.student = User.objects.create_user(
            username="student_test", email="student@test.com", password="password123",
            role=User.Roles.STUDENT
        )

        self.course = Course.objects.create(
            institute=self.institute, title="Python Masters", slug="python-masters",
            instructor=self.teacher1, delivery_mode="HYBRID"
        )
        self.batch1 = Batch.objects.create(
            course=self.course, name="Batch A", code="BA-1",
            start_date=date.today(), end_date=date.today() + timedelta(days=60)
        )
        self.batch2 = Batch.objects.create(
            course=self.course, name="Batch B", code="BB-1",
            start_date=date.today(), end_date=date.today() + timedelta(days=60)
        )

        self.calendar = AcademicCalendar.objects.create(
            institute=self.institute, name="Main Calendar 2026",
            academic_year=self.ay
        )

        self.client = Client()

    def test_conflict_detection_teacher_overlap(self):
        """Verify conflict engine flags overlapping sessions for the same teacher."""
        today = date.today()
        # Session 1: 10:00 to 11:30
        ClassSession.objects.create(
            course=self.course,
            batch=self.batch1,
            teacher=self.teacher1,
            title="Lecture 1",
            session_date=today,
            start_time=time(10, 0),
            end_time=time(11, 30),
            classroom=self.room1,
            status=ClassSession.Status.SCHEDULED
        )

        # Session 2 overlap attempt: 11:00 to 12:00 for teacher1 (overlap 11:00-11:30)
        has_conflict, conflicts = SchedulingConflictDetector.check_conflicts(
            teacher=self.teacher1,
            session_date=today,
            start_time=time(11, 0),
            end_time=time(12, 0)
        )
        self.assertTrue(has_conflict)
        self.assertTrue(len(conflicts) > 0)
        self.assertEqual(conflicts[0]['type'], ScheduleConflict.ConflictType.TEACHER_OVERLAP)

    def test_conflict_detection_classroom_double_booking(self):
        """Verify conflict engine catches classroom collision with different teacher."""
        today = date.today()
        ClassSession.objects.create(
            course=self.course,
            batch=self.batch1,
            teacher=self.teacher1,
            title="Lecture 1",
            session_date=today,
            start_time=time(14, 0),
            end_time=time(15, 30),
            classroom=self.room1,
            status=ClassSession.Status.SCHEDULED
        )

        # Teacher 2 tries to book room 1 at 15:00
        has_conflict, conflicts = SchedulingConflictDetector.check_conflicts(
            teacher=self.teacher2,
            session_date=today,
            start_time=time(15, 0),
            end_time=time(16, 0),
            classroom=self.room1
        )
        self.assertTrue(has_conflict)
        self.assertTrue(len(conflicts) > 0)
        self.assertEqual(conflicts[0]['type'], ScheduleConflict.ConflictType.CLASSROOM_DOUBLE_BOOKING)

    def test_scheduling_engine_auto_creates_conflicts(self):
        """Verify SchedulingEngine logs ScheduleConflict records when forced with conflicts."""
        today = date.today()
        s1 = ClassSession.objects.create(
            course=self.course,
            batch=self.batch1,
            teacher=self.teacher1,
            title="Session 1",
            session_date=today,
            start_time=time(9, 0),
            end_time=time(10, 0),
            status=ClassSession.Status.SCHEDULED
        )
        
        success, conflicts, session = SchedulingEngine.schedule_session(
            title="Conflicting Session",
            course=self.course,
            batch=self.batch1,
            teacher=self.teacher1,
            session_date=today,
            start_time=time(9, 30),
            end_time=time(10, 30),
            created_by=self.admin,
            force_ignore_conflict=True
        )
        self.assertTrue(success)
        self.assertIsNotNone(session)
        self.assertTrue(ScheduleConflict.objects.filter(session_a=session).exists() or len(conflicts) > 0)

    def test_calendar_events_json_feed(self):
        """Test calendar events JSON feed for FullCalendar."""
        self.client.force_login(self.admin)
        CalendarEvent.objects.create(
            calendar=self.calendar,
            title="Mid-term Exam",
            event_type=CalendarEvent.EventType.EXAMINATION,
            start_time=timezone.now(),
            end_time=timezone.now() + timedelta(hours=3),
            created_by=self.admin,
            is_approved=True
        )
        response = self.client.get('/api/calendar/events/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsInstance(data, list)
        self.assertTrue(any("Mid-term Exam" in ev['title'] for ev in data))

    def test_task_management_toggle(self):
        """Test task creation and status update."""
        self.client.force_login(self.teacher1)
        task = Task.objects.create(
            title="Prepare test questions",
            assigned_to=self.teacher1,
            created_by=self.admin,
            due_date=date.today() + timedelta(days=2),
            status=Task.Status.NOT_STARTED
        )
        response = self.client.post('/tasks/', {
            'action': 'update_status',
            'task_id': task.id,
            'status': Task.Status.COMPLETED,
            'progress_percentage': '100'
        })
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)

    def test_advanced_reports_exports(self):
        """Test Excel and PDF schedule reporting exports."""
        self.client.force_login(self.admin)
        
        # Test Excel export
        res_excel = self.client.get('/admin-portal/reports/export/excel/')
        self.assertEqual(res_excel.status_code, 200)
        self.assertEqual(
            res_excel['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

        # Test PDF export
        res_pdf = self.client.get('/admin-portal/reports/export/pdf/')
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
