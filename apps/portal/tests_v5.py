import json
from decimal import Decimal
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User, UserVerificationToken, TeacherProfile
from apps.institutes.models import Institute, TenantConfiguration
from apps.courses.models import Course, CourseCategory, CourseSection, Lesson
from apps.examinations.models import Subject, QuestionBank, Question, QuestionOption, Examination, ExamQuestion, ExamAttempt
from apps.scheduling.models import LeaveRequest
from apps.communication.models import MessageThread, Message, UserBlock
from apps.automation.models import AutomationRule, AutomationExecution, NotificationPreference
from apps.placement.models import PlacementCompany, CareerProfile
from apps.campus_ops.models import BlogPost, DemoRequest, InstituteOnboardingRequest, StudentDocument


class EduSphereV5UpgradeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.inst = Institute.objects.create(
            name='V5 Academy', code='V5A', slug='v5-academy',
            email='admin@v5academy.edu', phone='9988776655', address='Pune'
        )
        TenantConfiguration.objects.create(institute=self.inst)
        self.admin = User.objects.create_user(username='v5_admin', password='Password123!', email='adm@v5.edu', role=User.Roles.INSTITUTE_ADMIN, institute=self.inst)
        self.superadmin = User.objects.create_user(username='v5_sa', password='Password123!', email='sa@v5.edu', role=User.Roles.SUPER_ADMIN)
        self.teacher = User.objects.create_user(username='v5_teacher', password='Password123!', email='tch@v5.edu', role=User.Roles.TEACHER, institute=self.inst)
        self.sub_teacher = User.objects.create_user(username='v5_sub', password='Password123!', email='sub@v5.edu', role=User.Roles.TEACHER, institute=self.inst)
        self.student = User.objects.create_user(username='v5_student', password='Password123!', email='stu@v5.edu', role=User.Roles.STUDENT, institute=self.inst)
        self.hr = User.objects.create_user(username='v5_hr', password='Password123!', email='hr@v5.edu', role=User.Roles.HR_MANAGER, institute=self.inst)

        TeacherProfile.objects.create(user=self.teacher, specialization='AI & Algorithms')
        self.cat = CourseCategory.objects.create(name='Systems', slug='systems')
        self.course = Course.objects.create(title='Distributed Systems', slug='distributed-systems', category=self.cat, instructor=self.teacher, price=1500, is_published=True)
        self.subject = Subject.objects.create(name='Distributed Systems', code='DS-501')

    def test_public_website_pages_and_lead_capture(self):
        BlogPost.objects.create(title='Welcome to V5.0', slug='welcome-v5', excerpt='Ecosystem overview', content='Full details.', author=self.teacher)
        for url in ('/about/', '/programs/', '/institutes/', '/faculty/', '/pricing/', '/blog/', '/contact/', '/register/institute/', '/legal/privacy/', '/legal/terms/'):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f"Public URL failed: {url}")

        res_demo = self.client.post('/contact/', {
            'full_name': 'Rohan Kulkarni',
            'email': 'rohan@college.edu',
            'phone': '9123456780',
            'organization_name': 'Pune Engineering College',
            'request_type': 'DEMO',
            'message': 'Need multi-campus demo.',
        })
        self.assertEqual(res_demo.status_code, 302)
        self.assertTrue(DemoRequest.objects.filter(email='rohan@college.edu').exists())

        res_inst = self.client.post('/register/institute/', {
            'institute_name': 'Deccan Institute of Tech',
            'institute_code': 'DIT01',
            'admin_name': 'Dr. Deshmukh',
            'admin_email': 'dean@dit.edu',
            'admin_phone': '9000011111',
            'city': 'Pune',
            'desired_plan': 'ENTERPRISE',
        })
        self.assertEqual(res_inst.status_code, 302)
        self.assertTrue(InstituteOnboardingRequest.objects.filter(institute_code='DIT01').exists())

    def test_security_rate_limit_2fa_email_verify_reset_and_file_guard(self):
        # 1. Login rate limit after 5 failed attempts -> 429 on 6th
        for _ in range(5):
            r = self.client.post('/login/', {'username': 'v5_student', 'password': 'WrongPassword'})
            self.assertEqual(r.status_code, 200)
        r_locked = self.client.post('/login/', {'username': 'v5_student', 'password': 'Password123!'})
        self.assertEqual(r_locked.status_code, 429)
        cache.clear()

        # 2. Optional 2FA flow
        self.student.two_factor_enabled = True
        self.student.save(update_fields=['two_factor_enabled'])
        r_2fa = self.client.post('/login/', {'username': 'v5_student', 'password': 'Password123!'})
        self.assertRedirects(r_2fa, '/login/verify-2fa/')
        tok = UserVerificationToken.objects.filter(user=self.student, token_type=UserVerificationToken.TokenType.TWO_FACTOR_OTP).first()
        r_otp = self.client.post('/login/verify-2fa/', {'otp_code': tok.otp_code})
        self.assertEqual(r_otp.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.student.id)

        # 3. Email verification
        self.client.get('/verify-email/send/')
        ev_tok = UserVerificationToken.objects.filter(user=self.student, token_type=UserVerificationToken.TokenType.EMAIL_VERIFY).first()
        self.client.get(f'/verify-email/{ev_tok.token}/')
        self.student.refresh_from_db()
        self.assertTrue(self.student.is_verified)

        # 4. Password reset
        self.client.logout()
        self.client.post('/forgot-password/', {'identifier': 'stu@v5.edu'})
        pr_tok = UserVerificationToken.objects.filter(user=self.student, token_type=UserVerificationToken.TokenType.PASSWORD_RESET).first()
        self.client.post(f'/reset-password/{pr_tok.token}/', {'password': 'NewPass999!', 'confirm_password': 'NewPass999!'})
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password('NewPass999!'))

        # 5. Unsafe file extension guard on Document Center
        self.client.force_login(self.student)
        bad_file = SimpleUploadedFile('malware.exe', b'MZ...', content_type='application/octet-stream')
        self.client.post('/campus-ops/documents/', {
            'action': 'upload_document',
            'document_type': 'OTHER',
            'title': 'Blocked Executable',
            'document_file': bad_file,
        })
        self.assertFalse(StudentDocument.objects.filter(title='Blocked Executable').exists())

    def test_ai_intelligence_hindi_teacher_plan_and_admin_audit(self):
        self.client.force_login(self.student)
        r_hi = self.client.post('/ai-hub/', {'action': 'ask_tutor', 'prompt': 'CAP theorem explain', 'language': 'hi', 'course_id': self.course.id})
        self.assertEqual(r_hi.status_code, 302)

        self.client.force_login(self.teacher)
        r_lp = self.client.post('/ai-hub/', {'action': 'generate_lesson_plan', 'lesson_topic': 'Raft Consensus', 'course_id': self.course.id, 'language': 'en'})
        self.assertEqual(r_lp.status_code, 302)
        self.assertIn('Raft Consensus', self.client.session.get('ai_lesson_plan_output', ''))

        self.client.force_login(self.admin)
        r_adm = self.client.post('/ai-hub/', {'action': 'run_admin_audit'})
        self.assertEqual(r_adm.status_code, 302)
        self.assertIn('AI Institute Operations', self.client.session.get('ai_admin_audit_output', ''))

    def test_exam_engine_v5_mcq_multiple_autosave_and_erp_json(self):
        q1 = Question.objects.create(subject=self.subject, question_text='Select prime numbers', question_type=Question.QuestionType.MCQ_MULTIPLE, marks=Decimal('4.00'), negative_marks=Decimal('1.00'))
        o1 = QuestionOption.objects.create(question=q1, option_text='2', is_correct=True, order=1)
        o2 = QuestionOption.objects.create(question=q1, option_text='3', is_correct=True, order=2)
        o3 = QuestionOption.objects.create(question=q1, option_text='4', is_correct=False, order=3)
        q2 = Question.objects.create(subject=self.subject, question_text='Write hello world in Python', question_type=Question.QuestionType.CODING, marks=Decimal('6.00'))

        exam = Examination.objects.create(
            title='V5 Systems Midterm', course=self.course, subject=self.subject,
            total_marks=Decimal('10.00'), passing_marks=Decimal('4.00'), duration_minutes=30,
            start_time=timezone.now() - timezone.timedelta(minutes=5),
            end_time=timezone.now() + timezone.timedelta(minutes=45),
            randomize_questions=True, randomize_options=True, max_attempts=1
        )
        ExamQuestion.objects.create(examination=exam, question=q1, order=1)
        ExamQuestion.objects.create(examination=exam, question=q2, order=2)

        self.client.force_login(self.student)
        # Opening twice must reuse the IN_PROGRESS attempt cleanly
        self.client.get(f'/student/exams/{exam.id}/take/')
        res2 = self.client.get(f'/student/exams/{exam.id}/take/')
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(ExamAttempt.objects.filter(examination=exam, student=self.student).count(), 1)
        att = ExamAttempt.objects.get(examination=exam, student=self.student)

        # Live autosave + tab switch
        auto = self.client.post('/api/v1/exam/autosave/', data=json.dumps({
            'attempt_id': att.id, 'question_id': q1.id, 'option_ids': [o1.id, o2.id], 'tab_switch': True
        }), content_type='application/json')
        self.assertEqual(auto.status_code, 200)
        self.assertEqual(auto.json()['tab_switches'], 1)

        # Submit full exam
        res_sub = self.client.post(f'/student/exams/{exam.id}/take/', {
            f'question_{q1.id}': [str(o1.id), str(o2.id)],
            f'question_{q2.id}': 'print("hello")',
        })
        self.assertEqual(res_sub.status_code, 302)
        att.refresh_from_db()
        self.assertEqual(att.total_score, Decimal('4.00'))
        self.assertTrue(att.is_passed)

        # ERP Merit List + JSON Export/Import
        self.client.force_login(self.admin)
        self.assertContains(self.client.get('/exam-erp/'), 'v5_student')
        exp = self.client.get('/exam-erp/?export=questions_json')
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(exp['Content-Type'], 'application/json')

    def test_automation_hr_leave_career_and_community_moderation(self):
        # 1. Automation Center
        self.client.force_login(self.admin)
        self.client.post('/automation-center/', {
            'action': 'create_rule',
            'name': 'WhatsApp Attendance Alert',
            'trigger_event': AutomationRule.TriggerEvent.LOW_ATTENDANCE,
            'action_type': AutomationRule.ActionType.SEND_WHATSAPP,
            'title': 'Attendance Alert',
            'message': 'Please attend classes regularly.',
        })
        self.assertTrue(AutomationRule.objects.filter(action_type=AutomationRule.ActionType.SEND_WHATSAPP).exists())

        self.client.force_login(self.student)
        self.client.post('/automation-center/', {'action': 'save_preferences', 'in_app_enabled': 'on', 'whatsapp_enabled': 'on'})
        pref = NotificationPreference.objects.get(user=self.student)
        self.assertTrue(pref.whatsapp_enabled)

        # 2. HR Leave & Substitute Allocation
        lr = LeaveRequest.objects.create(
            user=self.teacher, leave_type=LeaveRequest.LeaveType.ACADEMIC,
            start_date=timezone.localdate(), end_date=timezone.localdate(), reason='IEEE Conference'
        )
        self.client.force_login(self.hr)
        self.client.post('/hr/', {
            'action': 'decide_leave',
            'leave_id': lr.id,
            'status': 'APPROVED',
            'substitute_teacher_id': self.sub_teacher.id,
        })
        lr.refresh_from_db()
        self.assertEqual(lr.status, LeaveRequest.Status.APPROVED)
        self.assertEqual(lr.substitute_teacher_id, self.sub_teacher.id)

        # 3. Placement Career Profile
        self.client.force_login(self.student)
        self.client.post('/placement/', {
            'action': 'save_career_profile',
            'headline': 'Full Stack Django Engineer',
            'skills': 'Python, Django, LiveKit',
            'preferred_roles': 'Backend Engineer',
        })
        cp = CareerProfile.objects.get(student=self.student)
        self.assertEqual(cp.headline, 'Full Stack Django Engineer')

        # 4. Community Moderation + Block
        t = MessageThread.objects.create(title='Course Forum')
        t.participants.add(self.student, self.teacher)
        m = Message.objects.create(thread=t, sender=self.student, body='Spam link here', is_flagged_abuse=True)
        self.client.force_login(self.teacher)
        self.client.post('/messages-hub/', {'action': 'moderate_message', 'message_id': m.id, 'decision': 'delete'})
        m.refresh_from_db()
        self.assertTrue(m.is_deleted_by_mod)
