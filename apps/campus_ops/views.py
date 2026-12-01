import uuid
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, Http404, FileResponse
from django.utils import timezone
from django.db.models import Q

from apps.accounts.models import User, StudentProfile, ParentStudentRelationship
from apps.accounts.services import superadmin_required, role_required, log_audit_action
from apps.batches.models import Batch, BatchStudent
from apps.communication.models import Notification
from apps.campus_ops.models import (
    StudentDocument, DigitalIDCard, PTMAvailability, ParentTeacherMeeting,
    AcademicPromotionRecord, ScholarshipScheme, ScholarshipApplication
)
from apps.campus_ops.services import generate_qr_data_uri, build_id_card_pdf


def _get_accessible_student_ids(user):
    if user.is_superadmin or user.is_admin_or_staff:
        return None
    if user.is_parent_user:
        return list(ParentStudentRelationship.objects.filter(
            parent=user, is_verified=True
        ).values_list('student_id', flat=True))
    return [user.id]


# ==========================================
# A. STUDENT DOCUMENT CENTER
# ==========================================
@login_required
def document_center_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    is_verifier = user.is_superadmin or user.role in [
        'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'PRINCIPAL', 'HOD', 'BRANCH_ADMIN', 'ACADEMIC_COORDINATOR'
    ]
    accessible_ids = _get_accessible_student_ids(user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'upload_document':
            target_student = user
            if is_verifier and request.POST.get('student_id'):
                target_student = get_object_or_404(User, id=request.POST.get('student_id'))
            elif user.is_parent_user and request.POST.get('student_id'):
                sid = int(request.POST.get('student_id'))
                if sid not in (accessible_ids or []):
                    messages.error(request, "You can only upload documents for linked children.")
                    return redirect('document_center')
                target_student = get_object_or_404(User, id=sid)

            doc_file = request.FILES.get('document_file')
            title = (request.POST.get('title') or '').strip()
            from apps.portal.views_auth import validate_uploaded_file
            ok_file, file_err = validate_uploaded_file(doc_file, {'.pdf', '.png', '.jpg', '.jpeg', '.webp'}, max_mb=10)
            if not ok_file or not title:
                messages.warning(request, file_err or "Document title and valid PDF/Image file are required.")
            else:
                StudentDocument.objects.create(
                    institute=inst,
                    student=target_student,
                    document_type=request.POST.get('document_type', StudentDocument.DocumentType.OTHER),
                    title=title,
                    document_file=doc_file,
                    expiry_date=request.POST.get('expiry_date') or None,
                )
                log_audit_action(user, 'STUDENT_DOC_UPLOADED', 'StudentDocument', title, f"For {target_student.username}", request)
                messages.success(request, f"Document '{title}' uploaded securely.")
            return redirect('document_center')

        elif action == 'verify_document' and is_verifier:
            doc = get_object_or_404(StudentDocument, id=request.POST.get('doc_id'))
            new_status = request.POST.get('verification_status', StudentDocument.VerificationStatus.VERIFIED)
            doc.verification_status = new_status
            doc.verification_notes = request.POST.get('verification_notes', '')
            doc.verified_by = user
            doc.verified_at = timezone.now()
            doc.save()
            Notification.objects.create(
                user=doc.student,
                title=f"Document {doc.get_verification_status_display()}",
                message=f"Your document '{doc.title}' status was updated.",
                link_url="/campus-ops/documents/"
            )
            messages.success(request, f"Updated '{doc.title}' to {doc.get_verification_status_display()}.")
            return redirect('document_center')

    docs_qs = StudentDocument.objects.select_related('student', 'verified_by').all()
    if accessible_ids is not None:
        docs_qs = docs_qs.filter(student_id__in=accessible_ids)
    elif not user.is_superadmin and user.institute_id:
        docs_qs = docs_qs.filter(Q(institute_id=user.institute_id) | Q(student__institute_id=user.institute_id))

    docs = list(docs_qs[:100])
    expiring_alerts = [d for d in docs if d.is_expired or d.is_expiring_soon]
    students_list = User.objects.filter(role=User.Roles.STUDENT)[:100] if is_verifier else (
        User.objects.filter(id__in=accessible_ids) if user.is_parent_user else User.objects.none()
    )

    return render(request, 'campus_ops/document_center.html', {
        'active_menu': 'document_center',
        'documents': docs,
        'expiring_alerts': expiring_alerts,
        'is_verifier': is_verifier,
        'students_list': students_list,
        'doc_types': StudentDocument.DocumentType.choices,
    })


@login_required
def document_download_view(request, doc_id):
    doc = get_object_or_404(StudentDocument, id=doc_id)
    user = request.user
    allowed = (
        user.is_superadmin or
        user.is_admin_or_staff or
        doc.student_id == user.id or
        ParentStudentRelationship.objects.filter(parent=user, student=doc.student, is_verified=True).exists()
    )
    if not allowed:
        raise Http404("Unauthorized document access")
    if not doc.document_file:
        raise Http404("File missing")
    return FileResponse(doc.document_file.open('rb'), as_attachment=True, filename=doc.document_file.name.split('/')[-1])


# ==========================================
# B. DIGITAL ID CARDS (STUDENT / TEACHER / STAFF + PDF + QR)
# ==========================================
def _ensure_user_id_card(user, institute=None):
    card = DigitalIDCard.objects.filter(user=user, is_active=True).first()
    if card:
        return card
    if user.is_teacher_user:
        ctype = DigitalIDCard.CardType.TEACHER
        prefix = "FAC"
    elif user.is_admin_or_staff:
        ctype = DigitalIDCard.CardType.STAFF
        prefix = "STF"
    else:
        ctype = DigitalIDCard.CardType.STUDENT
        prefix = "STU"

    sp = getattr(user, 'student_profile', None)
    dept_batch = f"Roll: {sp.roll_number}" if sp and sp.roll_number else user.get_role_display()
    card_num = f"EDU-{prefix}-{user.id:04d}-{uuid.uuid4().hex[:4].upper()}"
    return DigitalIDCard.objects.create(
        institute=institute or user.institute,
        user=user,
        card_type=ctype,
        card_number=card_num,
        department_or_batch=dept_batch,
        valid_until=(timezone.now().date() + timezone.timedelta(days=365)),
    )


@login_required
def id_cards_portal_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    is_admin = user.is_superadmin or user.is_admin_or_staff

    if request.method == 'POST' and is_admin:
        target_user = get_object_or_404(User, id=request.POST.get('user_id'))
        ctype = request.POST.get('card_type', DigitalIDCard.CardType.STUDENT)
        DigitalIDCard.objects.filter(user=target_user, card_type=ctype).update(is_active=False)
        card = DigitalIDCard.objects.create(
            institute=inst or target_user.institute,
            user=target_user,
            card_type=ctype,
            card_number=f"EDU-{ctype[:3]}-{target_user.id:04d}-{uuid.uuid4().hex[:4].upper()}",
            department_or_batch=request.POST.get('department_or_batch', target_user.get_role_display()),
            blood_group=request.POST.get('blood_group', 'O+'),
            emergency_contact=request.POST.get('emergency_contact', ''),
            valid_until=request.POST.get('valid_until') or (timezone.now().date() + timezone.timedelta(days=365)),
        )
        messages.success(request, f"Issued {card.get_card_type_display()} ({card.card_number}) for {target_user.username}.")
        return redirect('id_cards_portal')

    my_card = _ensure_user_id_card(user, inst)
    verify_url = request.build_absolute_uri(f"/verify-id/{my_card.qr_token}/")
    qr_data_uri = generate_qr_data_uri(verify_url)

    all_cards = DigitalIDCard.objects.select_related('user', 'institute').all()[:50] if is_admin else []
    users_list = User.objects.filter(is_active=True)[:100] if is_admin else []

    return render(request, 'campus_ops/id_cards.html', {
        'active_menu': 'id_cards',
        'my_card': my_card,
        'qr_data_uri': qr_data_uri,
        'verify_url': verify_url,
        'all_cards': all_cards,
        'users_list': users_list,
        'is_admin': is_admin,
        'card_types': DigitalIDCard.CardType.choices,
    })


@login_required
def id_card_pdf_view(request, card_id):
    card = get_object_or_404(DigitalIDCard, id=card_id)
    if card.user_id != request.user.id and not (request.user.is_superadmin or request.user.is_admin_or_staff):
        raise Http404("Unauthorized")
    pdf_bytes = build_id_card_pdf(card, card.institute or getattr(request, 'active_institute', None))
    resp = HttpResponse(pdf_bytes, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="IDCard_{card.card_number}.pdf"'
    return resp


def verify_id_card_view(request, qr_token=None):
    token_q = qr_token or request.GET.get('token', '').strip()
    card = None
    searched = bool(token_q)
    if token_q:
        try:
            card = DigitalIDCard.objects.select_related('user', 'institute').filter(
                qr_token=token_q, is_active=True
            ).first()
        except Exception:
            card = DigitalIDCard.objects.select_related('user', 'institute').filter(
                card_number__iexact=str(token_q), is_active=True
            ).first()
    return render(request, 'campus_ops/verify_id_card.html', {
        'card': card,
        'searched': searched,
        'token_q': token_q,
    })


# ==========================================
# C. PARENT-TEACHER MEETINGS (PTM)
# ==========================================
@login_required
def ptm_portal_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    is_teacher_or_admin = user.is_teacher_user or user.is_superadmin or user.is_admin_or_staff

    linked_students = User.objects.filter(
        parent_links__parent=user, parent_links__is_verified=True
    ) if user.is_parent_user else User.objects.filter(id=user.id)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_slot' and is_teacher_or_admin:
            teacher = user
            if request.POST.get('teacher_id') and (user.is_superadmin or user.is_admin_or_staff):
                teacher = get_object_or_404(User, id=request.POST.get('teacher_id'))
            PTMAvailability.objects.create(
                institute=inst,
                teacher=teacher,
                meeting_date=request.POST.get('meeting_date'),
                start_time=request.POST.get('start_time'),
                end_time=request.POST.get('end_time'),
                mode=request.POST.get('mode', 'NATIVE_LIVE'),
                location_or_room=request.POST.get('location_or_room', 'EduSphere Live Room'),
            )
            messages.success(request, "Published PTM availability slot.")
            return redirect('ptm_portal')

        elif action == 'book_slot':
            slot = get_object_or_404(PTMAvailability, id=request.POST.get('slot_id'), is_booked=False)
            student_id = request.POST.get('student_id')
            student = get_object_or_404(User, id=student_id) if student_id else linked_students.first()
            if not student:
                messages.warning(request, "No linked student found for PTM booking.")
                return redirect('ptm_portal')
            PTM = ParentTeacherMeeting.objects.create(
                availability=slot,
                parent=user,
                student=student,
                teacher=slot.teacher,
                agenda=request.POST.get('agenda', 'Academic Progress & Attendance Review'),
            )
            slot.is_booked = True
            slot.save(update_fields=['is_booked'])
            Notification.objects.create(
                user=slot.teacher,
                title="New PTM Booked",
                message=f"{user.get_full_name() or user.username} booked PTM on {slot.meeting_date}.",
                link_url="/ptm/"
            )
            messages.success(request, f"Booked PTM #{PTM.id} with {slot.teacher.get_full_name() or slot.teacher.username}.")
            return redirect('ptm_portal')

        elif action == 'update_notes' and is_teacher_or_admin:
            ptm = get_object_or_404(ParentTeacherMeeting, id=request.POST.get('ptm_id'))
            ptm.status = request.POST.get('status', ParentTeacherMeeting.Status.COMPLETED)
            ptm.meeting_notes = request.POST.get('meeting_notes', '')
            ptm.follow_up_task = request.POST.get('follow_up_task', '')
            ptm.save()
            messages.success(request, "PTM notes and follow-up saved.")
            return redirect('ptm_portal')

    open_slots = PTMAvailability.objects.filter(is_booked=False).select_related('teacher')[:40]
    if is_teacher_or_admin:
        meetings = ParentTeacherMeeting.objects.select_related('parent', 'student', 'teacher', 'availability').all()
        if user.is_teacher_user and not user.is_superadmin:
            meetings = meetings.filter(teacher=user)
    else:
        meetings = ParentTeacherMeeting.objects.filter(Q(parent=user) | Q(student=user)).select_related(
            'parent', 'student', 'teacher', 'availability'
        )

    return render(request, 'campus_ops/ptm.html', {
        'active_menu': 'ptm',
        'open_slots': open_slots,
        'meetings': meetings[:50],
        'linked_students': linked_students,
        'is_teacher_or_admin': is_teacher_or_admin,
        'teachers': User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER])[:50] if is_teacher_or_admin else [],
    })


# ==========================================
# D. ACADEMIC PROMOTION
# ==========================================
@login_required
@superadmin_required
def academic_promotion_view(request):
    inst = getattr(request, 'active_institute', None) or request.user.institute
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_promotion':
            student = get_object_or_404(User, id=request.POST.get('student_id'))
            rec = AcademicPromotionRecord.objects.create(
                institute=inst,
                student=student,
                from_term=request.POST.get('from_term', 'Semester 1'),
                to_term=request.POST.get('to_term', 'Semester 2'),
                from_batch_id=request.POST.get('from_batch_id') or None,
                to_batch_id=request.POST.get('to_batch_id') or None,
                backlog_count=int(request.POST.get('backlog_count') or 0),
                attendance_pct=Decimal(request.POST.get('attendance_pct') or '85'),
                gpa_or_percentage=Decimal(request.POST.get('gpa_or_percentage') or '78'),
                remarks=request.POST.get('remarks', ''),
            )
            messages.success(request, f"Created promotion proposal for {student.username}.")
            return redirect('academic_promotion')

        elif action == 'decide_promotion':
            rec = get_object_or_404(AcademicPromotionRecord, id=request.POST.get('rec_id'))
            decision = request.POST.get('status', AcademicPromotionRecord.Status.APPROVED)
            rec.status = decision
            rec.approved_by = request.user
            rec.approved_at = timezone.now()
            rec.save()
            if decision == AcademicPromotionRecord.Status.APPROVED and rec.to_batch:
                BatchStudent.objects.get_or_create(batch=rec.to_batch, student=rec.student)
            Notification.objects.create(
                user=rec.student,
                title=f"Academic Promotion: {rec.get_status_display()}",
                message=f"{rec.from_term} -> {rec.to_term}",
                link_url="/student/dashboard/"
            )
            messages.success(request, f"Updated promotion decision for {rec.student.username}.")
            return redirect('academic_promotion')

    records = AcademicPromotionRecord.objects.select_related('student', 'from_batch', 'to_batch', 'approved_by').all()[:60]
    students = User.objects.filter(role=User.Roles.STUDENT)[:100]
    batches = Batch.objects.all()[:50]
    return render(request, 'campus_ops/academic_promotion.html', {
        'active_menu': 'promotion',
        'records': records,
        'students': students,
        'batches': batches,
    })


# ==========================================
# E. SCHOLARSHIP MANAGEMENT
# ==========================================
@login_required
def scholarships_portal_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    is_reviewer = user.is_superadmin or user.role in ['INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'BRANCH_ADMIN', 'ACCOUNTANT']

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_scheme' and is_reviewer:
            ScholarshipScheme.objects.create(
                institute=inst,
                name=request.POST.get('name'),
                code=f"SCH-{uuid.uuid4().hex[:6].upper()}",
                description=request.POST.get('description', 'Merit & Need Fee Concession'),
                concession_percent=Decimal(request.POST.get('concession_percent') or '25'),
                max_award_amount=Decimal(request.POST.get('max_award_amount') or '25000'),
                min_attendance_pct=Decimal(request.POST.get('min_attendance_pct') or '75'),
                min_exam_pct=Decimal(request.POST.get('min_exam_pct') or '65'),
                max_family_income=Decimal(request.POST.get('max_family_income') or '800000'),
                application_deadline=request.POST.get('application_deadline') or None,
            )
            messages.success(request, "Scholarship scheme published.")
            return redirect('scholarships_portal')

        elif action == 'apply_scholarship':
            scheme = get_object_or_404(ScholarshipScheme, id=request.POST.get('scheme_id'), is_active=True)
            income = Decimal(request.POST.get('declared_family_income') or '0')
            if income > scheme.max_family_income:
                messages.warning(request, f"Declared family income exceeds ₹{scheme.max_family_income} eligibility ceiling.")
                return redirect('scholarships_portal')
            ScholarshipApplication.objects.create(
                scheme=scheme,
                student=user,
                supporting_document_id=request.POST.get('supporting_document_id') or None,
                declared_family_income=income,
                statement_of_purpose=request.POST.get('statement_of_purpose', 'Requesting merit-cum-means concession.'),
            )
            messages.success(request, f"Submitted scholarship application for '{scheme.name}'.")
            return redirect('scholarships_portal')

        elif action == 'review_application' and is_reviewer:
            app = get_object_or_404(ScholarshipApplication, id=request.POST.get('app_id'))
            new_status = request.POST.get('status', ScholarshipApplication.Status.APPROVED)
            app.status = new_status
            app.approved_concession_amount = Decimal(request.POST.get('approved_concession_amount') or '0')
            app.reviewer_notes = request.POST.get('reviewer_notes', '')
            app.reviewed_by = user
            app.reviewed_at = timezone.now()
            app.save()
            Notification.objects.create(
                user=app.student,
                title=f"Scholarship {app.get_status_display()}",
                message=f"{app.scheme.name}: ₹{app.approved_concession_amount} concession.",
                link_url="/scholarships/"
            )
            messages.success(request, f"Updated application #{app.id} to {app.get_status_display()}.")
            return redirect('scholarships_portal')

    schemes = ScholarshipScheme.objects.filter(is_active=True)
    if is_reviewer:
        applications = ScholarshipApplication.objects.select_related('scheme', 'student', 'supporting_document').all()[:60]
    else:
        applications = ScholarshipApplication.objects.filter(student=user).select_related('scheme', 'supporting_document')
    my_docs = StudentDocument.objects.filter(student=user)

    return render(request, 'campus_ops/scholarships.html', {
        'active_menu': 'scholarships',
        'schemes': schemes,
        'applications': applications,
        'my_docs': my_docs,
        'is_reviewer': is_reviewer,
    })
