from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.accounts.models import User
from apps.institutes.models import Institute, TenantConfiguration
from apps.communication.models import HelpTutorial
from apps.streaming.models import VideoAsset
from apps.campus_ops.models import (
    PTMAvailability, ScholarshipScheme, Laboratory, LabEquipment, LabSchedule
)
from apps.courses.models import Course


class Command(BaseCommand):
    help = 'Seeds sample Campus Ops ERP records (PTM, Scholarships, Labs, Tutorials)'

    def handle(self, *args, **options):
        inst = Institute.objects.first()
        if inst:
            TenantConfiguration.objects.get_or_create(institute=inst)
        teacher = User.objects.filter(role=User.Roles.TEACHER).first()

        if teacher and not PTMAvailability.objects.exists():
            PTMAvailability.objects.create(
                institute=inst,
                teacher=teacher,
                meeting_date=timezone.localdate() + timezone.timedelta(days=2),
                start_time='16:00',
                end_time='16:30',
                mode='NATIVE_LIVE',
                location_or_room='EduSphere Live Room'
            )

        if not ScholarshipScheme.objects.exists():
            ScholarshipScheme.objects.create(
                institute=inst,
                name='Merit & Innovation Scholarship',
                code='EDUMERIT2027',
                description='Tuition fee concession for high-attendance and merit students.',
                concession_percent=30,
                max_award_amount=15000,
                min_attendance_pct=75,
                min_exam_pct=65,
                max_family_income=800000,
            )

        if not Laboratory.objects.exists():
            lab = Laboratory.objects.create(
                institute=inst,
                name='AI & Cloud Computing Laboratory',
                code='LAB-AI-01',
                lab_type='Computer & AI Lab',
                capacity=40,
                in_charge=teacher,
            )
            LabEquipment.objects.create(laboratory=lab, name='Workstation Node', asset_tag='EQ-AI-001', quantity=40)
            course = Course.objects.first()
            if teacher:
                LabSchedule.objects.create(
                    laboratory=lab,
                    course=course,
                    instructor=teacher,
                    session_title='Neural Network Practical Lab 1',
                    scheduled_date=timezone.localdate() + timezone.timedelta(days=1),
                    start_time='11:00',
                    end_time='13:00',
                )

        if not HelpTutorial.objects.exists():
            asset = VideoAsset.objects.filter(status=VideoAsset.Status.READY).first()
            HelpTutorial.objects.create(
                title='Getting Started with Native Live Studio & Watch Hub',
                category='Live & Video',
                summary='Join interactive WebRTC classes and watch adaptive VOD lectures directly inside EduSphere.',
                video_asset=asset,
                order=1,
            )

        self.stdout.write(self.style.SUCCESS('Campus Ops ERP sample records seeded successfully!'))
