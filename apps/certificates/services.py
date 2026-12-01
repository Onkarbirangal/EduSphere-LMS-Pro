import os
import io
import uuid
import qrcode
from PIL import Image
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

from apps.certificates.models import Certificate, CertificateTemplate
from apps.enrollments.models import Enrollment, LearningProgress
from apps.courses.models import Course, Lesson

class CertificateService:
    @classmethod
    def can_issue_certificate(cls, student, course):
        """
        Validates whether student completed all published lessons in course.
        """
        total_lessons = Lesson.objects.filter(section__course=course, is_published=True).count()
        if total_lessons == 0:
            return False, "Course has no lessons."

        enrollment = Enrollment.objects.filter(user=student, course=course).first()
        if not enrollment:
            return False, "Student is not enrolled in this course."

        completed_lessons = LearningProgress.objects.filter(
            enrollment=enrollment,
            is_completed=True
        ).count()

        if completed_lessons < total_lessons:
            percentage = int((completed_lessons / total_lessons) * 100)
            return False, f"Course is only {percentage}% complete. Complete all lessons to unlock certificate."

        return True, "Eligible for certificate"

    @classmethod
    def issue_course_certificate(cls, student, course, issued_by=None, grade="A+ Distinction"):
        """
        Creates and generates a full PDF certificate with QR code verification.
        """
        existing = Certificate.objects.filter(student=student, course=course).first()
        if existing:
            return existing

        cert_number = f"CERT-EDU-{timezone.now().strftime('%Y')}-{uuid.uuid4().hex[:8].upper()}"
        template = CertificateTemplate.objects.filter(template_type=CertificateTemplate.TemplateType.COURSE_COMPLETION, is_active=True).first()

        cert = Certificate.objects.create(
            certificate_number=cert_number,
            student=student,
            course=course,
            template=template,
            title=f"Certificate of Completion - {course.title}",
            grade=grade,
            issued_by=issued_by or student,
            is_valid=True
        )

        # 1. Generate QR Code
        verify_url = f"https://edusphere.pro/certificates/verify/{cert.verification_uuid}/"
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=6,
            border=2,
        )
        qr.add_data(verify_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#1E3A8A", back_color="white")
        
        qr_io = io.BytesIO()
        img.save(qr_io, format='PNG')
        cert.qr_code_image.save(f"qr_{cert.verification_uuid}.png", ContentFile(qr_io.getvalue()), save=False)

        # 2. Generate ReportLab PDF
        pdf_io = io.BytesIO()
        cls._generate_pdf(pdf_io, cert, student, course, verify_url, qr_io.getvalue())
        cert.pdf_file.save(f"certificate_{cert.certificate_number}.pdf", ContentFile(pdf_io.getvalue()), save=True)

        return cert

    @staticmethod
    def _generate_pdf(buffer, cert, student, course, verify_url, qr_bytes):
        c = canvas.Canvas(buffer, pagesize=landscape(letter))
        width, height = landscape(letter)

        # Outer Border
        c.setStrokeColor(colors.HexColor('#1E3A8A'))
        c.setLineWidth(6)
        c.rect(20, 20, width - 40, height - 40)

        # Inner Gold Border
        c.setStrokeColor(colors.HexColor('#D97706'))
        c.setLineWidth(2)
        c.rect(28, 28, width - 56, height - 56)

        # Background decorative header tint
        c.setFillColor(colors.HexColor('#F8FAFC'))
        c.rect(30, height - 120, width - 60, 90, stroke=0, fill=1)

        # Institute / Platform Branding
        c.setFillColor(colors.HexColor('#1E3A8A'))
        c.setFont("Helvetica-Bold", 26)
        c.drawCentredString(width / 2, height - 70, "EDUSPHERE LMS PRO")

        c.setFillColor(colors.HexColor('#64748B'))
        c.setFont("Helvetica", 11)
        c.drawCentredString(width / 2, height - 90, "GLOBAL ACCREDITED LEARNING MANAGEMENT SYSTEM")

        # Title
        c.setFillColor(colors.HexColor('#D97706'))
        c.setFont("Helvetica-Bold", 22)
        c.drawCentredString(width / 2, height - 150, "CERTIFICATE OF COMPLETION")

        c.setFillColor(colors.HexColor('#475569'))
        c.setFont("Helvetica", 13)
        c.drawCentredString(width / 2, height - 180, "This is to officially certify that")

        # Student Name
        student_name = student.get_full_name() or student.username
        c.setFillColor(colors.HexColor('#0F172A'))
        c.setFont("Helvetica-Bold", 24)
        c.drawCentredString(width / 2, height - 220, student_name.upper())

        # Divider line under student name
        c.setStrokeColor(colors.HexColor('#CBD5E1'))
        c.setLineWidth(1)
        c.line(width / 2 - 200, height - 230, width / 2 + 200, height - 230)

        # Course details
        c.setFillColor(colors.HexColor('#475569'))
        c.setFont("Helvetica", 13)
        c.drawCentredString(width / 2, height - 260, "has successfully fulfilled all curriculum requirements, practical exercises and examinations for")

        c.setFillColor(colors.HexColor('#1E3A8A'))
        c.setFont("Helvetica-Bold", 18)
        c.drawCentredString(width / 2, height - 290, f'"{course.title}"')

        c.setFillColor(colors.HexColor('#059669'))
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(width / 2, height - 315, f"Graduated with Grade: {cert.grade}")

        # Metadata footer (Certificate ID, Date)
        c.setFillColor(colors.HexColor('#64748B'))
        c.setFont("Helvetica", 10)
        c.drawString(50, 70, f"Certificate ID: {cert.certificate_number}")
        c.drawString(50, 55, f"Issued Date: {cert.issue_date.strftime('%B %d, %Y')}")
        c.drawString(50, 40, f"Verification UUID: {cert.verification_uuid}")

        # Signatures
        c.line(width - 250, 80, width - 60, 80)
        c.setFillColor(colors.HexColor('#0F172A'))
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(width - 155, 65, "Academic Council Director")
        c.setFont("Helvetica", 9)
        c.drawCentredString(width - 155, 50, "EduSphere Global Education Board")

        # Draw QR Code if available
        try:
            from reportlab.lib.utils import ImageReader
            qr_img = ImageReader(io.BytesIO(qr_bytes))
            c.drawImage(qr_img, width / 2 - 35, 45, width=70, height=70)
            c.setFont("Helvetica", 7)
            c.drawCentredString(width / 2, 38, "Scan QR to Verify")
        except Exception:
            pass

        c.showPage()
        c.save()
