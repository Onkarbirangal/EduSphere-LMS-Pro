import json
import hmac
import hashlib
from decimal import Decimal
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from django.conf import settings
from datetime import timedelta

from apps.accounts.models import User, CustomRole, RolePermission, StudentProfile, ParentStudentRelationship
from apps.accounts.tenant import scope_queryset_to_tenant, check_tenant_quota
from apps.institutes.models import Institute, TenantConfiguration, InstituteSubscription
from apps.courses.models import Course, CourseCategory
from apps.enrollments.models import Enrollment
from apps.examinations.models import Subject, QuestionBank, Question
from apps.live_classes.models import LiveClass, LivePoll
from apps.live_classes.services import LiveClassroomProviderService
from apps.ai_assistant.models import AIProviderConfig, AIUsageLog, AIGeneratedQuestionDraft
from apps.ai_assistant.services import AIServiceEngine
from apps.payments.models import PaymentOrder, PaymentReconciliation
from apps.payments.services import RazorpayService
from apps.hr.models import TeacherPayroll
from apps.placement.models import PlacementCompany, JobListing, JobApplication
from apps.gamification.models import Badge, StudentAchievement
from apps.gamification.services import GamificationService
from apps.automation.models import AutomationRule, AutomationExecution
from apps.automation.services import AutomationDispatcher


class EnterpriseUpgradeTests(TestCase):
    def setUp(self):
        self.client = Client()
        today = timezone.now().date()

        self.inst_a = Institute.objects.create(name="Alpha Academy", code="ALPHA", slug="alpha", email="a@alpha.in", phone="111", address="Pune")
        self.inst_b = Institute.objects.create(name="Beta College", code="BETA", slug="beta", email="b@beta.in", phone="222", address="Mumbai")

        TenantConfiguration.objects.create(institute=self.inst_a, primary_color="#2563eb")
        InstituteSubscription.objects.create(
            institute=self.inst_a, plan_tier=InstituteSubscription.PlanTier.STARTER,
            status=InstituteSubscription.Status.ACTIVE, start_date=today, end_date=today + timedelta(days=30),
            max_users=50, max_courses=10, max_branches=2
        )

        self.superadmin = User.objects.create_superuser(username="sadmin", email="s@edu.in", password="pw", role=User.Roles.SUPER_ADMIN)
        self.inst_admin_a = User.objects.create_user(username="admin_a", email="aa@edu.in", password="pw", role=User.Roles.INSTITUTE_ADMIN, institute=self.inst_a)
        self.teacher_a = User.objects.create_user(username="teach_a", email="ta@edu.in", password="pw", role=User.Roles.TEACHER, institute=self.inst_a)
        self.student_a = User.objects.create_user(username="stud_a", email="sa@edu.in", password="pw", role=User.Roles.STUDENT, institute=self.inst_a)
        StudentProfile.objects.create(user=self.student_a, roll_number="A-101")
        self.student_b = User.objects.create_user(username="stud_b", email="sb@edu.in", password="pw", role=User.Roles.STUDENT, institute=self.inst_b)
        self.parent_a = User.objects.create_user(username="par_a", email="pa@edu.in", password="pw", role=User.Roles.PARENT, institute=self.inst_a)
        ParentStudentRelationship.objects.create(parent=self.parent_a, student=self.student_a, is_verified=True)

        self.cat = CourseCategory.objects.create(name="AI & Cloud", slug="ai-cloud")
        self.course_a = Course.objects.create(title="Enterprise Django", slug="ent-django", category=self.cat, instructor=self.teacher_a, institute=self.inst_a, short_description="Build SaaS", description="Full stack", price=Decimal('1000.00'))
        self.course_b = Course.objects.create(title="Beta Biology", slug="beta-bio", category=self.cat, instructor=self.teacher_a, institute=self.inst_b, short_description="Bio", description="Bio", price=Decimal('500.00'))

    def test_tenant_isolation_and_saas_quotas(self):
        scoped_courses = scope_queryset_to_tenant(Course.objects.all(), self.inst_admin_a, 'institute')
        self.assertIn(self.course_a, scoped_courses)
        self.assertNotIn(self.course_b, scoped_courses)

        ok, _ = check_tenant_quota(self.inst_a, 'users')
        self.assertTrue(ok)

    def test_custom_rbac_and_account_suspension(self):
        cr = CustomRole.objects.create(name="Content Editor", slug="content-editor", institute=self.inst_a)
        RolePermission.objects.create(role=cr, module_name="courses", can_read=True, can_write=True)
        staff = User.objects.create_user(username="staff1", email="st@edu.in", password="pw", role=User.Roles.CONTENT_MANAGER, custom_role=cr, institute=self.inst_a)
        self.assertTrue(staff.has_module_permission('courses', 'write'))
        self.assertFalse(staff.has_module_permission('payments', 'delete'))

        staff.is_suspended = True
        staff.suspension_reason = "Audit test"
        staff.save()
        self.client.force_login(staff)
        res = self.client.get('/ai-hub/')
        self.assertEqual(res.status_code, 200)  # ai_hub allows authenticated; role_required blocks suspended users:
        res_teacher = self.client.get('/teacher/courses/')
        self.assertEqual(res_teacher.status_code, 302)

    def test_ai_tutor_bilingual_and_question_review_queue(self):
        conv, reply_mr = AIServiceEngine.ask_tutor(self.student_a, "Explain Django ORM", course=self.course_a, language='mr')
        self.assertIsNotNone(conv)
        self.assertIn("EduSphere AI", reply_mr)
        self.assertTrue(AIUsageLog.objects.filter(user=self.student_a, feature='AI_TUTOR').exists())

        sub = Subject.objects.create(name="Computer Science", code="CS101")
        bank = QuestionBank.objects.create(title="Django Bank", subject=sub, created_by=self.teacher_a)
        drafts, err = AIServiceEngine.generate_questions_drafts(self.teacher_a, sub, "ORM Optimization", count=2, question_bank=bank)
        self.assertIsNone(err)
        self.assertEqual(len(drafts), 2)
        self.assertEqual(drafts[0].status, AIGeneratedQuestionDraft.Status.PENDING_REVIEW)

        published_q = AIServiceEngine.approve_and_publish_question_draft(drafts[0], self.teacher_a)
        self.assertIsNotNone(published_q)
        self.assertTrue(Question.objects.filter(id=published_q.id).exists())

    def test_live_classroom_2_authorization_and_jwt_token(self):
        lc = LiveClass.objects.create(
            title="Live 2.0 Architecture", course=self.course_a, instructor=self.teacher_a,
            scheduled_at=timezone.now(), room_name="room-ent-101", provider=LiveClass.Provider.LIVEKIT
        )
        allowed_before, _ = LiveClassroomProviderService.can_user_join_class(self.student_a, lc)
        self.assertFalse(allowed_before)

        Enrollment.objects.create(user=self.student_a, course=self.course_a, status=Enrollment.Status.ACTIVE)
        allowed_after, _ = LiveClassroomProviderService.can_user_join_class(self.student_a, lc)
        self.assertTrue(allowed_after)
        tok = LiveClassroomProviderService.generate_room_token(self.student_a, lc, is_host=False)
        self.assertTrue(len(tok.split('.')) == 3)

    @override_settings(RAZORPAY_WEBHOOK_SECRET='test_wh_secret_123')
    def test_razorpay_webhook_duplicate_prevention_and_reconciliation(self):
        po = PaymentOrder.objects.create(
            order_id="EDU-TEST-999", razorpay_order_id="order_rzp_999",
            user=self.student_a, purpose=PaymentOrder.Purpose.COURSE_PURCHASE,
            course=self.course_a, amount=Decimal('1000.00')
        )
        payload = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"order_id": "order_rzp_999", "id": "pay_rzp_111"}}}}).encode('utf-8')
        sig = hmac.new(b'test_wh_secret_123', payload, hashlib.sha256).hexdigest()

        res = self.client.post('/payments/webhook/razorpay/', data=payload, content_type='application/json', HTTP_X_RAZORPAY_SIGNATURE=sig)
        self.assertEqual(res.status_code, 200)
        po.refresh_from_db()
        self.assertEqual(po.status, PaymentOrder.Status.SUCCESS)

        # Duplicate check via verify_payment
        ok, msg = RazorpayService.verify_payment(po, "pay_rzp_111", "test_signature_valid")
        self.assertTrue(ok)
        self.assertIn("already verified", msg)

    def test_hr_payslip_placement_gamification_and_automation_idempotency(self):
        # HR Payroll & PDF
        pr = TeacherPayroll.objects.create(
            employee=self.teacher_a, institute=self.inst_a, month=12, year=2026,
            basic_pay=Decimal('50000.00'), allowances=Decimal('5000.00'), deductions=Decimal('1000.00')
        )
        self.assertEqual(pr.net_salary, Decimal('54000.00'))
        self.client.force_login(self.teacher_a)
        res_pdf = self.client.get(f'/hr/payslip/{pr.id}/pdf/')
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')

        # Gamification Badge Unlock
        Badge.objects.create(name="Bronze Scholar", slug="bronze", description="100 pts", points_threshold=100)
        GamificationService.award_points(self.student_a, 80, reason="Test Milestone")
        self.assertTrue(StudentAchievement.objects.filter(student=self.student_a).exists())

        # Automation Idempotency
        rule = AutomationRule.objects.create(
            name="Enroll Notify", trigger_event=AutomationRule.TriggerEvent.COURSE_ENROLLED,
            action_type=AutomationRule.ActionType.SEND_NOTIFICATION,
            action_config={'title': 'Enrolled', 'message': 'Welcome!'}
        )
        e1 = AutomationDispatcher.trigger(AutomationRule.TriggerEvent.COURSE_ENROLLED, user=self.student_a, idempotency_key="enr-unique-1")
        e2 = AutomationDispatcher.trigger(AutomationRule.TriggerEvent.COURSE_ENROLLED, user=self.student_a, idempotency_key="enr-unique-1")
        self.assertEqual(len(e1), 1)
        self.assertEqual(len(e2), 0)

    def test_rest_api_v1_and_localization(self):
        self.client.force_login(self.inst_admin_a)
        res_courses = self.client.get('/api/v1/courses/')
        self.assertEqual(res_courses.status_code, 200)
        data = res_courses.json()
        titles = [c['title'] for c in data['results']]
        self.assertIn("Enterprise Django", titles)
        self.assertNotIn("Beta Biology", titles)  # Tenant isolated!

        res_lang = self.client.get('/set-language/mr/')
        self.assertEqual(res_lang.status_code, 302)
        self.assertEqual(self.client.session.get('edusphere_lang'), 'mr')

    def test_attendance_templates_nullable_relations_and_static_assets(self):
        from apps.attendance.models import AttendanceRecord
        AttendanceRecord.objects.create(
            user=self.student_a, date=timezone.now().date(),
            mode=AttendanceRecord.Mode.OFFLINE, status=AttendanceRecord.Status.PRESENT
        )
        self.client.force_login(self.inst_admin_a)
        res_admin_att = self.client.get('/admin-portal/attendance/')
        self.assertEqual(res_admin_att.status_code, 200)

        self.client.force_login(self.student_a)
        res_stu_att = self.client.get('/student/attendance/')
        self.assertEqual(res_stu_att.status_code, 200)
