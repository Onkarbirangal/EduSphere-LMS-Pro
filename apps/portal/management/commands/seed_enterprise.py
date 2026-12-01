from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal

from apps.accounts.models import User, ParentStudentRelationship, StudentAdmission, StudentProfile
from apps.institutes.models import Institute, TenantConfiguration, InstituteSubscription
from apps.courses.models import Course, LearningPath, LearningPathItem, CourseBundle
from apps.hr.models import Department, Designation, StaffProfile, TeacherPayroll
from apps.placement.models import PlacementCompany, JobListing
from apps.gamification.models import Badge, WeeklyChallenge, GamificationRule
from apps.automation.models import AutomationRule
from apps.communication.models import FAQItem, KnowledgeBaseArticle
from apps.ai_assistant.models import AIProviderConfig


class Command(BaseCommand):
    help = 'Seeds EduSphere LMS Pro Ultimate Enterprise Edition data idempotently.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding Ultimate Enterprise Edition modules...")
        today = timezone.now().date()

        inst = Institute.objects.first()
        if not inst:
            inst = Institute.objects.create(
                name="EduSphere Global Academy",
                code="EDU-GLOBAL",
                slug="edusphere-global",
                email="contact@edusphere.pro",
                phone="+91-9876543210",
                address="Pune Tech Park, Maharashtra"
            )

        TenantConfiguration.objects.get_or_create(
            institute=inst,
            defaults={
                'primary_color': '#2563eb',
                'tagline': 'AI-Powered Enterprise Institute',
                'gstin': '27AABCE9988F1Z5',
                'ai_enabled': True,
                'default_language': 'en'
            }
        )
        InstituteSubscription.objects.get_or_create(
            institute=inst,
            defaults={
                'plan_tier': InstituteSubscription.PlanTier.ENTERPRISE,
                'billing_cycle': InstituteSubscription.BillingCycle.ANNUAL,
                'status': InstituteSubscription.Status.ACTIVE,
                'price_amount': Decimal('14999.00'),
                'start_date': today,
                'end_date': today + timedelta(days=365),
                'max_users': 10000,
                'max_courses': 1000,
                'max_branches': 100
            }
        )

        # Link existing demo users to institute
        User.objects.filter(institute__isnull=True).update(institute=inst)

        # Link parent -> student explicitly
        parent = User.objects.filter(username='parent').first()
        student = User.objects.filter(username='student').first()
        if parent and student:
            ParentStudentRelationship.objects.get_or_create(
                parent=parent, student=student,
                defaults={'relationship_type': 'GUARDIAN', 'is_primary': True, 'is_verified': True}
            )

        # Create additional enterprise staff accounts
        staff_specs = [
            ('hr_manager', 'hr@edusphere.pro', 'Meera', 'Joshi', User.Roles.HR_MANAGER, 'hr123'),
            ('placement', 'placement@edusphere.pro', 'Rohan', 'Deshmukh', User.Roles.PLACEMENT_OFFICER, 'place123'),
            ('accountant', 'finance@edusphere.pro', 'Vikram', 'Kulkarni', User.Roles.ACCOUNTANT, 'acc123'),
        ]
        for uname, email, fn, ln, role, pwd in staff_specs:
            u, created = User.objects.get_or_create(
                username=uname,
                defaults={'email': email, 'first_name': fn, 'last_name': ln, 'role': role, 'institute': inst, 'is_verified': True}
            )
            if created:
                u.set_password(pwd)
                u.save()

        # AI Provider Default Config
        AIProviderConfig.objects.get_or_create(institute__isnull=True, defaults={'model_name': 'gpt-4o-mini', 'daily_user_quota': 30})

        # Gamification Badges & Challenges
        badges = [
            ('fast-starter', 'Fast Starter', 'Earned first 50 XP points on EduSphere', 'bi-lightning-fill', 'BRONZE', 50),
            ('consistent-scholar', 'Consistent Scholar', 'Reached 250 XP learning milestone', 'bi-award-fill', 'SILVER', 250),
            ('grandmaster-ai', 'Enterprise Grandmaster', 'Achieved 1000 XP mastery', 'bi-trophy-fill', 'GOLD', 1000),
        ]
        for slug, name, desc, icon, tier, pts in badges:
            Badge.objects.get_or_create(slug=slug, defaults={'name': name, 'description': desc, 'icon_class': icon, 'tier': tier, 'points_threshold': pts})

        WeeklyChallenge.objects.get_or_create(
            title="7-Day AI & Coding Sprint",
            defaults={'institute': inst, 'description': 'Complete 3 lessons and 1 practice quiz this week', 'target_count': 4, 'reward_points': 150, 'start_date': today, 'end_date': today + timedelta(days=7)}
        )
        GamificationRule.objects.get_or_create(action_key='LESSON_COMPLETE', defaults={'title': 'Lesson Completion Bonus', 'points_awarded': 25})

        # HR Departments & Payroll
        dept, _ = Department.objects.get_or_create(institute=inst, code='CSE-ENG', defaults={'name': 'Computer Science & AI Faculty'})
        desig, _ = Designation.objects.get_or_create(institute=inst, title='Senior Lecturer')
        teacher = User.objects.filter(username='teacher').first()
        if teacher:
            StaffProfile.objects.get_or_create(user=teacher, defaults={'institute': inst, 'department': dept, 'designation': desig, 'employee_code': 'EMP-TCH-01', 'base_salary': Decimal('65000.00')})
            TeacherPayroll.objects.get_or_create(
                employee=teacher, month=today.month, year=today.year,
                defaults={'institute': inst, 'basic_pay': Decimal('65000.00'), 'allowances': Decimal('8000.00'), 'incentives': Decimal('5000.00'), 'deductions': Decimal('2500.00'), 'status': TeacherPayroll.Status.PAID, 'paid_on': today, 'transaction_ref': 'SAL-DEMO-2026'}
            )

        # Placement Companies & Jobs
        comp, _ = PlacementCompany.objects.get_or_create(name="Sahyadri Cloud & AI Labs", defaults={'institute': inst, 'industry': 'Enterprise SaaS & AI', 'city': 'Pune', 'is_verified_partner': True})
        JobListing.objects.get_or_create(
            company=comp, title="Junior Python / Django Backend Engineer",
            defaults={'institute': inst, 'package_ctc': '₹7.5 - 10.0 LPA', 'skills_required': 'Python 3.12, Django, PostgreSQL, REST APIs', 'application_deadline': today + timedelta(days=30), 'posted_by': teacher}
        )

        # Automation Rules
        AutomationRule.objects.get_or_create(
            name="Welcome Onboarding Notification",
            trigger_event=AutomationRule.TriggerEvent.STUDENT_REGISTERED,
            defaults={'action_type': AutomationRule.ActionType.SEND_NOTIFICATION, 'action_config': {'title': 'Welcome to EduSphere Enterprise!', 'message': 'Explore your AI Tutor, Calendar & Enrolled Courses.'}}
        )

        # FAQ & Knowledge Base
        FAQItem.objects.get_or_create(question="How does AI Tutor support English & Marathi?", defaults={'answer': 'Select English or Marathi inside the AI Smart Hub before sending your prompt.'})
        KnowledgeBaseArticle.objects.get_or_create(slug='getting-started-enterprise', defaults={'title': 'Getting Started with EduSphere Enterprise Edition', 'content': 'Use the topbar switcher for Dark/Light theme and English/Marathi UI.'})

        # 2027 Ultimate ERP Modules Seeding
        from apps.admissions.models import Inquiry
        from apps.transport.models import Driver, Vehicle, TransportRoute, TransportStop
        from apps.hostel.models import HostelBuilding, HostelRoom
        from apps.alumni.models import AlumniProfile, AlumniReferral
        from apps.events.models import CampusEvent
        from apps.inventory.models import AssetCategory, CampusAsset
        from apps.examinations.models import ExamHall

        first_course = Course.objects.first()
        Inquiry.objects.get_or_create(
            email="aarav.prospect@example.com",
            defaults={'institute': inst, 'full_name': 'Aarav Shinde', 'phone': '+91-9822011223', 'interested_course': first_course, 'stage': Inquiry.PipelineStage.INTERESTED}
        )
        drv, _ = Driver.objects.get_or_create(license_number="MH12-DRV-2026", defaults={'institute': inst, 'full_name': 'Suresh Pawar', 'phone': '9822001122', 'license_expiry': today + timedelta(days=730), 'tracking_consent_signed': True})
        veh, _ = Vehicle.objects.get_or_create(registration_number="MH12-ED-4040", defaults={'institute': inst, 'vehicle_model': 'Tata Starbus 40-Seater', 'capacity': 40, 'driver': drv, 'insurance_expiry': today + timedelta(days=300)})
        rt, _ = TransportRoute.objects.get_or_create(code="RT-PUNE-01", defaults={'institute': inst, 'name': 'Hinjewadi - EduSphere Campus Express', 'vehicle': veh, 'monthly_fee': Decimal('1800.00')})
        TransportStop.objects.get_or_create(route=rt, sequence_order=1, defaults={'stop_name': 'Wakad Chowk', 'pickup_time': '07:45', 'drop_time': '16:45'})

        hb, _ = HostelBuilding.objects.get_or_create(name="Sahyadri Residency", defaults={'institute': inst, 'gender_policy': 'CO_ED', 'total_floors': 4})
        HostelRoom.objects.get_or_create(building=hb, room_number="204", defaults={'floor_number': 2, 'bed_capacity': 2, 'monthly_rent': Decimal('5500.00'), 'has_ac': True})

        if teacher:
            ap, _ = AlumniProfile.objects.get_or_create(user=teacher, defaults={'institute': inst, 'graduation_year': 2022, 'program_completed': 'M.Tech AI Systems', 'current_company': 'EduSphere Engineering', 'job_title': 'Lead Architect'})
            AlumniReferral.objects.get_or_create(alumni=ap, role_title="Backend Django Intern", defaults={'company_name': 'CloudScale India', 'description': '6-month paid internship with PPO.', 'application_link_or_email': 'careers@cloudscale.example.com'})

        CampusEvent.objects.get_or_create(
            title="National AI & Full-Stack Hackathon 2027",
            defaults={'institute': inst, 'category': CampusEvent.EventCategory.COMPETITION, 'speaker_name': 'Dr. Ananya Rao', 'description': '24-hour coding & AI innovation sprint.', 'start_datetime': timezone.now() + timedelta(days=10), 'end_datetime': timezone.now() + timedelta(days=11), 'venue_or_link': 'Main Auditorium / Hybrid'}
        )

        acat, _ = AssetCategory.objects.get_or_create(name="Computer Lab Workstations")
        CampusAsset.objects.get_or_create(asset_tag="LAB-WS-001", defaults={'institute': inst, 'category': acat, 'name': 'Workstation i7 32GB RAM', 'quantity': 25, 'purchase_cost': Decimal('75000.00')})
        ExamHall.objects.get_or_create(name="Turing Examination Hall A", defaults={'building': 'Academic Block 1', 'capacity': 80})

        self.stdout.write(self.style.SUCCESS("Ultimate Enterprise Edition seeded successfully!"))
