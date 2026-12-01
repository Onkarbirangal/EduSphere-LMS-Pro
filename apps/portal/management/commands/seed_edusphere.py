import os
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.accounts.models import User, UserProfile, StudentProfile, TeacherProfile, ParentProfile
from apps.institutes.models import Institute, Branch, Classroom, AcademicYear
from apps.courses.models import CourseCategory, Course, CourseSection, Lesson, CourseReview
from apps.batches.models import Batch, BatchStudent, BatchTeacher
from apps.enrollments.models import Enrollment, LearningProgress
from apps.live_classes.models import LiveClass, LectureRecording
from apps.materials.models import StudyMaterial, MaterialCategory
from apps.examinations.models import Subject, QuestionBank, Question, QuestionOption, Examination, ExamQuestion, ExamAttempt, StudentAnswer
from apps.assignments.models import Assignment, AssignmentSubmission
from apps.library.models import BookCategory, Book, LibraryIssue, BookOrder
from apps.payments.models import PaymentOrder, Invoice
from apps.attendance.models import AttendanceRecord
from apps.certificates.models import CertificateTemplate
from apps.certificates.services import CertificateService
from apps.communication.models import Notification

class Command(BaseCommand):
    help = "Seeds database with realistic demonstration data across all EduSphere modules"

    def handle(self, *args, **options):
        self.stdout.write("Seeding EduSphere LMS Pro Database...")

        # 1. Academic Year
        acad_year, _ = AcademicYear.objects.get_or_create(
            name="2026-2027",
            defaults={
                'start_date': timezone.now().date(),
                'end_date': timezone.now().date() + timezone.timedelta(days=365),
                'is_current': True
            }
        )

        # 2. Institutes & Branches
        inst, _ = Institute.objects.get_or_create(
            code="AITM-01",
            defaults={
                'name': "Apex Institute of Technology & Management",
                'slug': "apex-institute",
                'email': "info@apex.edu",
                'phone': "+91 20 25678900",
                'address': "Plot 42, Knowledge Park, Hinjewadi Phase 1, Pune",
                'is_active': True
            }
        )

        branch1, _ = Branch.objects.get_or_create(
            code="PUNE-HQ",
            defaults={
                'institute': inst,
                'name': "Apex Pune Main Campus",
                'address': "Sector 5, Hinjewadi Phase 1",
                'city': "Pune",
                'state': "Maharashtra",
                'postal_code': "411057",
                'phone': "+91 20 25678901",
                'email': "pune@apex.edu",
                'is_active': True
            }
        )

        branch2, _ = Branch.objects.get_or_create(
            code="MUMBAI-TC",
            defaults={
                'institute': inst,
                'name': "Apex Mumbai Tech Campus",
                'address': "Andheri East, Saki Naka Tech Hub",
                'city': "Mumbai",
                'state': "Maharashtra",
                'postal_code': "400072",
                'phone': "+91 22 28549900",
                'email': "mumbai@apex.edu",
                'is_active': True
            }
        )

        room1, _ = Classroom.objects.get_or_create(
            branch=branch1,
            room_number="101",
            defaults={
                'name': "Turing Smart Lecture Hall",
                'capacity': 60,
                'has_projector': True,
                'has_camera': True,
                'has_air_conditioning': True
            }
        )

        room2, _ = Classroom.objects.get_or_create(
            branch=branch1,
            room_number="204",
            defaults={
                'name': "Lovelace AI & Robotics Lab",
                'capacity': 40,
                'has_projector': True,
                'has_camera': True,
                'has_air_conditioning': True
            }
        )

        # 3. Users across roles
        # Super Admin
        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={
                'email': "admin@edusphere.pro",
                'first_name': "Vikram",
                'last_name': "Deshmukh",
                'role': User.Roles.SUPER_ADMIN,
                'is_staff': True,
                'is_superuser': True,
                'is_active': True
            }
        )
        if created:
            admin_user.set_password("admin123")
            admin_user.save()
            UserProfile.objects.create(user=admin_user, city="Pune", state="Maharashtra")

        # Teacher
        teacher_user, created = User.objects.get_or_create(
            username="teacher",
            defaults={
                'email': "prof.sharma@edusphere.pro",
                'first_name': "Dr. Rajesh",
                'last_name': "Sharma",
                'role': User.Roles.TEACHER,
                'is_staff': True,
                'is_active': True
            }
        )
        if created:
            teacher_user.set_password("teacher123")
            teacher_user.save()
            UserProfile.objects.create(user=teacher_user, city="Pune", state="Maharashtra")
            TeacherProfile.objects.create(
                user=teacher_user,
                employee_id="EMP-TCH-001",
                qualification="Ph.D. in Computer Science",
                specialization="Cloud Systems & Full-Stack Architectures",
                years_of_experience=12
            )

        # Student
        student_user, created = User.objects.get_or_create(
            username="student",
            defaults={
                'email': "student.ananya@edusphere.pro",
                'first_name': "Ananya",
                'last_name': "Patil",
                'role': User.Roles.STUDENT,
                'is_active': True
            }
        )
        if created:
            student_user.set_password("student123")
            student_user.save()
            UserProfile.objects.create(user=student_user, city="Pune", state="Maharashtra")
            StudentProfile.objects.create(
                user=student_user,
                roll_number="STU-2026-0042",
                registration_number="REG-EDUSPHERE-0042",
                academic_level="Post-Graduate Diploma"
            )

        # Parent
        parent_user, created = User.objects.get_or_create(
            username="parent",
            defaults={
                'email': "parent.patil@example.com",
                'first_name': "Suresh",
                'last_name': "Patil",
                'role': User.Roles.PARENT,
                'is_active': True
            }
        )
        if created:
            parent_user.set_password("parent123")
            parent_user.save()
            UserProfile.objects.create(user=parent_user, city="Pune", state="Maharashtra")
            ParentProfile.objects.create(user=parent_user, relationship="Father")
            # Link to student
            student_user.student_profile.parent_user = parent_user
            student_user.student_profile.save()

        # 4. Course Categories
        cat_cs, _ = CourseCategory.objects.get_or_create(name="Computer Science & AI", slug="cs-ai", defaults={'icon': 'bi-cpu'})
        cat_web, _ = CourseCategory.objects.get_or_create(name="Full-Stack Web Development", slug="web-dev", defaults={'icon': 'bi-code-slash'})
        cat_cloud, _ = CourseCategory.objects.get_or_create(name="Cloud Computing & DevOps", slug="cloud-devops", defaults={'icon': 'bi-cloud-check'})

        # 5. Courses
        course1, _ = Course.objects.get_or_create(
            slug="mastering-full-stack-django-enterprise",
            defaults={
                'title': "Mastering Full-Stack Django & Modern Web Apps",
                'category': cat_web,
                'instructor': teacher_user,
                'institute': inst,
                'branch': branch1,
                'short_description': "Build complete production-grade enterprise platforms with Python, Django 5, Bootstrap 5, and Razorpay.",
                'description': """This comprehensive master program takes you from fundamental concepts to enterprise architectures.
Topics covered include role-based authentication, modular apps, Razorpay payment verification, ReportLab PDF generation, live Jitsi classroom streaming, and PostgreSQL deployment.""",
                'delivery_mode': Course.DeliveryMode.HYBRID,
                'level': Course.Level.ADVANCED,
                'language': Course.Language.ENGLISH,
                'price': Decimal('4999.00'),
                'discounted_price': Decimal('2999.00'),
                'duration_hours': 40,
                'is_published': True,
                'is_featured': True,
                'is_approved': True,
                'learning_outcomes': """Architect scalable Django applications\nIntegrate Razorpay payment gateway securely\nImplement live video classrooms and online exams\nGenerate automated PDF certificates with QR codes"""
            }
        )

        course2, _ = Course.objects.get_or_create(
            slug="data-science-machine-learning-python",
            defaults={
                'title': "Data Science & Applied Machine Learning with Python",
                'category': cat_cs,
                'instructor': teacher_user,
                'institute': inst,
                'short_description': "Hands-on data analysis, predictive modeling, statistics, and neural networks with Scikit-learn.",
                'description': "Learn data science end to end. Master Pandas, NumPy, statistical modeling, classification, regression, and model deployment.",
                'delivery_mode': Course.DeliveryMode.ONLINE,
                'level': Course.Level.BEGINNER,
                'language': Course.Language.ENGLISH,
                'price': Decimal('3499.00'),
                'discounted_price': Decimal('1999.00'),
                'duration_hours': 30,
                'is_published': True,
                'is_featured': True,
                'is_approved': True,
                'learning_outcomes': "Data cleaning and visualization\nPredictive machine learning algorithms\nModel deployment as REST APIs"
            }
        )

        course3, _ = Course.objects.get_or_create(
            slug="offline-cloud-devops-mastery",
            defaults={
                'title': "Offline Cloud DevOps & Docker Kubernetes Masterclass",
                'category': cat_cloud,
                'instructor': teacher_user,
                'institute': inst,
                'branch': branch1,
                'short_description': "In-person hands-on laboratory training on AWS, Docker, Kubernetes clustering, and CI/CD pipelines.",
                'description': "Physical classroom cohort conducted at our Pune Main Campus lab with dedicated server hardware.",
                'delivery_mode': Course.DeliveryMode.OFFLINE,
                'level': Course.Level.INTERMEDIATE,
                'language': Course.Language.ENGLISH,
                'price': Decimal('8999.00'),
                'discounted_price': Decimal('6499.00'),
                'duration_hours': 50,
                'is_published': True,
                'is_featured': True,
                'is_approved': True
            }
        )

        # 6. Course Sections & Lessons for Course 1
        sec1, _ = CourseSection.objects.get_or_create(course=course1, title="Module 1: Enterprise Architecture & Settings", order=1)
        Lesson.objects.get_or_create(
            section=sec1,
            title="1.1 Multi-App Modular Organization & Configuration",
            defaults={
                'order': 1,
                'lesson_type': Lesson.LessonType.VIDEO,
                'video_url': "/streaming/sample-lecture/",
                'duration_minutes': 25,
                'is_preview_allowed': True,
                'content': "In this opening lecture, we inspect the best practices for dividing huge monoliths into domain-driven modular Django apps."
            }
        )
        Lesson.objects.get_or_create(
            section=sec1,
            title="1.2 Role-Based Access Control and Permissions",
            defaults={
                'order': 2,
                'lesson_type': Lesson.LessonType.VIDEO,
                'video_url': "/streaming/sample-lecture/",
                'duration_minutes': 30,
                'is_preview_allowed': False,
                'content': "Detailed explanation of AbstractUser extensions, role decorators, and object-level authorization."
            }
        )

        sec2, _ = CourseSection.objects.get_or_create(course=course1, title="Module 2: Razorpay Payments & Live Classrooms", order=2)
        Lesson.objects.get_or_create(
            section=sec2,
            title="2.1 Razorpay Order Creation and Server Signature Verification",
            defaults={
                'order': 1,
                'lesson_type': Lesson.LessonType.VIDEO,
                'video_url': "/streaming/sample-lecture/",
                'duration_minutes': 35,
                'is_preview_allowed': False,
                'content': "Step-by-step walkthrough of creating payment orders, passing keys to frontend checkout, and verifying signatures server-side."
            }
        )
        Lesson.objects.get_or_create(
            section=sec2,
            title="2.2 Jitsi Meet WebRTC Video Integration",
            defaults={
                'order': 2,
                'lesson_type': Lesson.LessonType.VIDEO,
                'video_url': "/streaming/sample-lecture/",
                'duration_minutes': 20,
                'is_preview_allowed': False,
                'content': "Integrating the Jitsi Meet external API with camera, mic, screen sharing, and automatic attendance."
            }
        )

        # 7. Batches
        batch1, _ = Batch.objects.get_or_create(
            code="FS-2026-B1",
            defaults={
                'name': "Full-Stack Enterprise Morning Batch",
                'course': course1,
                'branch': branch1,
                'classroom': room1,
                'academic_year': acad_year,
                'mode': Batch.Mode.HYBRID,
                'status': Batch.Status.ONGOING,
                'start_date': timezone.now().date(),
                'end_date': timezone.now().date() + timezone.timedelta(days=90),
                'schedule_description': "Mon-Wed-Fri, 09:30 AM - 11:30 AM",
                'max_capacity': 50
            }
        )
        BatchStudent.objects.get_or_create(batch=batch1, student=student_user, defaults={'roll_number': 'STU-0042'})
        BatchTeacher.objects.get_or_create(batch=batch1, teacher=teacher_user, defaults={'is_primary': True})

        # 8. Enrollments & Progress for Student
        enr1, _ = Enrollment.objects.get_or_create(
            user=student_user,
            course=course1,
            defaults={
                'batch': batch1,
                'status': Enrollment.Status.ACTIVE,
                'completion_percentage': 50
            }
        )
        # Mark first lesson completed
        l1 = Lesson.objects.filter(section__course=course1).first()
        if l1:
            LearningProgress.objects.get_or_create(
                enrollment=enr1,
                lesson=l1,
                defaults={'is_completed': True, 'completed_at': timezone.now()}
            )

        # 9. Live Classes
        live_class, _ = LiveClass.objects.get_or_create(
            room_name="edusphere-mastery-live-2026",
            defaults={
                'title': "Live Interactive Masterclass: Production System Architecture",
                'course': course1,
                'batch': batch1,
                'instructor': teacher_user,
                'scheduled_at': timezone.now() + timezone.timedelta(hours=2),
                'duration_minutes': 60,
                'status': LiveClass.Status.SCHEDULED,
                'agenda': "High concurrency architecture, database transactions, and live Q&A session."
            }
        )

        LectureRecording.objects.get_or_create(
            course=course1,
            title="Recorded Masterclass: Clean Code and Design Patterns in Python",
            defaults={
                'batch': batch1,
                'duration_minutes': 48,
                'video_url': "/streaming/sample-lecture/",
                'views_count': 142
            }
        )

        # 10. Study Materials
        mat_cat, _ = MaterialCategory.objects.get_or_create(name="Lecture Notes & Slides", slug="lecture-notes")
        StudyMaterial.objects.get_or_create(
            title="Django 5 Architecture Cheat Sheet & Reference Guide",
            course=course1,
            defaults={
                'category': mat_cat,
                'file_type': StudyMaterial.FileType.PDF,
                'description': "Summary of models, querysets, transactions, and security best practices.",
                'uploaded_by': teacher_user,
                'is_approved': True
            }
        )

        # 11. Examinations & Question Bank
        subj, _ = Subject.objects.get_or_create(name="Web Technologies", code="CS-WEB-401")
        qbank, _ = QuestionBank.objects.get_or_create(title="Django & Backend Architecture Bank", subject=subj, defaults={'created_by': teacher_user})

        # Questions
        q1, _ = Question.objects.get_or_create(
            question_bank=qbank,
            subject=subj,
            question_text="Which Django setting specifies the custom user authentication model?",
            defaults={
                'question_type': Question.QuestionType.MCQ_SINGLE,
                'marks': Decimal('2.00'),
                'difficulty': Question.Difficulty.EASY,
                'explanation': "AUTH_USER_MODEL is configured in settings.py to reference 'app_name.CustomUser'."
            }
        )
        QuestionOption.objects.get_or_create(question=q1, option_text="AUTH_USER_MODEL", defaults={'is_correct': True, 'order': 1})
        QuestionOption.objects.get_or_create(question=q1, option_text="CUSTOM_USER_CLASS", defaults={'is_correct': False, 'order': 2})
        QuestionOption.objects.get_or_create(question=q1, option_text="USER_MODEL_DEFAULT", defaults={'is_correct': False, 'order': 3})
        QuestionOption.objects.get_or_create(question=q1, option_text="DJANGO_AUTH_USER", defaults={'is_correct': False, 'order': 4})

        q2, _ = Question.objects.get_or_create(
            question_bank=qbank,
            subject=subj,
            question_text="In production, payment verification should rely solely on frontend callbacks from the browser.",
            defaults={
                'question_type': Question.QuestionType.TRUE_FALSE,
                'marks': Decimal('2.00'),
                'difficulty': Question.Difficulty.EASY,
                'explanation': "False. Frontend callbacks can be spoofed; payment signatures must always be verified server-side."
            }
        )
        QuestionOption.objects.get_or_create(question=q2, option_text="True", defaults={'is_correct': False, 'order': 1})
        QuestionOption.objects.get_or_create(question=q2, option_text="False", defaults={'is_correct': True, 'order': 2})

        q3, _ = Question.objects.get_or_create(
            question_bank=qbank,
            subject=subj,
            question_text="Name the Python library used for server-side generation of accredited PDF certificates in EduSphere.",
            defaults={
                'question_type': Question.QuestionType.FILL_BLANKS,
                'marks': Decimal('2.00'),
                'correct_text_answer': "ReportLab",
                'explanation': "ReportLab is the industry standard Python library for PDF generation."
            }
        )

        exam1, _ = Examination.objects.get_or_create(
            title="Mid-Term Certification Examination: Enterprise Python & Web Development",
            course=course1,
            defaults={
                'subject': subj,
                'exam_type': Examination.ExamType.ONLINE,
                'total_marks': Decimal('6.00'),
                'passing_marks': Decimal('4.00'),
                'duration_minutes': 30,
                'start_time': timezone.now() - timezone.timedelta(days=1),
                'end_time': timezone.now() + timezone.timedelta(days=30),
                'instructions': "Answer all questions. Browser tab switches will be recorded.",
                'is_published': True,
                'is_result_published': True,
                'created_by': teacher_user
            }
        )
        ExamQuestion.objects.get_or_create(examination=exam1, question=q1, defaults={'order': 1})
        ExamQuestion.objects.get_or_create(examination=exam1, question=q2, defaults={'order': 2})
        ExamQuestion.objects.get_or_create(examination=exam1, question=q3, defaults={'order': 3})

        # Past attempt for student
        att1, att_created = ExamAttempt.objects.get_or_create(
            examination=exam1,
            student=student_user,
            attempt_number=1,
            defaults={
                'status': ExamAttempt.Status.EVALUATED,
                'total_score': Decimal('6.00'),
                'percentage': Decimal('100.00'),
                'is_passed': True,
                'submitted_at': timezone.now() - timezone.timedelta(days=2)
            }
        )

        # 12. Assignments
        asgn, _ = Assignment.objects.get_or_create(
            title="Practical Project: Implement Razorpay Checkout Flow",
            course=course1,
            defaults={
                'instructor': teacher_user,
                'max_marks': Decimal('50.00'),
                'passing_marks': Decimal('25.00'),
                'due_date': timezone.now() + timezone.timedelta(days=7),
                'instructions': "Create a working test order endpoint, verify the signature, and output an invoice receipt."
            }
        )

        # 13. Digital Library & Books
        bcat, _ = BookCategory.objects.get_or_create(name="Technical Textbooks", slug="tech-textbooks")
        Book.objects.get_or_create(
            title="Enterprise Architecture Patterns in Python",
            slug="enterprise-architecture-patterns-python",
            defaults={
                'author': "Harry Percival & Bob Gregory",
                'publisher': "O'Reilly Media",
                'category': bcat,
                'book_type': Book.BookType.BOTH,
                'price': Decimal('850.00'),
                'stock_quantity': 25,
                'pages': 312,
                'is_for_sale': True,
                'is_featured': True,
                'description': "Managing complexity with DDD, microservices, repository patterns, and event-driven systems."
            }
        )
        Book.objects.get_or_create(
            title="High Performance Django: Scaling to Millions of Users",
            slug="high-performance-django",
            defaults={
                'author': "Peter Baumgartner & Yann Malet",
                'category': bcat,
                'book_type': Book.BookType.PHYSICAL,
                'price': Decimal('650.00'),
                'stock_quantity': 18,
                'pages': 240,
                'is_for_sale': True,
                'is_featured': True,
                'description': "Practical tuning guide for caching, database indexes, connection pooling, and Gunicorn workers."
            }
        )

        # 14. Payment & Invoice
        pay_order, _ = PaymentOrder.objects.get_or_create(
            order_id="EDU-20260401-DEMO001",
            defaults={
                'razorpay_order_id': "order_demo_rzp_12345",
                'razorpay_payment_id': "pay_demo_success_9988",
                'razorpay_signature': "sig_verified_demo_token",
                'user': student_user,
                'purpose': PaymentOrder.Purpose.COURSE_PURCHASE,
                'course': course1,
                'amount': Decimal('2999.00'),
                'status': PaymentOrder.Status.SUCCESS
            }
        )
        Invoice.objects.get_or_create(
            payment=pay_order,
            defaults={
                'invoice_number': "INV-2026-0042",
                'user': student_user,
                'subtotal': Decimal('2541.53'),
                'tax_percent': Decimal('18.00'),
                'tax_amount': Decimal('457.47'),
                'total_amount': Decimal('2999.00')
            }
        )

        # 15. Attendance Records
        AttendanceRecord.objects.get_or_create(
            user=student_user,
            date=timezone.now().date(),
            batch=batch1,
            defaults={
                'mode': AttendanceRecord.Mode.OFFLINE,
                'status': AttendanceRecord.Status.PRESENT,
                'verification_method': AttendanceRecord.VerificationMethod.QR_CODE,
                'check_in_time': timezone.now().time(),
                'marked_by': teacher_user
            }
        )

        # 16. Certificate Template & Sample Certificate
        cert_tpl, _ = CertificateTemplate.objects.get_or_create(
            title="Global Course Completion Certificate Template",
            template_type=CertificateTemplate.TemplateType.COURSE_COMPLETION
        )
        cert = CertificateService.issue_course_certificate(
            student=student_user,
            course=course1,
            issued_by=teacher_user,
            grade="A+ Outstanding"
        )

        # 17. Notifications
        Notification.objects.get_or_create(
            user=student_user,
            title="Welcome to EduSphere LMS Pro!",
            defaults={
                'message': "Your student profile is active. Check out your enrolled courses and live lectures schedule.",
                'notification_type': Notification.NotificationType.SUCCESS,
                'link_url': "/student/dashboard/"
            }
        )

        self.stdout.write(self.style.SUCCESS("EduSphere LMS Pro database successfully populated with rich enterprise data!"))
