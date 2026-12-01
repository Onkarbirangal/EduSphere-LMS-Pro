import json
from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User, ParentStudentRelationship, StudentProfile
from apps.institutes.models import Institute, TenantConfiguration
from apps.payments.models import Vendor, Expense
from apps.courses.models import Course, CourseCategory, CourseSection, Lesson
from apps.enrollments.models import Enrollment
from apps.campus_ops.models import (
    StudentDocument, DigitalIDCard, PTMAvailability, ParentTeacherMeeting,
    AcademicPromotionRecord, ScholarshipScheme, ScholarshipApplication,
    Laboratory, LabEquipment, LabSchedule, GrievanceTicket,
    PurchaseRequest, PurchaseOrder, VendorPayment, OfflineSyncNote
)


class CampusOpsAndResponsiveUpgradeTests(TestCase):
    def setUp(self):
        self.inst = Institute.objects.create(
            name='EduSphere Test Institute',
            code='ETI01',
            slug='edusphere-test-inst',
            email='info@eti.edu',
            phone='9999999999',
            address='Pune, MH'
        )
        TenantConfiguration.objects.create(institute=self.inst)

        self.admin = User.objects.create_user(username='c_admin', password='Password123!', role=User.Roles.INSTITUTE_ADMIN, institute=self.inst)
        self.teacher = User.objects.create_user(username='c_teacher', password='Password123!', role=User.Roles.TEACHER, institute=self.inst)
        self.student = User.objects.create_user(username='c_student', password='Password123!', role=User.Roles.STUDENT, institute=self.inst)
        self.other_student = User.objects.create_user(username='c_student2', password='Password123!', role=User.Roles.STUDENT, institute=self.inst)
        self.parent = User.objects.create_user(username='c_parent', password='Password123!', role=User.Roles.PARENT, institute=self.inst)
        self.librarian = User.objects.create_user(username='c_lib', password='Password123!', role=User.Roles.LIBRARIAN, institute=self.inst)

        StudentProfile.objects.create(user=self.student, roll_number='ROLL-101')
        ParentStudentRelationship.objects.create(parent=self.parent, student=self.student, is_verified=True)

        self.cat = CourseCategory.objects.create(name='AI', slug='ai')
        self.course = Course.objects.create(title='ML Bootcamp', slug='ml-bootcamp', category=self.cat, instructor=self.teacher, price=1000, is_published=True)
        self.section = CourseSection.objects.create(course=self.course, title='Module 1', order=1)
        self.lesson = Lesson.objects.create(section=self.section, title='Intro', order=1, is_published=True)
        Enrollment.objects.create(user=self.student, course=self.course, status=Enrollment.Status.ACTIVE)

    def test_document_center_upload_permission_and_download(self):
        self.client.force_login(self.student)
        upload = SimpleUploadedFile('marksheet.pdf', b'%PDF-1.4 test content', content_type='application/pdf')
        res = self.client.post('/campus-ops/documents/', {
            'action': 'upload_document',
            'document_type': 'MARKSHEET',
            'title': 'Sem 1 Transcript',
            'document_file': upload,
        })
        self.assertEqual(res.status_code, 302)
        doc = StudentDocument.objects.get(student=self.student, title='Sem 1 Transcript')

        # Unrelated student must receive 404 on direct download
        self.client.force_login(self.other_student)
        res_unauth = self.client.get(f'/campus-ops/documents/{doc.id}/download/')
        self.assertEqual(res_unauth.status_code, 404)

        # Linked parent is allowed
        self.client.force_login(self.parent)
        res_parent = self.client.get(f'/campus-ops/documents/{doc.id}/download/')
        self.assertEqual(res_parent.status_code, 200)

    def test_digital_id_card_qr_pdf_and_verification(self):
        self.client.force_login(self.teacher)
        res = self.client.get('/id-cards/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'data:image/png;base64,')

        card = DigitalIDCard.objects.get(user=self.teacher, is_active=True)
        pdf_res = self.client.get(f'/id-cards/{card.id}/pdf/')
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_res.content.startswith(b'%PDF'))

        self.client.logout()
        verify_res = self.client.get(f'/verify-id/{card.qr_token}/')
        self.assertEqual(verify_res.status_code, 200)
        self.assertContains(verify_res, 'Verified Active Identity Card')

    def test_ptm_promotion_scholarship_lab_grievance_procurement_workflows(self):
        # 1. PTM booking + notes
        self.client.force_login(self.teacher)
        self.client.post('/ptm/', {
            'action': 'create_slot',
            'meeting_date': '2026-12-15',
            'start_time': '10:00',
            'end_time': '10:30',
            'mode': 'NATIVE_LIVE',
        })
        slot = PTMAvailability.objects.first()
        self.client.force_login(self.parent)
        self.client.post('/ptm/', {
            'action': 'book_slot',
            'slot_id': slot.id,
            'student_id': self.student.id,
            'agenda': 'Semester Progress',
        })
        self.assertTrue(ParentTeacherMeeting.objects.filter(student=self.student, parent=self.parent).exists())

        # 2. Academic promotion
        self.client.force_login(self.admin)
        self.client.post('/academic-promotion/', {
            'action': 'create_promotion',
            'student_id': self.student.id,
            'from_term': 'Sem 1',
            'to_term': 'Sem 2',
            'backlog_count': '0',
            'attendance_pct': '92',
            'gpa_or_percentage': '85',
        })
        rec = AcademicPromotionRecord.objects.first()
        self.client.post('/academic-promotion/', {'action': 'decide_promotion', 'rec_id': rec.id, 'status': 'APPROVED'})
        rec.refresh_from_db()
        self.assertEqual(rec.status, AcademicPromotionRecord.Status.APPROVED)

        # 3. Scholarship
        self.client.post('/scholarships/', {
            'action': 'create_scheme',
            'name': 'Merit Excellence Grant',
            'concession_percent': '30',
            'max_award_amount': '15000',
            'min_attendance_pct': '75',
            'min_exam_pct': '65',
            'max_family_income': '800000',
        })
        scheme = ScholarshipScheme.objects.first()
        self.client.force_login(self.student)
        self.client.post('/scholarships/', {
            'action': 'apply_scholarship',
            'scheme_id': scheme.id,
            'declared_family_income': '350000',
            'statement_of_purpose': 'Need-cum-merit applicant',
        })
        app = ScholarshipApplication.objects.first()
        self.client.force_login(self.admin)
        self.client.post('/scholarships/', {
            'action': 'review_application',
            'app_id': app.id,
            'status': 'APPROVED',
            'approved_concession_amount': '15000',
        })
        app.refresh_from_db()
        self.assertEqual(app.status, ScholarshipApplication.Status.APPROVED)

        # 4. Lab + Equipment + Schedule
        self.client.post('/labs/', {'action': 'create_lab', 'name': 'Robotics Lab', 'capacity': '25'})
        lab = Laboratory.objects.first()
        self.client.post('/labs/', {'action': 'add_equipment', 'laboratory_id': lab.id, 'name': 'Raspberry Pi Kit', 'quantity': '10'})
        self.assertEqual(LabEquipment.objects.filter(laboratory=lab).count(), 1)

        # 5. Grievance confidentiality check
        self.client.force_login(self.student)
        self.client.post('/grievances/', {
            'action': 'submit_grievance',
            'category': 'ACADEMIC',
            'subject': 'Confidential Lab Issue',
            'description': 'Equipment calibration help needed.',
            'is_confidential': 'on',
        })
        self.client.force_login(self.other_student)
        res_g_other = self.client.get('/grievances/')
        self.assertNotContains(res_g_other, 'Confidential Lab Issue')

        # 6. Vendor Procurement -> PO -> Paid creates Expense
        vendor = Vendor.objects.create(institute=self.inst, name='Apex Hardware Supplies')
        self.client.force_login(self.admin)
        self.client.post('/procurement/', {'action': 'create_pr', 'item_name': 'Lab Routers', 'quantity': '4', 'estimated_cost': '12000'})
        pr = PurchaseRequest.objects.first()
        self.client.post('/procurement/', {'action': 'issue_po', 'vendor_id': vendor.id, 'pr_id': pr.id, 'total_amount': '12000'})
        po = PurchaseOrder.objects.first()
        self.client.post('/procurement/', {'action': 'record_vendor_payment', 'po_id': po.id, 'amount_paid': '12000'})
        po.refresh_from_db()
        self.assertEqual(po.status, PurchaseOrder.Status.PAID)
        self.assertTrue(Expense.objects.filter(vendor=vendor, amount=Decimal('12000.00')).exists())

    def test_multilingual_en_mr_hi_branding_help_center_and_pwa_sync(self):
        # Multilingual switch EN -> MR -> HI + Devanagari UTF-8 check
        self.client.force_login(self.student)
        self.client.get('/set-language/mr/')
        res_mr = self.client.get('/student/dashboard/')
        self.assertEqual(res_mr.status_code, 200)
        self.assertContains(res_mr, 'पुन्हा स्वागत आहे')

        self.client.get('/set-language/hi/')
        res_hi = self.client.get('/student/dashboard/')
        self.assertEqual(res_hi.status_code, 200)
        self.assertContains(res_hi, 'वापसी पर स्वागत है')

        # Branding studio update
        self.client.force_login(self.admin)
        res_b = self.client.post('/branding/', {
            'institute_name': 'Sahyadri Global Academy',
            'primary_color': '#0d9488',
            'accent_color': '#6366f1',
            'tagline': 'Modern Hybrid Campus',
            'default_language': 'mr',
            'contact_email': 'hello@sahyadri.edu',
            'contact_phone': '9876543210',
        })
        self.assertEqual(res_b.status_code, 302)
        self.inst.refresh_from_db()
        self.assertEqual(self.inst.name, 'Sahyadri Global Academy')

        # Help Center ticket + Offline fallback + PWA sync conflict-safety
        self.client.force_login(self.student)
        res_help = self.client.post('/help-center/', {
            'action': 'create_ticket',
            'category': 'TECHNICAL',
            'priority': 'HIGH',
            'subject': 'PWA Sync Question',
            'message': 'Checking SLA response timer.',
        })
        self.assertEqual(res_help.status_code, 302)
        self.assertEqual(self.client.get('/offline/').status_code, 200)

        sync_res = self.client.post('/api/v1/pwa/sync/', data=json.dumps({
            'notes': [{'id': 'n1', 'title': 'Offline Revision', 'body': 'Linear Algebra notes', 'updated_at': timezone.now().isoformat()}],
            'progress_items': [{'lesson_id': self.lesson.id, 'completed': True, 'client_updated_at': timezone.now().isoformat()}],
        }), content_type='application/json')
        self.assertEqual(sync_res.status_code, 200)
        self.assertEqual(sync_res.json()['synced_notes'], 1)
        self.assertEqual(sync_res.json()['synced_progress'], 1)

        # Librarian role dashboard routing check
        self.assertEqual(self.librarian.get_dashboard_url(), 'admin_library')
        self.client.force_login(self.librarian)
        self.assertEqual(self.client.get('/admin-portal/library/').status_code, 200)

    def test_all_role_portals_and_responsive_assets_render_cleanly(self):
        # Verify specialized roles resolve to real HTTP 200 workspaces
        role_routes = [
            (User.Roles.INSTITUTE_OWNER, '/admin-portal/dashboard/'),
            (User.Roles.INSTITUTE_ADMIN, '/admin-portal/dashboard/'),
            (User.Roles.BRANCH_ADMIN, '/admin-portal/dashboard/'),
            (User.Roles.ACADEMIC_COORDINATOR, '/admin-portal/tracking/'),
            (User.Roles.ASSISTANT_TEACHER, '/teacher/dashboard/'),
            (User.Roles.PARENT, '/parent/dashboard/'),
            (User.Roles.ACCOUNTANT, '/finance/'),
            (User.Roles.HR_MANAGER, '/hr/'),
            (User.Roles.PLACEMENT_OFFICER, '/placement/'),
            (User.Roles.TRANSPORT_MANAGER, '/transport/'),
            (User.Roles.HOSTEL_WARDEN, '/hostel/'),
            (User.Roles.SUPPORT_AGENT, '/help-center/'),
            (User.Roles.CONTENT_MANAGER, '/teacher/videos/'),
        ]
        for idx, (role_val, url) in enumerate(role_routes):
            u = User.objects.create_user(username=f'role_u_{idx}', password='Password123!', role=role_val, institute=self.inst)
            self.client.force_login(u)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed for role {role_val} at {url}")
            html = resp.content.decode('utf-8')
            self.assertIn('viewport-fit=cover', html)
            self.assertIn('skip-link', html)
            if url != '/help-center/':
                self.assertIn('mobile-bottom-nav', html)
            self.assertNotIn('youtube.com/embed', html)
            self.assertNotIn('meet.jit.si', html)

        # Verify public routes + offline/PWA assets
        for pub_url in ('/', '/courses/', '/help-center/', '/offline/'):
            r = self.client.get(pub_url)
            self.assertEqual(r.status_code, 200)
            self.assertIn('manifest.json', r.content.decode('utf-8'))
