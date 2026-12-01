import json
import uuid
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.db.models import Q, Count

from apps.accounts.models import User
from apps.accounts.services import finance_required, log_audit_action
from apps.courses.models import Course, Lesson
from apps.batches.models import Batch
from apps.enrollments.models import Enrollment, LearningProgress
from apps.institutes.models import Institute, Branch, TenantConfiguration
from apps.payments.models import Vendor, Expense
from apps.communication.models import FAQItem, KnowledgeBaseArticle, SupportTicket, HelpTutorial, Notification
from apps.streaming.models import VideoAsset, VideoProgress
from apps.campus_ops.models import (
    Laboratory, LabEquipment, LabSchedule, LabPracticalRecord, LabMaintenanceLog,
    GrievanceTicket, PurchaseRequest, PurchaseOrder, DeliveryRecord, VendorPayment,
    OfflineSyncNote
)
from apps.campus_ops.services import render_branded_email_html


# ==========================================
# F. LABORATORY MANAGEMENT
# ==========================================
@login_required
def labs_portal_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    can_manage = user.is_superadmin or user.is_teacher_user or user.is_admin_or_staff

    if request.method == 'POST' and can_manage:
        action = request.POST.get('action')
        if action == 'create_lab':
            Laboratory.objects.create(
                institute=inst,
                branch_id=request.POST.get('branch_id') or None,
                name=request.POST.get('name'),
                code=f"LAB-{uuid.uuid4().hex[:5].upper()}",
                lab_type=request.POST.get('lab_type', 'Computer & AI Lab'),
                capacity=int(request.POST.get('capacity') or 30),
                in_charge=user,
            )
            messages.success(request, "Laboratory created.")
        elif action == 'add_equipment':
            LabEquipment.objects.create(
                laboratory_id=request.POST.get('laboratory_id'),
                name=request.POST.get('name'),
                asset_tag=f"EQ-{uuid.uuid4().hex[:6].upper()}",
                quantity=int(request.POST.get('quantity') or 1),
                status=request.POST.get('status', LabEquipment.Status.AVAILABLE),
            )
            messages.success(request, "Lab equipment registered.")
        elif action == 'schedule_lab':
            LabSchedule.objects.create(
                laboratory_id=request.POST.get('laboratory_id'),
                course_id=request.POST.get('course_id') or None,
                batch_id=request.POST.get('batch_id') or None,
                instructor=user,
                session_title=request.POST.get('session_title'),
                scheduled_date=request.POST.get('scheduled_date'),
                start_time=request.POST.get('start_time'),
                end_time=request.POST.get('end_time'),
            )
            messages.success(request, "Lab session scheduled.")
        elif action == 'log_practical':
            LabPracticalRecord.objects.create(
                schedule_id=request.POST.get('schedule_id'),
                student_id=request.POST.get('student_id'),
                experiment_title=request.POST.get('experiment_title'),
                score=Decimal(request.POST.get('score') or '10'),
                attended='attended' in request.POST,
                remarks=request.POST.get('remarks', ''),
            )
            messages.success(request, "Practical record & lab attendance saved.")
        elif action == 'log_maintenance':
            eq = get_object_or_404(LabEquipment, id=request.POST.get('equipment_id'))
            LabMaintenanceLog.objects.create(
                equipment=eq,
                reported_by=user,
                issue_summary=request.POST.get('issue_summary'),
            )
            eq.status = LabEquipment.Status.MAINTENANCE
            eq.save(update_fields=['status'])
            messages.warning(request, f"Maintenance ticket opened for {eq.name}.")
        return redirect('labs_portal')

    labs = Laboratory.objects.prefetch_related('equipment_items').all()
    schedules = LabSchedule.objects.select_related('laboratory', 'course', 'batch', 'instructor').all()[:30]
    practicals = LabPracticalRecord.objects.select_related('schedule', 'student').all()[:40]
    maintenance_logs = LabMaintenanceLog.objects.select_related('equipment').all()[:20]

    return render(request, 'campus_ops/labs.html', {
        'active_menu': 'labs',
        'labs': labs,
        'schedules': schedules,
        'practicals': practicals,
        'maintenance_logs': maintenance_logs,
        'branches': Branch.objects.all(),
        'courses': Course.objects.filter(is_published=True),
        'batches': Batch.objects.all(),
        'students': User.objects.filter(role=User.Roles.STUDENT)[:100] if can_manage else [],
        'can_manage': can_manage,
    })


# ==========================================
# G. STUDENT GRIEVANCE MANAGEMENT
# ==========================================
@login_required
def grievances_portal_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    is_officer = user.is_superadmin or user.role in [
        'INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'PRINCIPAL', 'HOD', 'BRANCH_ADMIN', 'SUPPORT_AGENT', 'HR_MANAGER'
    ]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'submit_grievance':
            g = GrievanceTicket.objects.create(
                institute=inst,
                ticket_code=f"GRV-{uuid.uuid4().hex[:6].upper()}",
                submitted_by=user,
                category=request.POST.get('category', GrievanceTicket.Category.ACADEMIC),
                subject=request.POST.get('subject'),
                description=request.POST.get('description'),
                is_confidential='is_confidential' in request.POST,
            )
            log_audit_action(user, 'GRIEVANCE_SUBMITTED', 'GrievanceTicket', g.ticket_code, g.category, request)
            messages.success(request, f"Grievance {g.ticket_code} submitted confidentially." if g.is_confidential else f"Grievance {g.ticket_code} submitted.")
            return redirect('grievances_portal')

        elif action == 'update_grievance' and is_officer:
            g = get_object_or_404(GrievanceTicket, id=request.POST.get('grievance_id'))
            g.status = request.POST.get('status', GrievanceTicket.Status.INVESTIGATING)
            if request.POST.get('assigned_to_id'):
                g.assigned_to_id = request.POST.get('assigned_to_id')
            g.resolution_notes = request.POST.get('resolution_notes', g.resolution_notes)
            if g.status in (GrievanceTicket.Status.RESOLVED, GrievanceTicket.Status.CLOSED) and not g.resolved_at:
                g.resolved_at = timezone.now()
            g.save()
            Notification.objects.create(
                user=g.submitted_by,
                title=f"Grievance Update ({g.ticket_code})",
                message=f"Status changed to {g.get_status_display()}.",
                link_url="/grievances/"
            )
            messages.success(request, f"Updated grievance {g.ticket_code}.")
            return redirect('grievances_portal')

        elif action == 'rate_resolution':
            g = get_object_or_404(GrievanceTicket, id=request.POST.get('grievance_id'), submitted_by=user)
            g.satisfaction_rating = int(request.POST.get('satisfaction_rating') or 5)
            g.feedback_comment = request.POST.get('feedback_comment', '')
            g.save(update_fields=['satisfaction_rating', 'feedback_comment'])
            messages.success(request, "Thank you for your resolution feedback.")
            return redirect('grievances_portal')

    if is_officer:
        tickets = GrievanceTicket.objects.select_related('submitted_by', 'assigned_to').all()[:60]
    else:
        tickets = GrievanceTicket.objects.filter(submitted_by=user).select_related('assigned_to')

    staff_list = User.objects.filter(is_active=True).exclude(role__in=[User.Roles.STUDENT, User.Roles.PARENT])[:50] if is_officer else []

    return render(request, 'campus_ops/grievances.html', {
        'active_menu': 'grievances',
        'tickets': tickets,
        'categories': GrievanceTicket.Category.choices,
        'is_officer': is_officer,
        'staff_list': staff_list,
    })


# ==========================================
# H. VENDOR & PURCHASE MANAGEMENT
# ==========================================
@login_required
@finance_required
def procurement_portal_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_pr':
            PurchaseRequest.objects.create(
                institute=inst,
                requested_by=user,
                item_name=request.POST.get('item_name'),
                quantity=int(request.POST.get('quantity') or 1),
                estimated_cost=Decimal(request.POST.get('estimated_cost') or '0'),
                justification=request.POST.get('justification', ''),
            )
            messages.success(request, "Purchase request submitted.")
        elif action == 'approve_pr':
            pr = get_object_or_404(PurchaseRequest, id=request.POST.get('pr_id'))
            pr.status = request.POST.get('status', PurchaseRequest.Status.APPROVED)
            pr.approved_by = user
            pr.save()
            messages.success(request, f"Purchase Request #{pr.id} marked {pr.get_status_display()}.")
        elif action == 'issue_po':
            po = PurchaseOrder.objects.create(
                po_number=f"PO-{uuid.uuid4().hex[:6].upper()}",
                purchase_request_id=request.POST.get('pr_id') or None,
                vendor_id=request.POST.get('vendor_id'),
                total_amount=Decimal(request.POST.get('total_amount') or '0'),
                expected_delivery=request.POST.get('expected_delivery') or None,
                issued_by=user,
            )
            messages.success(request, f"Issued Purchase Order {po.po_number}.")
        elif action == 'record_delivery':
            po = get_object_or_404(PurchaseOrder, id=request.POST.get('po_id'))
            DeliveryRecord.objects.create(
                purchase_order=po,
                received_by=user,
                condition_ok='condition_ok' in request.POST,
                challan_number=request.POST.get('challan_number', ''),
                remarks=request.POST.get('remarks', ''),
            )
            po.status = PurchaseOrder.Status.DELIVERED
            po.save(update_fields=['status'])
            messages.success(request, f"Delivery logged for {po.po_number}.")
        elif action == 'record_vendor_payment':
            po = get_object_or_404(PurchaseOrder, id=request.POST.get('po_id'))
            amt = Decimal(request.POST.get('amount_paid') or po.total_amount)
            ref = request.POST.get('payment_reference') or f"VPAY-{uuid.uuid4().hex[:6].upper()}"
            expense = Expense.objects.create(
                institute=inst,
                vendor=po.vendor,
                title=f"PO Settlement {po.po_number} ({po.vendor.name})",
                category=Expense.Category.OTHER,
                amount=amt,
                expense_date=timezone.localdate(),
                reference_number=ref,
                recorded_by=user,
            )
            VendorPayment.objects.create(
                purchase_order=po,
                vendor=po.vendor,
                amount_paid=amt,
                payment_reference=ref,
                linked_expense=expense,
                recorded_by=user,
            )
            po.status = PurchaseOrder.Status.PAID
            po.save(update_fields=['status'])
            messages.success(request, f"Vendor payment ₹{amt} recorded & synced to Finance Expenses.")
        return redirect('procurement_portal')

    return render(request, 'campus_ops/procurement.html', {
        'active_menu': 'procurement',
        'vendors': Vendor.objects.filter(is_active=True),
        'purchase_requests': PurchaseRequest.objects.select_related('requested_by', 'approved_by').all()[:40],
        'purchase_orders': PurchaseOrder.objects.select_related('vendor', 'purchase_request').all()[:40],
        'deliveries': DeliveryRecord.objects.select_related('purchase_order', 'received_by').all()[:30],
        'vendor_payments': VendorPayment.objects.select_related('purchase_order', 'vendor', 'linked_expense').all()[:30],
    })


# ==========================================
# I. CUSTOM INSTITUTE BRANDING STUDIO
# ==========================================
@login_required
def branding_studio_view(request):
    user = request.user
    if not (user.is_superadmin or user.role in ['INSTITUTE_OWNER', 'INSTITUTE_ADMIN']):
        messages.error(request, "Only Institute Owner or Admin can customize branding.")
        return redirect(user.get_dashboard_url())

    inst = getattr(request, 'active_institute', None) or user.institute or Institute.objects.first()
    cfg = None
    if inst:
        cfg, _ = TenantConfiguration.objects.get_or_create(institute=inst)

    if request.method == 'POST' and inst and cfg:
        inst.name = (request.POST.get('institute_name') or inst.name).strip()
        inst.email = (request.POST.get('contact_email') or inst.email).strip()
        inst.phone = (request.POST.get('contact_phone') or inst.phone).strip()
        if request.FILES.get('logo'):
            inst.logo = request.FILES['logo']
        inst.save()

        cfg.primary_color = request.POST.get('primary_color', cfg.primary_color)
        cfg.accent_color = request.POST.get('accent_color', cfg.accent_color)
        cfg.tagline = request.POST.get('tagline', cfg.tagline)
        cfg.custom_domain = request.POST.get('custom_domain', '')
        cfg.default_language = request.POST.get('default_language', cfg.default_language)
        cfg.contact_email = request.POST.get('contact_email', cfg.contact_email)
        cfg.contact_phone = request.POST.get('contact_phone', cfg.contact_phone)
        cfg.certificate_subtitle = request.POST.get('certificate_subtitle', cfg.certificate_subtitle)
        cfg.email_footer_text = request.POST.get('email_footer_text', cfg.email_footer_text)
        cfg.save()
        log_audit_action(user, 'BRANDING_UPDATED', 'Institute', inst.id, f"Updated branding for {inst.name}", request)
        messages.success(request, f"Saved custom branding for {inst.name}!")
        return redirect('branding_studio')

    sample_email_html = render_branded_email_html(
        "Welcome to Your Branded Campus Portal",
        "<p>Dear Student, your admission and enrollment are confirmed.</p>",
        inst
    )
    return render(request, 'campus_ops/branding_studio.html', {
        'active_menu': 'branding',
        'institute': inst,
        'cfg': cfg,
        'sample_email_html': sample_email_html,
    })


# ==========================================
# J. ADVANCED HELP CENTER
# ==========================================
def help_center_view(request):
    user = request.user
    is_agent = user.is_authenticated and (
        user.is_superadmin or user.role in ['INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'SUPPORT_AGENT', 'SUPPORT_STAFF']
    )

    if request.method == 'POST' and user.is_authenticated:
        action = request.POST.get('action')
        if action == 'create_ticket':
            priority = request.POST.get('priority', SupportTicket.Priority.MEDIUM)
            sla_hours = 4 if priority == 'URGENT' else (12 if priority == 'HIGH' else 24)
            t = SupportTicket.objects.create(
                ticket_id=f"TKT-{uuid.uuid4().hex[:6].upper()}",
                user=user,
                category=request.POST.get('category', SupportTicket.Category.GENERAL),
                priority=priority,
                subject=request.POST.get('subject'),
                message=request.POST.get('message'),
                response_deadline=timezone.now() + timezone.timedelta(hours=sla_hours),
            )
            messages.success(request, f"Support ticket {t.ticket_id} opened (SLA: {sla_hours}h).")
            return redirect('help_center')

        elif action == 'update_ticket' and is_agent:
            t = get_object_or_404(SupportTicket, id=request.POST.get('ticket_id'))
            t.status = request.POST.get('status', t.status)
            if request.POST.get('assigned_to_id'):
                t.assigned_to_id = request.POST.get('assigned_to_id')
            t.resolution_notes = request.POST.get('resolution_notes', t.resolution_notes)
            if not t.first_responded_at:
                t.first_responded_at = timezone.now()
            if t.status in (SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED) and not t.resolved_at:
                t.resolved_at = timezone.now()
            t.save()
            messages.success(request, f"Ticket {t.ticket_id} updated.")
            return redirect('help_center')

        elif action == 'create_tutorial' and is_agent:
            HelpTutorial.objects.create(
                title=request.POST.get('title'),
                category=request.POST.get('category', 'Platform Guide'),
                summary=request.POST.get('summary'),
                steps_markdown=request.POST.get('steps_markdown', ''),
                video_asset_id=request.POST.get('video_asset_id') or None,
            )
            messages.success(request, "Tutorial published to Help Center.")
            return redirect('help_center')

    q = (request.GET.get('q') or '').strip()
    faqs = FAQItem.objects.filter(is_published=True)
    kb_articles = KnowledgeBaseArticle.objects.filter(is_published=True)
    tutorials = HelpTutorial.objects.filter(is_published=True).select_related('video_asset')
    if q:
        faqs = faqs.filter(Q(question__icontains=q) | Q(answer__icontains=q))
        kb_articles = kb_articles.filter(Q(title__icontains=q) | Q(content__icontains=q))
        tutorials = tutorials.filter(Q(title__icontains=q) | Q(summary__icontains=q))

    tickets = []
    ticket_stats = {'open': 0, 'resolved': 0, 'breached': 0}
    if user.is_authenticated:
        t_qs = SupportTicket.objects.select_related('user', 'assigned_to').all() if is_agent else SupportTicket.objects.filter(user=user)
        tickets = t_qs[:40]
        ticket_stats['open'] = t_qs.filter(status__in=[SupportTicket.Status.OPEN, SupportTicket.Status.IN_PROGRESS]).count()
        ticket_stats['resolved'] = t_qs.filter(status__in=[SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED]).count()
        ticket_stats['breached'] = t_qs.filter(
            status__in=[SupportTicket.Status.OPEN, SupportTicket.Status.IN_PROGRESS],
            response_deadline__lt=timezone.now()
        ).count()

    return render(request, 'campus_ops/help_center.html', {
        'active_menu': 'help_center',
        'query': q,
        'faqs': faqs[:30],
        'kb_articles': kb_articles[:20],
        'tutorials': tutorials[:20],
        'tickets': tickets,
        'ticket_stats': ticket_stats,
        'is_agent': is_agent,
        'video_assets': VideoAsset.objects.filter(status=VideoAsset.Status.READY)[:30] if is_agent else [],
        'agents_list': User.objects.filter(is_active=True).exclude(role__in=[User.Roles.STUDENT, User.Roles.PARENT])[:40] if is_agent else [],
    })


# ==========================================
# PWA OFFLINE FALLBACK & BACKGROUND SYNC API
# ==========================================
def offline_fallback_view(request):
    return render(request, 'campus_ops/offline.html')


@login_required
def pwa_sync_api(request):
    """
    Conflict-safe background sync endpoint for offline study notes and cached
    non-live learning progress. Never overwrites newer server timestamps.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        return JsonResponse({'error': 'Invalid JSON payload'}, status=400)

    synced_notes = 0
    for note in payload.get('notes', []):
        client_id = str(note.get('id') or '')
        title = (note.get('title') or 'Quick Note')[:200]
        body = (note.get('body') or '').strip()
        ts = parse_datetime(note.get('updated_at') or '') or timezone.now()
        if client_id and body:
            obj, created = OfflineSyncNote.objects.get_or_create(
                user=request.user,
                client_note_id=client_id,
                defaults={'title': title, 'body': body, 'client_updated_at': ts}
            )
            if not created and ts >= obj.client_updated_at:
                obj.title = title
                obj.body = body
                obj.client_updated_at = ts
                obj.save()
            synced_notes += 1

    synced_progress = 0
    for item in payload.get('progress_items', []):
        ts = parse_datetime(item.get('client_updated_at') or '') or timezone.now()
        lesson_id = item.get('lesson_id')
        asset_id = item.get('video_asset_id')
        if lesson_id:
            lesson = Lesson.objects.filter(id=lesson_id).first()
            if lesson:
                enr = Enrollment.objects.filter(user=request.user, course=lesson.section.course).first()
                if enr:
                    lp, _ = LearningProgress.objects.get_or_create(enrollment=enr, lesson=lesson)
                    if item.get('completed') and not lp.is_completed:
                        lp.is_completed = True
                        lp.completed_at = ts
                        lp.save()
                        enr.recalculate_progress()
                    synced_progress += 1
        elif asset_id:
            asset = VideoAsset.objects.filter(id=asset_id).first()
            if asset:
                vp, created = VideoProgress.objects.get_or_create(user=request.user, video_asset=asset)
                pos = int(item.get('position_seconds') or 0)
                if created or not vp.last_watched_at or ts >= vp.last_watched_at:
                    vp.last_position_seconds = max(vp.last_position_seconds, pos)
                    vp.save()
                synced_progress += 1

    return JsonResponse({
        'status': 'synced',
        'synced_notes': synced_notes,
        'synced_progress': synced_progress,
    })
