import os
from decimal import Decimal
from django.test import TestCase, Client
from django.utils import timezone
from datetime import timedelta

from apps.accounts.models import User, StudentProfile
from apps.institutes.models import Institute
from apps.courses.models import Course, CourseCategory
from apps.enrollments.models import Enrollment
from apps.admissions.models import Inquiry
from apps.transport.models import Driver, Vehicle, TransportRoute, TransportStop, StudentTransportAllocation
from apps.hostel.models import HostelBuilding, HostelRoom, HostelAllocation
from apps.alumni.models import AlumniProfile, AlumniReferral
from apps.events.models import CampusEvent, EventRegistration
from apps.inventory.models import AssetCategory, CampusAsset
from apps.examinations.models import Examination, ExamHall, ExamAdmitCard
from apps.library.models import Book, BookOrder
from apps.payments.models import PaymentOrder
from apps.payments.services import RazorpayService


class ERPWorkflowsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.inst = Institute.objects.create(name="ERP Campus", code="ERP1", slug="erp1", email="e@erp.in", phone="999", address="Pune")
        self.admin = User.objects.create_superuser(username="erp_admin", email="a@erp.in", password="pw", role=User.Roles.SUPER_ADMIN, institute=self.inst)
        self.teacher = User.objects.create_user(username="erp_teach", email="t@erp.in", password="pw", role=User.Roles.TEACHER, institute=self.inst)
        self.student = User.objects.create_user(username="erp_stud", email="s@erp.in", password="pw", role=User.Roles.STUDENT, institute=self.inst)
        StudentProfile.objects.create(user=self.student, roll_number="ERP-101")
        self.cat = CourseCategory.objects.create(name="Engineering", slug="eng")
        self.course = Course.objects.create(title="ERP Systems Architecture", slug="erp-arch", category=self.cat, instructor=self.teacher, institute=self.inst, short_description="ERP", description="Full ERP", price=Decimal('1200.00'))

    def test_workflow_a_admission_crm_to_enrollment(self):
        self.client.force_login(self.admin)
        inq = Inquiry.objects.create(
            institute=self.inst, full_name="Riya Kulkarni", email="riya@example.com",
            phone="9876543210", interested_course=self.course
        )
        res = self.client.post('/admissions/crm/', {'action': 'convert_to_enrollment', 'inquiry_id': inq.id})
        self.assertEqual(res.status_code, 302)
        inq.refresh_from_db()
        self.assertEqual(inq.stage, Inquiry.PipelineStage.ENROLLED)
        self.assertTrue(Enrollment.objects.filter(user__email="riya@example.com", course=self.course).exists())

    def test_workflow_f_book_cart_and_razorpay_stock_fulfillment(self):
        book = Book.objects.create(title="Django Enterprise Patterns", slug="django-ent-pat", author="A. Developer", price=Decimal('499.00'), stock_quantity=5, description="Guide")
        self.client.force_login(self.student)
        self.client.post('/library/cart/', {'action': 'add', 'book_id': book.id})
        res = self.client.post('/library/cart/', {'action': 'checkout', 'address': 'Pune', 'city': 'Pune', 'phone': '9999999999'})
        self.assertEqual(res.status_code, 200)
        bo = BookOrder.objects.get(user=self.student)
        po = PaymentOrder.objects.get(book_order=bo)
        ok, _ = RazorpayService.verify_payment(po, "pay_bk_123", "test_signature_valid")
        self.assertTrue(ok)
        bo.refresh_from_db()
        book.refresh_from_db()
        self.assertEqual(bo.payment_status, BookOrder.PaymentStatus.PAID)
        self.assertEqual(book.stock_quantity, 4)

    def test_workflow_g_transport_and_hostel_capacity_allocation(self):
        today = timezone.now().date()
        drv = Driver.objects.create(institute=self.inst, full_name="Driver 1", phone="111", license_number="LIC-1", license_expiry=today + timedelta(days=100), tracking_consent_signed=True)
        veh = Vehicle.objects.create(institute=self.inst, registration_number="MH12-01", capacity=1, driver=drv, insurance_expiry=today + timedelta(days=100))
        rt = TransportRoute.objects.create(institute=self.inst, name="Route 1", code="R1", vehicle=veh)
        TransportStop.objects.create(route=rt, stop_name="Stop A", sequence_order=1, pickup_time="08:00", drop_time="17:00")

        self.client.force_login(self.admin)
        self.client.post('/transport/', {'action': 'allocate_student', 'student_id': self.student.id, 'route_id': rt.id, 'consent': 'on'})
        self.assertTrue(StudentTransportAllocation.objects.filter(student=self.student, route=rt, guardian_tracking_consent=True).exists())

        hb = HostelBuilding.objects.create(institute=self.inst, name="Hostel A")
        rm = HostelRoom.objects.create(building=hb, room_number="101", bed_capacity=2)
        self.client.post('/hostel/', {'action': 'allocate_bed', 'student_id': self.student.id, 'room_id': rm.id, 'bed_label': 'B1'})
        self.assertEqual(rm.available_beds, 1)

    def test_alumni_events_inventory_exam_erp_and_global_search(self):
        self.client.force_login(self.student)
        # Alumni & Events
        self.client.post('/alumni/', {'action': 'register_alumni', 'graduation_year': 2025, 'program': 'CS', 'company': 'TechCorp', 'job_title': 'SWE', 'mentorship': 'on'})
        self.assertTrue(AlumniProfile.objects.filter(user=self.student).exists())

        ev = CampusEvent.objects.create(institute=self.inst, title="AI Workshop 2027", speaker_name="Dr. X", description="AI", start_datetime=timezone.now(), end_datetime=timezone.now() + timedelta(hours=2), venue_or_link="Hall 1")
        self.client.post('/events/', {'action': 'register_event', 'event_id': ev.id})
        self.assertTrue(EventRegistration.objects.filter(event=ev, user=self.student).exists())

        # Exam Admit Card
        ExamHall.objects.create(name="Hall A", capacity=50)
        ex = Examination.objects.create(title="Midterm ERP", course=self.course, start_time=timezone.now(), end_time=timezone.now() + timedelta(hours=1))
        self.client.post('/exam-erp/', {'action': 'issue_admit_card', 'exam_id': ex.id})
        self.assertTrue(ExamAdmitCard.objects.filter(examination=ex, student=self.student).exists())

        # Inventory & Global Search
        self.client.force_login(self.admin)
        self.client.post('/inventory/', {'action': 'add_asset', 'name': 'Smart Projector', 'quantity': 2, 'cost': '25000'})
        self.assertTrue(CampusAsset.objects.filter(name='Smart Projector').exists())

        res_search = self.client.get('/search/?q=ERP')
        self.assertEqual(res_search.status_code, 200)
        self.assertContains(res_search, "ERP Systems Architecture")
