from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User, StudentAdmission
from apps.institutes.models import Institute, Branch, AcademicYear, TenantConfiguration
from apps.courses.models import Course, CourseCategory
from apps.payments.models import FeeStructure, FeeInstallment, BudgetAllocation, Expense
from apps.automation.models import AutomationRule, AutomationExecution
from apps.campus_ops.models import (
    UniversityAffiliation, AcademicProgram, ResearchAndInternshipRecord,
    EmergencyContact, CounsellingAppointment, CampusIncidentReport,
    FacilityBooking, PartnerAPIKey, WebhookEndpoint
)


class EduSphereV6UpgradeTests(TestCase):
    def setUp(self):
        self.inst = Institute.objects.create(
            name='V6 University Campus', code='V6UC', slug='v6-uc',
            email='dean@v6.edu', phone='9988001122', address='Pune'
        )
        self.branch = Branch.objects.create(
            institute=self.inst, name='Main Campus', code='MC01',
            address='Pune', city='Pune', state='MH', postal_code='411001',
            phone='9988001122', email='mc@v6.edu'
        )
        self.ay = AcademicYear.objects.create(name='2026-2027', start_date='2026-06-01', end_date='2027-05-31')
        TenantConfiguration.objects.create(institute=self.inst)

        self.principal = User.objects.create_user(username='v6_principal', password='Password123!', role=User.Roles.PRINCIPAL, institute=self.inst)
        self.hod = User.objects.create_user(username='v6_hod', password='Password123!', role=User.Roles.HOD, institute=self.inst)
        self.recruiter = User.objects.create_user(username='v6_recruiter', password='Password123!', role=User.Roles.RECRUITER, institute=self.inst)
        self.student1 = User.objects.create_user(username='v6_stu1', password='Password123!', role=User.Roles.STUDENT, institute=self.inst)
        self.student2 = User.objects.create_user(username='v6_stu2', password='Password123!', role=User.Roles.STUDENT, institute=self.inst)
        self.accountant = User.objects.create_user(username='v6_acc', password='Password123!', role=User.Roles.ACCOUNTANT, institute=self.inst)

        self.cat = CourseCategory.objects.create(name='Engineering', slug='eng')
        self.course = Course.objects.create(title='Data Engineering V6', slug='data-eng-v6', category=self.cat, instructor=self.hod, price=2000, is_published=True)

    def test_v6_roles_and_security_isolation(self):
        self.assertEqual(self.principal.get_dashboard_url(), 'admin_dashboard')
        self.assertEqual(self.hod.get_dashboard_url(), 'admin_dashboard')
        self.assertEqual(self.recruiter.get_dashboard_url(), 'placement_portal')

        # Students must be blocked from DevOps / Integration Center & System Health
        self.client.force_login(self.student1)
        self.assertEqual(self.client.get('/integrations/').status_code, 302)
        self.assertEqual(self.client.get('/system-health/').status_code, 302)

        # Principal / Recruiter reach their dashboards
        self.client.force_login(self.principal)
        self.assertEqual(self.client.get('/admin-portal/dashboard/').status_code, 200)
        self.assertEqual(self.client.get('/system-health/').status_code, 200)
        self.client.force_login(self.recruiter)
        self.assertEqual(self.client.get('/placement/').status_code, 200)

    def test_university_nep_research_health_safety_and_facility_conflict(self):
        # 1. University affiliation & NEP 2020 program
        self.client.force_login(self.principal)
        self.client.post('/university/', {
            'action': 'add_affiliation',
            'university_name': 'Savitribai Phule Pune University',
            'accreditation_body': 'NAAC',
            'accreditation_grade': 'A++',
        })
        af = UniversityAffiliation.objects.first()
        self.client.post('/university/', {
            'action': 'add_program',
            'affiliation_id': af.id,
            'name': 'B.Tech AI & Data Science',
            'code': 'BT-AIDS',
            'framework': 'NEP_2020',
            'total_credits': '160',
            'total_seats': '100',
        })
        prog = AcademicProgram.objects.get(code='BT-AIDS')
        self.assertEqual(prog.reserved_quotas_json['OPEN'], 50)

        # Student submits research record & HOD verifies
        self.client.force_login(self.student1)
        self.client.post('/university/', {'action': 'submit_research', 'record_type': 'RESEARCH', 'title': 'Sparse Attention Study', 'credits_earned': '4.0'})
        rec = ResearchAndInternshipRecord.objects.first()
        self.client.force_login(self.hod)
        self.client.post('/university/', {'action': 'verify_research', 'rec_id': rec.id, 'score_or_grade': 'A+'})
        rec.refresh_from_db()
        self.assertTrue(rec.is_verified)

        # 2. Health, Safety & Strict Confidential Isolation
        self.client.force_login(self.student1)
        self.client.post('/health-safety/', {
            'action': 'report_incident',
            'incident_type': 'ANTI_RAGGING',
            'location': 'Hostel Block B',
            'description': 'Private welfare complaint 9981',
            'is_confidential': 'on',
        })
        self.client.force_login(self.student2)
        res_other = self.client.get('/health-safety/')
        self.assertNotContains(res_other, 'Private welfare complaint 9981')

        # 3. Facility double-booking overlap prevention
        self.client.force_login(self.student1)
        self.client.post('/facilities/', {
            'action': 'book_facility', 'facility_type': 'AUDITORIUM', 'facility_name': 'Main Auditorium',
            'booking_date': '2026-12-20', 'start_time': '10:00', 'end_time': '12:00', 'purpose': 'Tech Talk'
        })
        self.client.post('/facilities/', {
            'action': 'book_facility', 'facility_type': 'AUDITORIUM', 'facility_name': 'Main Auditorium',
            'booking_date': '2026-12-20', 'start_time': '11:00', 'end_time': '13:00', 'purpose': 'Conflict Talk'
        })
        self.assertEqual(FacilityBooking.objects.filter(facility_name='Main Auditorium', booking_date='2026-12-20').count(), 1)

    def test_integrations_finance_budgets_late_fees_offer_letter_automation_and_seo(self):
        # 1. Integration Center API key + webhook retry (secrets never leaked raw in table)
        self.client.force_login(self.principal)
        self.client.post('/integrations/', {'action': 'create_api_key', 'name': 'ERP BI Connector', 'scopes': 'read:courses'})
        res_int = self.client.get('/integrations/')
        self.assertEqual(res_int.status_code, 200)
        self.assertTrue(PartnerAPIKey.objects.filter(name='ERP BI Connector').exists())
        self.client.post('/integrations/', {'action': 'create_webhook', 'name': 'Payment Hook', 'target_url': 'https://example.org/hook'})
        ep = WebhookEndpoint.objects.first()
        self.client.post('/integrations/', {'action': 'retry_webhook', 'endpoint_id': ep.id})
        self.assertEqual(ep.deliveries.count(), 2)

        # 2. Automation Center real trigger execution
        self.client.post('/automation-center/', {
            'action': 'create_rule', 'name': 'SMS Fee Alert',
            'trigger_event': 'LOW_ATTENDANCE', 'action_type': 'SEND_SMS',
            'title': 'SMS Reminder', 'message': 'Attendance warning'
        })
        self.client.post('/automation-center/', {'action': 'dispatch_test', 'trigger_event': 'LOW_ATTENDANCE'})
        self.assertTrue(AutomationExecution.objects.filter(status=AutomationExecution.Status.SUCCESS).exists())

        # 3. Finance Budget + Late Fee Engine
        fs = FeeStructure.objects.create(institute=self.inst, branch=self.branch, course=self.course, academic_year=self.ay, total_fee=Decimal('10000.00'))
        FeeInstallment.objects.create(fee_structure=fs, student=self.student1, installment_number=1, amount_due=Decimal('5000.00'), due_date=timezone.localdate() - timezone.timedelta(days=5))
        self.client.force_login(self.accountant)
        self.client.post('/finance/', {'action': 'add_budget', 'department_name': 'CS Labs', 'category': 'OTHER', 'allocated_amount': '100000'})
        self.client.post('/finance/', {'action': 'apply_late_fees', 'late_fee_amount': '350'})
        inst_fee = FeeInstallment.objects.first()
        self.assertEqual(inst_fee.status, FeeInstallment.Status.OVERDUE)
        self.assertEqual(inst_fee.late_fee_applied, Decimal('350.00'))

        # 4. Admissions Offer Letter PDF & SEO sitemap/robots
        adm = StudentAdmission.objects.create(application_number='ADM-V6-001', institute=self.inst, student=self.student1, target_course=self.course, status=StudentAdmission.Status.APPROVED)
        self.client.force_login(self.student1)
        pdf_res = self.client.get(f'/admissions/{adm.id}/offer-letter/')
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res['Content-Type'], 'application/pdf')

        self.assertEqual(self.client.get('/sitemap.xml').status_code, 200)
        self.assertContains(self.client.get('/sitemap.xml'), '/courses/data-eng-v6/')
        self.assertEqual(self.client.get('/robots.txt').status_code, 200)
