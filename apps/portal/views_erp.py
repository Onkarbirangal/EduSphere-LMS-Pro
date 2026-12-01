import uuid
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db.models import Q, Count
from django.conf import settings

from apps.accounts.models import User, StudentAdmission, StudentProfile
from apps.accounts.services import superadmin_required
from apps.institutes.models import Institute, Branch, Classroom
from apps.courses.models import Course
from apps.enrollments.models import Enrollment
from apps.admissions.models import Inquiry, LeadFollowUp, AdmissionDocument
from apps.transport.models import Driver, Vehicle, TransportRoute, TransportStop, StudentTransportAllocation, VehicleMaintenanceLog
from apps.hostel.models import HostelBuilding, HostelRoom, HostelAllocation, HostelVisitorLog, HostelMaintenanceRequest, MessSchedule
from apps.alumni.models import AlumniProfile, AlumniReferral, AlumniDonation
from apps.events.models import CampusEvent, EventRegistration
from apps.inventory.models import AssetCategory, CampusAsset, StockMovement
from apps.examinations.models import Examination, ExamAttempt, ExamHall, SeatingAllocation, ExamAdmitCard, RevaluationRequest
from apps.library.models import Book, BookOrder, BookOrderItem, BookReservation, LibraryIssue
from apps.payments.models import PaymentOrder, Vendor
from apps.payments.services import RazorpayService
from apps.placement.models import JobListing


# ==========================================
# GLOBAL SEARCH (TENANT-SCOPED)
# ==========================================
@login_required
def global_search_view(request):
    q = (request.GET.get('q') or '').strip()
    courses = Course.objects.none()
    books = Book.objects.none()
    events = CampusEvent.objects.none()
    jobs = JobListing.objects.none()
    users = User.objects.none()

    if q:
        courses = Course.objects.filter(is_published=True).filter(Q(title__icontains=q) | Q(short_description__icontains=q))
        if not request.user.is_superadmin and getattr(request.user, 'institute_id', None):
            courses = courses.filter(institute_id=request.user.institute_id)
        books = Book.objects.filter(Q(title__icontains=q) | Q(author__icontains=q) | Q(isbn__icontains=q))[:10]
        events = CampusEvent.objects.filter(Q(title__icontains=q) | Q(speaker_name__icontains=q))[:10]
        jobs = JobListing.objects.filter(Q(title__icontains=q) | Q(skills_required__icontains=q))[:10]
        if request.user.is_superadmin or request.user.is_admin_or_staff:
            users = User.objects.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(email__icontains=q))
            if not request.user.is_superadmin and request.user.institute_id:
                users = users.filter(institute_id=request.user.institute_id)
            users = users[:10]

    context = {
        'active_menu': 'search',
        'query': q,
        'courses': courses[:10],
        'books': books,
        'events': events,
        'jobs': jobs,
        'users': users,
    }
    return render(request, 'erp/global_search.html', context)


# ==========================================
# ADMISSION CRM & PUBLIC INQUIRY
# ==========================================
def public_inquiry_view(request):
    courses = Course.objects.filter(is_published=True)
    if request.method == 'POST':
        Inquiry.objects.create(
            institute=getattr(request, 'active_institute', None) or Institute.objects.first(),
            full_name=request.POST.get('full_name'),
            email=request.POST.get('email'),
            phone=request.POST.get('phone'),
            interested_course_id=request.POST.get('course_id') or None,
            lead_source=request.POST.get('lead_source', Inquiry.LeadSource.WEBSITE),
            notes=request.POST.get('notes', '')
        )
        messages.success(request, "Thank you! Your inquiry has been received. Our admissions counselor will contact you shortly.")
        return redirect('public_inquiry')
    return render(request, 'erp/public_inquiry.html', {'courses': courses})


@login_required
@superadmin_required
def admissions_crm_view(request):
    inquiries = Inquiry.objects.select_related('interested_course', 'counselor', 'linked_admission').all()
    if not request.user.is_superadmin and request.user.institute_id:
        inquiries = inquiries.filter(institute_id=request.user.institute_id)

    stage_filter = request.GET.get('stage', '')
    if stage_filter:
        inquiries = inquiries.filter(stage=stage_filter)

    courses = Course.objects.filter(is_published=True)
    counselors = User.objects.filter(is_active=True).exclude(role__in=[User.Roles.STUDENT, User.Roles.PARENT])

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_lead':
            Inquiry.objects.create(
                institute=getattr(request, 'active_institute', None) or Institute.objects.first(),
                full_name=request.POST.get('full_name'),
                email=request.POST.get('email'),
                phone=request.POST.get('phone'),
                interested_course_id=request.POST.get('course_id') or None,
                lead_source=request.POST.get('lead_source', Inquiry.LeadSource.WALK_IN),
                counselor=request.user,
                notes=request.POST.get('notes', '')
            )
            messages.success(request, "New admission lead logged.")
        elif action == 'advance_stage':
            inq = get_object_or_404(Inquiry, id=request.POST.get('inquiry_id'))
            new_stage = request.POST.get('stage')
            inq.stage = new_stage
            if new_stage == Inquiry.PipelineStage.REJECTED:
                inq.rejection_reason = request.POST.get('rejection_reason', 'Did not meet criteria')
            inq.save()
            messages.success(request, f"Lead '{inq.full_name}' moved to {inq.get_stage_display()}.")
        elif action == 'add_followup':
            inq = get_object_or_404(Inquiry, id=request.POST.get('inquiry_id'))
            LeadFollowUp.objects.create(
                inquiry=inq,
                counselor=request.user,
                scheduled_at=request.POST.get('scheduled_at') or timezone.now(),
                channel=request.POST.get('channel', 'CALL'),
                summary=request.POST.get('summary', 'Follow-up completed'),
                is_completed=True
            )
            messages.success(request, "Follow-up logged.")
        elif action == 'convert_to_enrollment':
            inq = get_object_or_404(Inquiry, id=request.POST.get('inquiry_id'))
            uname = inq.email.split('@')[0] + '_' + uuid.uuid4().hex[:4]
            stu = User.objects.filter(email=inq.email).first()
            if not stu:
                stu = User.objects.create_user(
                    username=uname, email=inq.email, password='Student@123',
                    first_name=inq.full_name.split()[0],
                    last_name=' '.join(inq.full_name.split()[1:]),
                    role=User.Roles.STUDENT,
                    institute=inq.institute, phone=inq.phone, is_verified=True
                )
                StudentProfile.objects.get_or_create(user=stu, defaults={'roll_number': f"ROLL-{uuid.uuid4().hex[:5].upper()}"})
            adm = StudentAdmission.objects.create(
                application_number=f"ADM-{uuid.uuid4().hex[:6].upper()}",
                institute=inq.institute or Institute.objects.first(),
                student=stu,
                target_course=inq.interested_course,
                guardian_name=inq.full_name,
                guardian_phone=inq.phone,
                documents_verified=True,
                onboarding_completed=True,
                status=StudentAdmission.Status.ONBOARDED,
                reviewed_by=request.user,
                reviewed_at=timezone.now()
            )
            if inq.interested_course:
                Enrollment.objects.get_or_create(user=stu, course=inq.interested_course, defaults={'status': Enrollment.Status.ACTIVE})
            inq.linked_admission = adm
            inq.stage = Inquiry.PipelineStage.ENROLLED
            inq.save()
            messages.success(request, f"Lead converted! Application #{adm.application_number} & Enrollment activated for {stu.username}.")
        return redirect('admissions_crm')

    from apps.campus_ops.models import AcademicProgram
    stage_counts = {s[0]: inquiries.filter(stage=s[0]).count() for s in Inquiry.PipelineStage.choices}
    admissions_list = StudentAdmission.objects.select_related('student', 'target_course').all()[:30]
    programs = AcademicProgram.objects.filter(is_active=True)[:20]
    context = {
        'active_menu': 'admissions_crm',
        'inquiries': inquiries[:50],
        'stages': Inquiry.PipelineStage.choices,
        'sources': Inquiry.LeadSource.choices,
        'courses': courses,
        'counselors': counselors,
        'selected_stage': stage_filter,
        'stage_counts': stage_counts,
        'admissions_list': admissions_list,
        'programs': programs,
    }
    return render(request, 'erp/admissions_crm.html', context)


@login_required
def admission_offer_letter_pdf_view(request, adm_id):
    import io
    from django.http import HttpResponse, Http404
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    adm = get_object_or_404(StudentAdmission.objects.select_related('student', 'institute', 'target_course'), id=adm_id)
    if adm.student_id != request.user.id and not (request.user.is_superadmin or request.user.is_admin_or_staff):
        raise Http404("Unauthorized")
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(60, 730, f"{adm.institute.name} — Official Admission Offer Letter")
    c.setFont("Helvetica", 11)
    c.drawString(60, 695, f"Application No: {adm.application_number}")
    c.drawString(60, 675, f"Candidate Name: {adm.student.get_full_name() or adm.student.username}")
    c.drawString(60, 655, f"Program / Course: {adm.target_course.title if adm.target_course else 'General Admission'}")
    c.drawString(60, 635, f"Admission Status: {adm.get_status_display()}")
    c.drawString(60, 600, "Congratulations! Please complete fee settlement and document verification to confirm your seat.")
    c.showPage()
    c.save()
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="Offer_{adm.application_number}.pdf"'
    return resp


# ==========================================
# TRANSPORT MANAGEMENT ERP
# ==========================================
@login_required
def transport_erp_view(request):
    routes = TransportRoute.objects.select_related('vehicle', 'vehicle__driver').prefetch_related('stops').all()
    vehicles = Vehicle.objects.select_related('driver').all()
    drivers = Driver.objects.all()
    allocations = StudentTransportAllocation.objects.select_related('student', 'route', 'stop').filter(is_active=True)
    if not (request.user.is_superadmin or request.user.is_admin_or_staff):
        allocations = allocations.filter(student=request.user)
    students = User.objects.filter(role=User.Roles.STUDENT)

    if request.method == 'POST' and (request.user.is_superadmin or request.user.is_admin_or_staff):
        action = request.POST.get('action')
        if action == 'add_route':
            veh = Vehicle.objects.create(
                institute=getattr(request, 'active_institute', None),
                registration_number=request.POST.get('reg_no', f"MH12-{uuid.uuid4().hex[:4].upper()}"),
                vehicle_model=request.POST.get('vehicle_model', 'Campus Bus 40-Seater'),
                capacity=int(request.POST.get('capacity', 40)),
                insurance_expiry=timezone.now().date() + timezone.timedelta(days=365)
            )
            rt = TransportRoute.objects.create(
                institute=getattr(request, 'active_institute', None),
                name=request.POST.get('route_name'),
                code=request.POST.get('route_code', f"RT-{uuid.uuid4().hex[:4].upper()}"),
                vehicle=veh,
                monthly_fee=Decimal(request.POST.get('monthly_fee', '1500'))
            )
            TransportStop.objects.create(route=rt, stop_name=request.POST.get('first_stop', 'Main Gate Junction'), sequence_order=1, pickup_time='07:45', drop_time='16:45')
            messages.success(request, f"Route '{rt.name}' and vehicle created.")
        elif action == 'allocate_student':
            stu = get_object_or_404(User, id=request.POST.get('student_id'))
            rt = get_object_or_404(TransportRoute, id=request.POST.get('route_id'))
            if rt.vehicle and rt.student_allocations.filter(is_active=True).count() >= rt.vehicle.capacity:
                messages.error(request, "Vehicle seat capacity reached!")
            else:
                StudentTransportAllocation.objects.update_or_create(
                    student=stu, route=rt,
                    defaults={
                        'stop': rt.stops.first(),
                        'guardian_tracking_consent': 'consent' in request.POST,
                        'is_active': True
                    }
                )
                messages.success(request, f"Allocated {stu.username} to {rt.name}.")
        return redirect('transport_erp')

    return render(request, 'erp/transport.html', {
        'active_menu': 'transport',
        'routes': routes,
        'vehicles': vehicles,
        'drivers': drivers,
        'allocations': allocations,
        'students': students,
        'is_admin': request.user.is_superadmin or request.user.is_admin_or_staff,
    })


# ==========================================
# HOSTEL MANAGEMENT ERP
# ==========================================
@login_required
def hostel_erp_view(request):
    buildings = HostelBuilding.objects.prefetch_related('rooms', 'mess_schedules').all()
    rooms = HostelRoom.objects.select_related('building').all()
    allocations = HostelAllocation.objects.select_related('student', 'room', 'room__building').filter(is_active=True)
    if not (request.user.is_superadmin or request.user.is_admin_or_staff):
        allocations = allocations.filter(student=request.user)
    maintenance = HostelMaintenanceRequest.objects.select_related('room', 'reported_by').all()[:15]
    students = User.objects.filter(role=User.Roles.STUDENT)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_room' and (request.user.is_superadmin or request.user.is_admin_or_staff):
            bld = get_object_or_404(HostelBuilding, id=request.POST.get('building_id'))
            HostelRoom.objects.create(
                building=bld,
                room_number=request.POST.get('room_number'),
                bed_capacity=int(request.POST.get('capacity', 2)),
                monthly_rent=Decimal(request.POST.get('monthly_rent', '4500'))
            )
            messages.success(request, "Hostel room added.")
        elif action == 'allocate_bed' and (request.user.is_superadmin or request.user.is_admin_or_staff):
            rm = get_object_or_404(HostelRoom, id=request.POST.get('room_id'))
            stu = get_object_or_404(User, id=request.POST.get('student_id'))
            if rm.available_beds <= 0:
                messages.error(request, f"Room {rm.room_number} has zero available beds.")
            else:
                HostelAllocation.objects.create(student=stu, room=rm, bed_label=request.POST.get('bed_label', 'Bed-A'))
                messages.success(request, f"Allocated {stu.username} to {rm}.")
        elif action == 'report_maintenance':
            rm = get_object_or_404(HostelRoom, id=request.POST.get('room_id'))
            HostelMaintenanceRequest.objects.create(
                room=rm, reported_by=request.user,
                issue_title=request.POST.get('issue_title'),
                description=request.POST.get('description', '')
            )
            messages.success(request, "Maintenance request submitted.")
        return redirect('hostel_erp')

    return render(request, 'erp/hostel.html', {
        'active_menu': 'hostel',
        'buildings': buildings,
        'rooms': rooms,
        'allocations': allocations,
        'maintenance': maintenance,
        'students': students,
        'is_admin': request.user.is_superadmin or request.user.is_admin_or_staff,
    })


# ==========================================
# ALUMNI, EVENTS & INVENTORY ERP
# ==========================================
@login_required
def alumni_portal_view(request):
    alumni_list = AlumniProfile.objects.select_related('user').all()
    referrals = AlumniReferral.objects.select_related('alumni', 'alumni__user').filter(is_active=True)
    donations = AlumniDonation.objects.select_related('alumni', 'alumni__user').all()[:10]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'register_alumni':
            AlumniProfile.objects.update_or_create(
                user=request.user,
                defaults={
                    'institute': getattr(request, 'active_institute', None),
                    'graduation_year': int(request.POST.get('graduation_year', 2025)),
                    'program_completed': request.POST.get('program', 'Full Stack Engineering'),
                    'current_company': request.POST.get('company', ''),
                    'job_title': request.POST.get('job_title', ''),
                    'is_available_for_mentorship': 'mentorship' in request.POST,
                }
            )
            messages.success(request, "Alumni profile updated!")
        elif action == 'post_referral':
            prof = getattr(request.user, 'alumni_profile', None)
            if prof:
                AlumniReferral.objects.create(
                    alumni=prof,
                    company_name=request.POST.get('company_name'),
                    role_title=request.POST.get('role_title'),
                    description=request.POST.get('description', ''),
                    application_link_or_email=request.POST.get('apply_link', request.user.email)
                )
                messages.success(request, "Alumni job referral posted!")
        return redirect('alumni_portal')

    return render(request, 'erp/alumni.html', {
        'active_menu': 'alumni',
        'alumni_list': alumni_list,
        'referrals': referrals,
        'donations': donations,
    })


@login_required
def events_portal_view(request):
    events = CampusEvent.objects.filter(is_published=True).prefetch_related('registrations')
    my_reg_ids = set(EventRegistration.objects.filter(user=request.user).values_list('event_id', flat=True))

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'register_event':
            ev = get_object_or_404(CampusEvent, id=request.POST.get('event_id'))
            reg, created = EventRegistration.objects.get_or_create(event=ev, user=request.user, defaults={'ticket_code': f"EVT-{uuid.uuid4().hex[:8].upper()}"})
            messages.success(request, f"Registered for '{ev.title}'! Ticket Code: {reg.ticket_code}" if created else f"Already registered (Ticket: {reg.ticket_code}).")
        elif action == 'create_event' and (request.user.is_superadmin or request.user.is_admin_or_staff or request.user.is_teacher_user):
            CampusEvent.objects.create(
                institute=getattr(request, 'active_institute', None),
                title=request.POST.get('title'),
                category=request.POST.get('category', 'WORKSHOP'),
                speaker_name=request.POST.get('speaker_name', 'Faculty Expert'),
                description=request.POST.get('description', ''),
                start_datetime=request.POST.get('start_datetime') or timezone.now() + timezone.timedelta(days=5),
                end_datetime=request.POST.get('end_datetime') or timezone.now() + timezone.timedelta(days=5, hours=2),
                venue_or_link=request.POST.get('venue', 'Main Auditorium / Online'),
                created_by=request.user
            )
            messages.success(request, "Event published!")
        return redirect('events_portal')

    return render(request, 'erp/events.html', {
        'active_menu': 'events',
        'events': events,
        'my_reg_ids': my_reg_ids,
        'categories': CampusEvent.EventCategory.choices,
        'can_create': request.user.is_superadmin or request.user.is_admin_or_staff or request.user.is_teacher_user,
    })


@login_required
@superadmin_required
def inventory_erp_view(request):
    assets = CampusAsset.objects.select_related('category', 'branch', 'assigned_classroom', 'vendor').all()
    categories = AssetCategory.objects.all()
    classrooms = Classroom.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_asset':
            cat_id = request.POST.get('category_id')
            asset = CampusAsset.objects.create(
                institute=getattr(request, 'active_institute', None),
                category_id=cat_id or None,
                asset_tag=request.POST.get('asset_tag') or f"AST-{uuid.uuid4().hex[:6].upper()}",
                name=request.POST.get('name'),
                quantity=int(request.POST.get('quantity', 1)),
                purchase_cost=Decimal(request.POST.get('cost', '0')),
                condition=request.POST.get('condition', CampusAsset.Condition.GOOD),
                assigned_classroom_id=request.POST.get('classroom_id') or None
            )
            StockMovement.objects.create(asset=asset, movement_type='IN', quantity=asset.quantity, remarks='Initial asset entry', performed_by=request.user)
            messages.success(request, f"Asset '{asset.name}' ({asset.asset_tag}) added.")
        return redirect('inventory_erp')

    return render(request, 'erp/inventory.html', {
        'active_menu': 'inventory',
        'assets': assets,
        'categories': categories,
        'classrooms': classrooms,
        'conditions': CampusAsset.Condition.choices,
    })


# ==========================================
# EXAM ERP (HALLS, ADMIT CARDS, REVALUATION)
# ==========================================
@login_required
def exam_erp_view(request):
    exams = Examination.objects.filter(is_published=True)
    halls = ExamHall.objects.all()
    my_admit_cards = ExamAdmitCard.objects.filter(student=request.user).select_related('examination', 'seat_allocation', 'seat_allocation__hall')
    my_attempts = ExamAttempt.objects.filter(student=request.user).select_related('examination')
    revaluations = RevaluationRequest.objects.select_related('attempt', 'attempt__examination', 'student').all()
    if not (request.user.is_superadmin or request.user.is_teacher_user):
        revaluations = revaluations.filter(student=request.user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'issue_admit_card':
            ex = get_object_or_404(Examination, id=request.POST.get('exam_id'))
            hall = ExamHall.objects.first()
            seat = None
            if hall:
                seat, _ = SeatingAllocation.objects.get_or_create(
                    examination=ex, student=request.user,
                    defaults={'hall': hall, 'seat_number': f"S-{request.user.id:03d}"}
                )
            card, _ = ExamAdmitCard.objects.get_or_create(
                examination=ex, student=request.user,
                defaults={'admit_number': f"ADMIT-{ex.id}-{request.user.id}-{uuid.uuid4().hex[:4].upper()}", 'seat_allocation': seat}
            )
            messages.success(request, f"Admit Card {card.admit_number} generated!")
        elif action == 'request_revaluation':
            att = get_object_or_404(ExamAttempt, id=request.POST.get('attempt_id'), student=request.user)
            RevaluationRequest.objects.create(attempt=att, student=request.user, reason=request.POST.get('reason', 'Requesting answer verification'))
            messages.success(request, "Revaluation request submitted.")
        elif action == 'add_hall' and (request.user.is_superadmin or request.user.is_admin_or_staff):
            ExamHall.objects.create(name=request.POST.get('hall_name'), building=request.POST.get('building', 'Main Block'), capacity=int(request.POST.get('capacity', 60)))
            messages.success(request, "Examination Hall added.")
        elif action == 'import_questions_json' and (request.user.is_superadmin or request.user.is_teacher_user or request.user.is_admin_or_staff):
            import json
            from apps.examinations.models import Subject, Question, QuestionOption
            raw_json = (request.POST.get('questions_json') or '').strip()
            subj = Subject.objects.first()
            try:
                items = json.loads(raw_json)
                if not subj or not isinstance(items, list):
                    raise ValueError("Invalid payload or missing Subject")
                imported = 0
                for item in items[:50]:
                    q = Question.objects.create(
                        subject=subj,
                        question_text=item.get('question_text', 'Imported Question'),
                        question_type=item.get('question_type', Question.QuestionType.MCQ_SINGLE),
                        marks=Decimal(str(item.get('marks', 1))),
                    )
                    for idx, opt in enumerate(item.get('options', []), 1):
                        QuestionOption.objects.create(
                            question=q,
                            option_text=opt.get('text', f'Option {idx}'),
                            is_correct=bool(opt.get('is_correct', False)),
                            order=idx
                        )
                    imported += 1
                messages.success(request, f"Imported {imported} question(s) into Subject '{subj.name}'.")
            except Exception as exc:
                messages.error(request, f"Question bank JSON import failed: {exc}")
        return redirect('exam_erp')

    if request.GET.get('export') == 'questions_json' and (request.user.is_superadmin or request.user.is_teacher_user or request.user.is_admin_or_staff):
        import json
        from django.http import HttpResponse
        from apps.examinations.models import Question
        export_list = []
        for q in Question.objects.prefetch_related('options').all()[:100]:
            export_list.append({
                'id': q.id,
                'subject': q.subject.name,
                'question_type': q.question_type,
                'marks': float(q.marks),
                'question_text': q.question_text,
                'options': [{'text': o.option_text, 'is_correct': o.is_correct} for o in q.options.all()]
            })
        resp = HttpResponse(json.dumps(export_list, indent=2), content_type='application/json')
        resp['Content-Disposition'] = 'attachment; filename="edusphere_question_bank.json"'
        return resp

    merit_list = ExamAttempt.objects.filter(status=ExamAttempt.Status.EVALUATED).select_related(
        'student', 'examination'
    ).order_by('-total_score', '-percentage')[:15]

    return render(request, 'erp/exam_erp.html', {
        'active_menu': 'exam_erp',
        'exams': exams,
        'halls': halls,
        'my_admit_cards': my_admit_cards,
        'my_attempts': my_attempts,
        'revaluations': revaluations,
        'merit_list': merit_list,
        'is_admin': request.user.is_superadmin or request.user.is_admin_or_staff or request.user.is_teacher_user,
    })


# ==========================================
# DIGITAL LIBRARY CART & BOOK CHECKOUT
# ==========================================
@login_required
def book_cart_view(request):
    cart = request.session.get('edusphere_book_cart', {})
    if request.method == 'POST':
        action = request.POST.get('action')
        book_id = str(request.POST.get('book_id', ''))
        if action == 'add' and book_id:
            cart[book_id] = cart.get(book_id, 0) + 1
            request.session['edusphere_book_cart'] = cart
            messages.success(request, "Book added to cart.")
        elif action == 'remove' and book_id in cart:
            del cart[book_id]
            request.session['edusphere_book_cart'] = cart
            messages.info(request, "Removed from cart.")
        elif action == 'reserve' and book_id:
            bk = get_object_or_404(Book, id=int(book_id))
            BookReservation.objects.get_or_create(
                book=bk, user=request.user,
                defaults={'expires_at': timezone.now().date() + timezone.timedelta(days=5)}
            )
            messages.success(request, f"Reserved copy of '{bk.title}' for 5 days.")
        elif action == 'checkout':
            if not cart:
                messages.warning(request, "Your cart is empty.")
                return redirect('book_cart')
            books_map = Book.objects.in_bulk([int(k) for k in cart.keys()])
            total = sum((books_map[int(bid)].price * qty for bid, qty in cart.items() if int(bid) in books_map), Decimal('0.00'))
            bo = BookOrder.objects.create(
                user=request.user,
                order_number=f"BK-{uuid.uuid4().hex[:8].upper()}",
                total_amount=total,
                shipping_address=request.POST.get('address', 'Campus Pickup / Registered Address'),
                city=request.POST.get('city', 'Pune'),
                state=request.POST.get('state', 'Maharashtra'),
                postal_code=request.POST.get('postal_code', '411001'),
                phone=request.POST.get('phone', request.user.phone or '9999999999'),
            )
            for bid, qty in cart.items():
                bk = books_map.get(int(bid))
                if bk:
                    BookOrderItem.objects.create(order=bo, book=bk, quantity=qty, unit_price=bk.price, subtotal=bk.price * qty)
            request.session['edusphere_book_cart'] = {}
            po = RazorpayService.create_order(request.user, total, PaymentOrder.Purpose.BOOK_PURCHASE, book_order=bo, notes={'book_order': bo.order_number})
            return render(request, 'erp/book_checkout.html', {
                'payment_order': po,
                'book_order': bo,
                'amount_paisa': int(total * 100),
                'razorpay_key_id': getattr(settings, 'RAZORPAY_KEY_ID', ''),
            })
        return redirect('book_cart')

    cart_items = []
    total_price = Decimal('0.00')
    books_map = Book.objects.in_bulk([int(k) for k in cart.keys()]) if cart else {}
    for bid, qty in cart.items():
        bk = books_map.get(int(bid))
        if bk:
            sub = bk.price * qty
            total_price += sub
            cart_items.append({'book': bk, 'qty': qty, 'subtotal': sub})

    my_orders = BookOrder.objects.filter(user=request.user).prefetch_related('items__book')
    my_reservations = BookReservation.objects.filter(user=request.user).select_related('book')
    return render(request, 'erp/book_cart.html', {
        'active_menu': 'book_cart',
        'cart_items': cart_items,
        'total_price': total_price,
        'my_orders': my_orders,
        'my_reservations': my_reservations,
        'books': Book.objects.all()[:12],
    })
