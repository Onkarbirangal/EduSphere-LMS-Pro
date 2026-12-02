from decimal import Decimal
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User, StudentProfile
from apps.courses.models import Course, CourseCategory, CourseSection, Lesson
from apps.enrollments.models import Enrollment, LearningProgress
from apps.examinations.models import Subject, QuestionBank, Question, QuestionOption, Examination, ExamQuestion, ExamAttempt, StudentAnswer
from apps.payments.models import PaymentOrder, Invoice
from apps.payments.services import RazorpayService
from apps.certificates.models import Certificate
from apps.certificates.services import CertificateService

class EduSphereCoreTestSuite(TestCase):
    def setUp(self):
        self.client = Client()

        # Admin user
        self.admin = User.objects.create_superuser(
            username='admin_test',
            email='admin@test.com',
            password='testpassword',
            role=User.Roles.SUPER_ADMIN
        )

        # Teacher user
        self.teacher = User.objects.create_user(
            username='teacher_test',
            email='teacher@test.com',
            password='testpassword',
            role=User.Roles.TEACHER
        )

        # Student user
        self.student = User.objects.create_user(
            username='student_test',
            email='student@test.com',
            password='testpassword',
            role=User.Roles.STUDENT
        )
        StudentProfile.objects.create(user=self.student, roll_number='TEST-001')

        # Course Category
        self.category = CourseCategory.objects.create(name='Test Category', slug='test-category')

        # Course
        self.course = Course.objects.create(
            title='Test Architecture Course',
            slug='test-architecture-course',
            category=self.category,
            instructor=self.teacher,
            short_description='Test short overview',
            description='Detailed test description',
            delivery_mode=Course.DeliveryMode.ONLINE,
            price=Decimal('1000.00'),
            discounted_price=Decimal('500.00'),
            duration_hours=10,
            is_published=True
        )

        # Section & Lesson
        self.section = CourseSection.objects.create(course=self.course, title='Module 1', order=1)
        self.lesson = Lesson.objects.create(
            section=self.section,
            title='Lesson 1.1',
            order=1,
            duration_minutes=20,
            is_published=True
        )

    def test_course_effective_price_and_discount(self):
        self.assertEqual(self.course.effective_price, Decimal('500.00'))
        self.assertEqual(self.course.discount_percentage, 50)

    def test_public_pages_status_code(self):
        urls = [
            reverse('home'),
            reverse('course_catalog'),
            reverse('course_detail', kwargs={'slug': self.course.slug}),
            reverse('book_store'),
            reverse('offline_centers'),
            reverse('verify_certificate'),
            reverse('login'),
            reverse('register'),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"URL {url} failed with status {response.status_code}")

    def test_user_authentication_and_dispatch(self):
        login_success = self.client.login(username='student_test', password='testpassword')
        self.assertTrue(login_success)

        response = self.client.get(reverse('portal_dispatch'), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'student/dashboard.html')

    def test_enrollment_and_progress_recalculation(self):
        enrollment = Enrollment.objects.create(user=self.student, course=self.course)
        self.assertEqual(enrollment.completion_percentage, 0)

        LearningProgress.objects.create(
            enrollment=enrollment,
            lesson=self.lesson,
            is_completed=True
        )
        progress = enrollment.recalculate_progress()
        self.assertEqual(progress, 100)
        self.assertEqual(enrollment.status, Enrollment.Status.COMPLETED)

    def test_razorpay_order_and_payment_verification(self):
        order = RazorpayService.create_order(
            user=self.student,
            amount=Decimal('500.00'),
            purpose=PaymentOrder.Purpose.COURSE_PURCHASE,
            course=self.course
        )
        self.assertIsNotNone(order.order_id)
        self.assertEqual(order.status, PaymentOrder.Status.CREATED)

        # Verify payment
        success, msg = RazorpayService.verify_payment(
            payment_order=order,
            razorpay_payment_id='pay_test_123',
            razorpay_signature='test_signature_valid'
        )
        self.assertTrue(success)
        self.assertEqual(order.status, PaymentOrder.Status.SUCCESS)

        # Check invoice generated
        invoice = Invoice.objects.filter(payment=order).first()
        self.assertIsNotNone(invoice)
        self.assertEqual(invoice.total_amount, Decimal('500.00'))

        # Check enrollment fulfilled
        enr = Enrollment.objects.filter(user=self.student, course=self.course).first()
        self.assertIsNotNone(enr)
        self.assertEqual(enr.status, Enrollment.Status.ACTIVE)

    def test_examination_auto_grading(self):
        subj = Subject.objects.create(name='Test Subject', code='SUBJ-01')
        q = Question.objects.create(
            subject=subj,
            question_text='Is Django a Python web framework?',
            question_type=Question.QuestionType.TRUE_FALSE,
            marks=Decimal('5.00')
        )
        opt_true = QuestionOption.objects.create(question=q, option_text='True', is_correct=True)
        opt_false = QuestionOption.objects.create(question=q, option_text='False', is_correct=False)

        exam = Examination.objects.create(
            title='Test Exam',
            course=self.course,
            total_marks=Decimal('5.00'),
            passing_marks=Decimal('3.00'),
            start_time=timezone.now(),
            end_time=timezone.now() + timezone.timedelta(days=1)
        )
        ExamQuestion.objects.create(examination=exam, question=q)

        # Student Attempt
        attempt = ExamAttempt.objects.create(examination=exam, student=self.student)
        ans = StudentAnswer.objects.create(attempt=attempt, question=q)
        ans.selected_options.add(opt_true)

        score = attempt.calculate_results()
        self.assertEqual(score, Decimal('5.00'))
        self.assertEqual(attempt.percentage, Decimal('100.00'))
        self.assertTrue(attempt.is_passed)

    def test_certificate_generation_and_verification(self):
        # Complete all lessons
        enr = Enrollment.objects.create(user=self.student, course=self.course)
        LearningProgress.objects.create(enrollment=enr, lesson=self.lesson, is_completed=True)
        enr.recalculate_progress()

        can_issue, _ = CertificateService.can_issue_certificate(self.student, self.course)
        self.assertTrue(can_issue)

        cert = CertificateService.issue_course_certificate(
            student=self.student,
            course=self.course,
            issued_by=self.teacher
        )
        self.assertIsNotNone(cert.certificate_number)
        self.assertTrue(cert.qr_code_image.name.endswith('.png'))
        self.assertTrue(cert.pdf_file.name.endswith('.pdf'))

        # Verify via URL
        response = self.client.get(reverse('verify_certificate_uuid', kwargs={'uuid_str': str(cert.verification_uuid)}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, cert.certificate_number)

    def test_v10_health_check_robots_and_sitemap(self):
        res_health = self.client.get('/health/')
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.json()['status'], 'ok')

        res_robots = self.client.get('/robots.txt')
        self.assertEqual(res_robots.status_code, 200)
        self.assertIn('Sitemap:', res_robots.content.decode('utf-8'))

        res_sitemap = self.client.get('/sitemap.xml')
        self.assertEqual(res_sitemap.status_code, 200)
        self.assertIn('<urlset', res_sitemap.content.decode('utf-8'))

    @override_settings(
        SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO', 'https'),
        SECURE_SSL_REDIRECT=True,
        SECURE_REDIRECT_EXEMPT=[r'^health/$'],
    )
    def test_render_https_proxy_no_redirect_loop(self):
        # Forwarded HTTPS from Render proxy must return 200, not 301 redirect loop
        res_home = self.client.get('/', HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(res_home.status_code, 200)

        # Internal /health/ check over HTTP must remain exempt from HTTPS redirect
        res_health = self.client.get('/health/')
        self.assertEqual(res_health.status_code, 200)
