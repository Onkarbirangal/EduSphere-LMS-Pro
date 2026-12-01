import uuid
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from django.db.models import Q

from apps.accounts.models import User
from apps.courses.models import Course
from apps.institutes.models import Institute
from apps.campus_ops.models import (
    BlogPost, UniversityAffiliation, AcademicProgram, ResearchAndInternshipRecord,
    EmergencyContact, CounsellingAppointment, CampusIncidentReport, FacilityBooking
)


# ==========================================
# UNIVERSITY NEP / CBCS / ACCREDITATION / RESEARCH
# ==========================================
@login_required
def university_governance_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute or Institute.objects.first()
    is_admin = user.is_superadmin or user.role in [
        'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'PRINCIPAL', 'HOD', 'ACADEMIC_COORDINATOR'
    ]
    is_mentor_or_admin = is_admin or user.is_teacher_user

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_affiliation' and is_admin and inst:
            UniversityAffiliation.objects.create(
                institute=inst,
                university_name=request.POST.get('university_name'),
                affiliation_code=request.POST.get('affiliation_code', f"AFF-{uuid.uuid4().hex[:5].upper()}"),
                accreditation_body=request.POST.get('accreditation_body', 'NAAC'),
                accreditation_grade=request.POST.get('accreditation_grade', 'A+'),
                valid_until=request.POST.get('valid_until') or None,
                evidence_document=request.FILES.get('evidence_document'),
            )
            messages.success(request, "University affiliation & accreditation record saved.")
        elif action == 'add_program' and is_admin and inst:
            total_seats = int(request.POST.get('total_seats') or 120)
            AcademicProgram.objects.create(
                institute=inst,
                affiliation_id=request.POST.get('affiliation_id') or None,
                name=request.POST.get('name'),
                code=request.POST.get('code', f"PRG-{uuid.uuid4().hex[:4].upper()}"),
                degree_level=request.POST.get('degree_level', 'Undergraduate (UG)'),
                framework=request.POST.get('framework', AcademicProgram.Framework.NEP_2020),
                total_semesters=int(request.POST.get('total_semesters') or 8),
                total_credits=int(request.POST.get('total_credits') or 160),
                total_seats=total_seats,
                reserved_quotas_json={
                    'OPEN': int(total_seats * 0.5),
                    'OBC': int(total_seats * 0.27),
                    'SC_ST': int(total_seats * 0.15),
                    'EWS': total_seats - (int(total_seats * 0.5) + int(total_seats * 0.27) + int(total_seats * 0.15)),
                },
                syllabus_summary=request.POST.get('syllabus_summary', ''),
            )
            messages.success(request, "NEP/CBCS Academic Program published.")
        elif action == 'submit_research':
            ResearchAndInternshipRecord.objects.create(
                institute=inst,
                program_id=request.POST.get('program_id') or None,
                student=user,
                mentor_id=request.POST.get('mentor_id') or None,
                record_type=request.POST.get('record_type', ResearchAndInternshipRecord.RecordType.RESEARCH),
                title=request.POST.get('title'),
                organization_or_journal=request.POST.get('organization_or_journal', ''),
                credits_earned=Decimal(request.POST.get('credits_earned') or '4.0'),
            )
            messages.success(request, "Research / Internship / Viva record logged.")
        elif action == 'verify_research' and is_mentor_or_admin:
            rec = get_object_or_404(ResearchAndInternshipRecord, id=request.POST.get('rec_id'))
            rec.score_or_grade = request.POST.get('score_or_grade', 'A / Verified')
            rec.is_verified = True
            rec.save(update_fields=['score_or_grade', 'is_verified'])
            messages.success(request, f"Evaluated '{rec.title}'.")
        return redirect('university_governance')

    affiliations = UniversityAffiliation.objects.select_related('institute').all()[:20]
    programs = AcademicProgram.objects.select_related('institute', 'affiliation').all()[:30]
    if is_mentor_or_admin:
        research_records = ResearchAndInternshipRecord.objects.select_related('student', 'mentor', 'program').all()[:40]
    else:
        research_records = ResearchAndInternshipRecord.objects.filter(student=user).select_related('mentor', 'program')

    return render(request, 'campus_ops/university.html', {
        'active_menu': 'university_governance',
        'affiliations': affiliations,
        'programs': programs,
        'research_records': research_records,
        'mentors': User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.HOD, User.Roles.PRINCIPAL])[:40],
        'frameworks': AcademicProgram.Framework.choices,
        'record_types': ResearchAndInternshipRecord.RecordType.choices,
        'is_admin': is_admin,
        'is_mentor_or_admin': is_mentor_or_admin,
    })


# ==========================================
# HEALTH, SAFETY, COUNSELLING & WELFARE SERVICES
# ==========================================
@login_required
def health_safety_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    is_welfare_officer = user.is_superadmin or user.role in [
        'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'PRINCIPAL', 'SUPPORT_AGENT'
    ]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_emergency_contact' and is_welfare_officer:
            EmergencyContact.objects.create(
                institute=inst,
                service_name=request.POST.get('service_name'),
                phone=request.POST.get('phone'),
                location=request.POST.get('location', 'Campus Block A'),
                availability=request.POST.get('availability', '24x7'),
            )
            messages.success(request, "Emergency contact added.")
        elif action == 'book_counselling':
            CounsellingAppointment.objects.create(
                institute=inst,
                student=user,
                preferred_date=request.POST.get('preferred_date'),
                preferred_time=request.POST.get('preferred_time', '15:00'),
                support_topic=request.POST.get('support_topic', 'Academic & Wellness Support'),
                is_accessibility_request='is_accessibility_request' in request.POST,
            )
            messages.success(request, "Confidential counselling / welfare appointment requested.")
        elif action == 'update_counselling' and is_welfare_officer:
            appt = get_object_or_404(CounsellingAppointment, id=request.POST.get('appt_id'))
            appt.status = request.POST.get('status', CounsellingAppointment.Status.CONFIRMED)
            appt.counselor = user
            appt.confidential_notes = request.POST.get('confidential_notes', appt.confidential_notes)
            appt.save()
            messages.success(request, "Counselling session updated securely.")
        elif action == 'report_incident':
            rep = CampusIncidentReport.objects.create(
                institute=inst,
                incident_code=f"INC-{uuid.uuid4().hex[:6].upper()}",
                reported_by=user,
                incident_type=request.POST.get('incident_type', CampusIncidentReport.IncidentType.SAFETY),
                location=request.POST.get('location', 'Campus Grounds'),
                description=request.POST.get('description'),
                is_confidential='is_confidential' in request.POST,
            )
            messages.success(request, f"Incident {rep.incident_code} logged with restricted access.")
        elif action == 'resolve_incident' and is_welfare_officer:
            rep = get_object_or_404(CampusIncidentReport, id=request.POST.get('incident_id'))
            rep.status = request.POST.get('status', CampusIncidentReport.Status.RESOLVED)
            rep.assigned_officer = user
            rep.resolution_notes = request.POST.get('resolution_notes', '')
            rep.save()
            messages.success(request, f"Updated incident {rep.incident_code}.")
        return redirect('health_safety')

    contacts = EmergencyContact.objects.all()
    if is_welfare_officer:
        appointments = CounsellingAppointment.objects.select_related('student', 'counselor').all()[:30]
        incidents = CampusIncidentReport.objects.select_related('reported_by', 'assigned_officer').all()[:30]
    else:
        # Strict privacy: students/teachers only view their own counselling or incident records
        appointments = CounsellingAppointment.objects.filter(student=user).select_related('counselor')
        incidents = CampusIncidentReport.objects.filter(reported_by=user).select_related('assigned_officer')

    return render(request, 'campus_ops/health_safety.html', {
        'active_menu': 'health_safety',
        'contacts': contacts,
        'appointments': appointments,
        'incidents': incidents,
        'incident_types': CampusIncidentReport.IncidentType.choices,
        'is_welfare_officer': is_welfare_officer,
    })


# ==========================================
# SMART FACILITY / AUDITORIUM / SPORTS BOOKING
# ==========================================
@login_required
def facility_booking_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    can_book = user.is_authenticated

    if request.method == 'POST' and can_book:
        action = request.POST.get('action')
        if action == 'book_facility':
            fname = (request.POST.get('facility_name') or 'Main Auditorium').strip()
            b_date = request.POST.get('booking_date')
            s_time = request.POST.get('start_time')
            e_time = request.POST.get('end_time')
            overlap = FacilityBooking.objects.filter(
                facility_name__iexact=fname,
                booking_date=b_date,
                status=FacilityBooking.Status.APPROVED,
                start_time__lt=e_time,
                end_time__gt=s_time,
            ).exists()
            if overlap:
                messages.error(request, f"Booking conflict: '{fname}' is already reserved during {s_time}-{e_time} on {b_date}.")
            else:
                FacilityBooking.objects.create(
                    institute=inst,
                    facility_type=request.POST.get('facility_type', FacilityBooking.FacilityType.SMART_ROOM),
                    facility_name=fname,
                    booked_by=user,
                    booking_date=b_date,
                    start_time=s_time,
                    end_time=e_time,
                    purpose=request.POST.get('purpose', 'Academic Event'),
                )
                messages.success(request, f"Confirmed booking for {fname} on {b_date}.")
        elif action == 'cancel_booking':
            bk = get_object_or_404(FacilityBooking, id=request.POST.get('booking_id'))
            if bk.booked_by_id == user.id or user.is_superadmin or user.is_admin_or_staff:
                bk.status = FacilityBooking.Status.CANCELLED
                bk.save(update_fields=['status'])
                messages.info(request, "Facility booking cancelled.")
        return redirect('facility_booking')

    return render(request, 'campus_ops/facilities.html', {
        'active_menu': 'facility_booking',
        'bookings': FacilityBooking.objects.select_related('booked_by').all()[:40],
        'facility_types': FacilityBooking.FacilityType.choices,
    })


# ==========================================
# SEO SITEMAP.XML & ROBOTS.TXT
# ==========================================
def sitemap_xml_view(request):
    base = request.build_absolute_uri('/').rstrip('/')
    urls = [
        f"{base}/", f"{base}/about/", f"{base}/programs/", f"{base}/institutes/",
        f"{base}/faculty/", f"{base}/pricing/", f"{base}/blog/", f"{base}/contact/",
        f"{base}/courses/", f"{base}/help-center/", f"{base}/library/store/",
    ]
    for c in Course.objects.filter(is_published=True).only('slug')[:100]:
        urls.append(f"{base}/courses/{c.slug}/")
    xml_items = "\n".join(f"  <url><loc>{u}</loc></url>" for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{xml_items}\n</urlset>'
    return HttpResponse(xml, content_type='application/xml')


def robots_txt_view(request):
    base = request.build_absolute_uri('/').rstrip('/')
    txt = (
        "User-agent: *\n"
        "Disallow: /django-admin/\n"
        "Disallow: /admin-portal/\n"
        "Disallow: /streaming/media/\n"
        "Disallow: /campus-ops/documents/\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return HttpResponse(txt, content_type='text/plain')
