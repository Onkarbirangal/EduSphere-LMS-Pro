import json
import uuid
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.db import connection
from django.db.models import Sum, Count, Q
from django.views.decorators.csrf import csrf_exempt

from apps.accounts.models import (
    User, CustomRole, RolePermission, AuditLog, LoginHistory,
    UserSession, ParentStudentRelationship, StudentAdmission,
    StudentDisciplinaryRecord, StudentTransferLog, StudentProfile
)
from apps.accounts.services import (
    superadmin_required, hr_required, placement_required,
    finance_required, log_audit_action
)
from apps.institutes.models import Institute, Branch, TenantConfiguration, InstituteSubscription
from apps.courses.models import Course, LearningPath, CourseBundle
from apps.batches.models import Batch, BatchStudent
from apps.enrollments.models import Enrollment
from apps.payments.models import PaymentOrder, Invoice, Refund, Vendor, Expense, PaymentReconciliation
from apps.payments.services import RazorpayService
from apps.hr.models import Department, Designation, StaffProfile, TeacherPayroll, EmployeePerformanceReview
from apps.hr.services import generate_payslip_pdf
from apps.placement.models import PlacementCompany, JobListing, JobApplication, InterviewSchedule
from apps.gamification.models import Badge, StudentAchievement, WeeklyChallenge, RewardTransaction, GamificationRule, LearningActivity
from apps.communication.models import MessageThread, Message, UserBlock, FAQItem, KnowledgeBaseArticle, Notification
from apps.automation.models import AutomationRule, AutomationExecution
from apps.automation.services import AutomationDispatcher
from apps.ai_assistant.models import AIProviderConfig, AIUsageLog
from apps.scheduling.models import ScheduledJobLog
from apps.live_classes.models import LiveClass, LivePoll, LivePollVote, LiveQNA, RecordingConsentLog, ClassFeedback
from apps.live_classes.services import LiveClassroomProviderService


# ==========================================
# LANGUAGE, PRIVACY & TENANT SWITCHING
# ==========================================
def set_language_view(request, lang_code):
    from django.conf import settings
    from django.utils import translation
    from apps.portal.localization import SUPPORTED_LANGUAGES

    if lang_code in SUPPORTED_LANGUAGES:
        request.session['edusphere_lang'] = lang_code
        translation.activate(lang_code)
        if request.user.is_authenticated:
            prof = getattr(request.user, 'profile', None)
            if prof:
                prof.language_preference = lang_code
                prof.save(update_fields=['language_preference'])
        response = redirect(request.META.get('HTTP_REFERER') or 'portal_dispatch')
        response.set_cookie(settings.LANGUAGE_COOKIE_NAME, lang_code)
        return response
    return redirect(request.META.get('HTTP_REFERER') or 'portal_dispatch')


@login_required
def privacy_center_view(request):
    user = request.user
    sessions = UserSession.objects.filter(user=user, is_active=True)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'export_data':
            user.data_export_requested_at = timezone.now()
            user.save(update_fields=['data_export_requested_at'])
            export_payload = {
                'username': user.username,
                'email': user.email,
                'full_name': user.get_full_name(),
                'role': user.get_role_display(),
                'enrollments': list(Enrollment.objects.filter(user=user).values('course__title', 'status', 'completion_percentage')),
                'payments': list(PaymentOrder.objects.filter(user=user).values('order_id', 'amount', 'status', 'created_at')),
            }
            resp = HttpResponse(json.dumps(export_payload, default=str, indent=2), content_type='application/json')
            resp['Content-Disposition'] = f'attachment; filename="edusphere_data_{user.username}.json"'
            return resp
        elif action == 'revoke_session':
            sid = request.POST.get('session_id')
            UserSession.objects.filter(id=sid, user=user).update(is_active=False)
            messages.success(request, "Session revoked.")
        elif action == 'toggle_2fa':
            user.two_factor_enabled = not user.two_factor_enabled
            user.save(update_fields=['two_factor_enabled'])
            log_audit_action(user, '2FA_TOGGLED', 'User', user.id, f"two_factor_enabled={user.two_factor_enabled}", request)
            messages.success(request, f"Two-Factor Authentication {'enabled' if user.two_factor_enabled else 'disabled'}.")
        elif action == 'request_deletion':
            user.deletion_requested_at = timezone.now()
            user.save(update_fields=['deletion_requested_at'])
            log_audit_action(user, 'ACCOUNT_DELETION_REQUESTED', 'User', user.id, 'User requested GDPR/retention deletion', request)
            messages.warning(request, "Account deletion request logged subject to academic & financial retention policy.")
        return redirect('privacy_center')

    return render(request, 'enterprise/privacy_center.html', {'active_menu': 'privacy', 'sessions': sessions})


# ==========================================
# ADMIN CONTROL CENTER & SYSTEM HEALTH
# ==========================================
@login_required
@superadmin_required
def admin_control_center_view(request):
    institutes = Institute.objects.prefetch_related('saas_subscription', 'config').all()
    active_inst = getattr(request, 'active_institute', None) or institutes.first()
    custom_roles = CustomRole.objects.prefetch_related('permissions').all()
    ai_cfg = AIProviderConfig.objects.filter(institute__isnull=True).first()
    recent_audits = AuditLog.objects.select_related('user').all()[:15]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'switch_tenant' and request.user.is_superadmin:
            request.session['active_institute_id'] = int(request.POST.get('institute_id'))
            messages.success(request, "Switched active SaaS tenant workspace.")
        elif action == 'update_subscription' and active_inst:
            plan = request.POST.get('plan_tier')
            cycle = request.POST.get('billing_cycle', 'MONTHLY')
            sub, _ = InstituteSubscription.objects.get_or_create(
                institute=active_inst,
                defaults={'start_date': timezone.now().date(), 'end_date': timezone.now().date() + timezone.timedelta(days=30)}
            )
            limits_map = {
                'FREE': (50, 5, 1, 1024, 0),
                'STARTER': (250, 25, 2, 5120, 2499),
                'PROFESSIONAL': (1000, 100, 10, 20480, 4999),
                'ENTERPRISE': (10000, 1000, 100, 102400, 14999),
            }
            u_lim, c_lim, b_lim, s_lim, price = limits_map.get(plan, limits_map['PROFESSIONAL'])
            sub.plan_tier = plan
            sub.billing_cycle = cycle
            sub.max_users, sub.max_courses, sub.max_branches, sub.max_storage_mb, sub.price_amount = u_lim, c_lim, b_lim, s_lim, price
            sub.status = InstituteSubscription.Status.ACTIVE
            sub.save()
            log_audit_action(request.user, 'SAAS_PLAN_UPDATED', 'InstituteSubscription', sub.id, f"Upgraded {active_inst.name} to {plan}", request)
            messages.success(request, f"Updated {active_inst.name} to {sub.get_plan_tier_display()}.")
        elif action == 'update_tenant_config' and active_inst:
            cfg, _ = TenantConfiguration.objects.get_or_create(institute=active_inst)
            cfg.primary_color = request.POST.get('primary_color', '#2563eb')
            cfg.default_language = request.POST.get('default_language', 'en')
            cfg.ai_enabled = 'ai_enabled' in request.POST
            cfg.maintenance_mode = 'maintenance_mode' in request.POST
            cfg.gstin = request.POST.get('gstin', '')
            cfg.save()
            messages.success(request, "Tenant configuration saved.")
        elif action == 'create_custom_role':
            name = request.POST.get('role_name')
            module = request.POST.get('module_name', 'courses')
            if name:
                role = CustomRole.objects.create(
                    name=name,
                    slug=f"{name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:4]}",
                    institute=active_inst,
                )
                RolePermission.objects.create(
                    role=role,
                    module_name=module,
                    can_read='can_read' in request.POST,
                    can_write='can_write' in request.POST,
                    can_update='can_update' in request.POST,
                    can_delete='can_delete' in request.POST,
                )
                messages.success(request, f"Custom role '{name}' created with {module} permissions.")
        elif action == 'suspend_user':
            uid = request.POST.get('user_id')
            reason = request.POST.get('reason', 'Policy Violation')
            target = get_object_or_404(User, id=uid)
            target.is_suspended = not target.is_suspended
            target.suspension_reason = reason if target.is_suspended else ''
            target.save()
            messages.warning(request, f"User {target.username} suspension toggled: {target.is_suspended}")
        return redirect('admin_control_center')

    context = {
        'active_menu': 'control_center',
        'institutes': institutes,
        'active_inst': active_inst,
        'custom_roles': custom_roles,
        'ai_cfg': ai_cfg,
        'recent_audits': recent_audits,
        'users': User.objects.all()[:25],
        'quota_status': active_inst.saas_subscription.check_limits() if active_inst and hasattr(active_inst, 'saas_subscription') else None,
    }
    return render(request, 'enterprise/control_center.html', context)


@login_required
@superadmin_required
def system_health_view(request):
    db_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        db_ok = False

    ai_failures = AIUsageLog.objects.filter(status=AIUsageLog.Status.FAILED)[:10]
    ai_total_tokens = AIUsageLog.objects.aggregate(total=Sum('total_tokens'))['total'] or 0
    job_logs = ScheduledJobLog.objects.all()[:10]
    automation_rules = AutomationRule.objects.all()
    automation_execs = AutomationExecution.objects.select_related('rule', 'target_user').all()[:15]
    failed_payments = PaymentOrder.objects.filter(status=PaymentOrder.Status.FAILED)[:10]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_rule':
            AutomationRule.objects.create(
                name=request.POST.get('name'),
                trigger_event=request.POST.get('trigger_event'),
                action_type=request.POST.get('action_type'),
                action_config={'title': request.POST.get('name'), 'message': request.POST.get('message', 'Automated alert triggered.')},
                created_by=request.user
            )
            messages.success(request, "Automation rule added.")
        elif action == 'test_trigger':
            event = request.POST.get('trigger_event', 'STUDENT_REGISTERED')
            execs = AutomationDispatcher.trigger(event, user=request.user, payload={'course': 'Demo Track'}, idempotency_key=f"manual-test-{uuid.uuid4().hex[:8]}")
            messages.info(request, f"Triggered {len(execs)} automation execution(s) for {event}.")
        return redirect('system_health')

    context = {
        'active_menu': 'system_health',
        'db_ok': db_ok,
        'ai_failures': ai_failures,
        'ai_total_tokens': ai_total_tokens,
        'job_logs': job_logs,
        'automation_rules': automation_rules,
        'automation_execs': automation_execs,
        'failed_payments': failed_payments,
        'trigger_choices': AutomationRule.TriggerEvent.choices,
        'action_choices': AutomationRule.ActionType.choices,
        'recent_audits': AuditLog.objects.select_related('user').all()[:12],
    }
    return render(request, 'enterprise/system_health.html', context)


# ==========================================
# FINANCE & ACCOUNTING 2.0 + RAZORPAY WEBHOOK
# ==========================================
@csrf_exempt
def razorpay_webhook_view(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    sig = request.META.get('HTTP_X_RAZORPAY_SIGNATURE', '')
    ok, msg = RazorpayService.verify_webhook(request.body, sig)
    return JsonResponse({'verified': ok, 'message': msg}, status=200 if ok else 400)


@login_required
@finance_required
def finance_dashboard_view(request):
    from apps.payments.models import FeeInstallment, BudgetAllocation
    revenue_total = PaymentOrder.objects.filter(status=PaymentOrder.Status.SUCCESS).aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
    expenses_total = Expense.objects.aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
    net_balance = revenue_total - expenses_total

    vendors = Vendor.objects.all()
    expenses = Expense.objects.select_related('vendor', 'branch').all()[:20]
    refunds = Refund.objects.select_related('payment', 'payment__user').all()[:20]
    reconciliations = PaymentReconciliation.objects.select_related('payment').all()[:20]
    budgets = BudgetAllocation.objects.all()[:15]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_expense':
            Expense.objects.create(
                institute=getattr(request, 'active_institute', None),
                title=request.POST.get('title'),
                category=request.POST.get('category'),
                amount=Decimal(request.POST.get('amount', '0')),
                expense_date=request.POST.get('expense_date') or timezone.now().date(),
                vendor_id=request.POST.get('vendor_id') or None,
                recorded_by=request.user
            )
            messages.success(request, "Expense recorded successfully.")
        elif action == 'add_vendor':
            Vendor.objects.create(
                institute=getattr(request, 'active_institute', None),
                name=request.POST.get('name'),
                category=request.POST.get('category', 'Services'),
                email=request.POST.get('email', ''),
                gst_number=request.POST.get('gst_number', '')
            )
            messages.success(request, "Vendor added.")
        elif action == 'add_budget':
            BudgetAllocation.objects.create(
                institute=getattr(request, 'active_institute', None),
                department_name=request.POST.get('department_name', 'Academics'),
                category=request.POST.get('category', Expense.Category.INFRASTRUCTURE),
                fiscal_year=request.POST.get('fiscal_year', '2026-2027'),
                allocated_amount=Decimal(request.POST.get('allocated_amount', '50000')),
                created_by=request.user,
            )
            messages.success(request, "Department budget allocation created.")
        elif action == 'apply_late_fees':
            fee_amt = Decimal(request.POST.get('late_fee_amount', '250'))
            overdue_qs = FeeInstallment.objects.filter(
                status__in=[FeeInstallment.Status.PENDING, FeeInstallment.Status.PARTIAL],
                due_date__lt=timezone.localdate(),
                late_fee_applied=Decimal('0.00'),
            )
            cnt = overdue_qs.update(status=FeeInstallment.Status.OVERDUE, late_fee_applied=fee_amt)
            messages.warning(request, f"Assessed ₹{fee_amt} late fee on {cnt} overdue installment(s).")
        elif action == 'process_refund':
            refund = get_object_or_404(Refund, id=request.POST.get('refund_id'))
            approve = request.POST.get('decision') == 'approve'
            RazorpayService.process_refund(refund, request.user, approve=approve)
            messages.success(request, f"Refund #{refund.refund_id} updated.")
        return redirect('finance_dashboard')

    budget_rows = []
    for b in budgets:
        spent = Expense.objects.filter(category=b.category).aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
        budget_rows.append({'budget': b, 'spent': spent, 'remaining': b.allocated_amount - spent})

    cashbook_inflows = PaymentOrder.objects.filter(status=PaymentOrder.Status.SUCCESS).order_by('-created_at')[:10]

    context = {
        'active_menu': 'finance',
        'revenue_total': revenue_total,
        'expenses_total': expenses_total,
        'net_balance': net_balance,
        'vendors': vendors,
        'expenses': expenses,
        'refunds': refunds,
        'reconciliations': reconciliations,
        'budget_rows': budget_rows,
        'cashbook_inflows': cashbook_inflows,
        'overdue_count': FeeInstallment.objects.filter(status=FeeInstallment.Status.OVERDUE).count(),
        'expense_categories': Expense.Category.choices,
    }
    return render(request, 'enterprise/finance_dashboard.html', context)


# ==========================================
# HR & PAYROLL MANAGEMENT
# ==========================================
@login_required
@hr_required
def hr_dashboard_view(request):
    from apps.scheduling.models import LeaveRequest
    departments = Department.objects.all()
    staff_list = StaffProfile.objects.select_related('user', 'department', 'designation').all()
    payrolls = TeacherPayroll.objects.select_related('employee', 'institute').all()[:20]
    reviews = EmployeePerformanceReview.objects.select_related('employee', 'reviewer').all()[:10]
    all_staff_users = User.objects.filter(is_active=True).exclude(role=User.Roles.STUDENT).exclude(role=User.Roles.PARENT)
    leave_requests = LeaveRequest.objects.select_related('user', 'substitute_teacher', 'reviewed_by').all()[:20]
    teachers_pool = User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER], is_active=True)[:50]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_payroll':
            emp = get_object_or_404(User, id=request.POST.get('employee_id'))
            inst = emp.institute or getattr(request, 'active_institute', None) or Institute.objects.first()
            TeacherPayroll.objects.update_or_create(
                employee=emp,
                month=int(request.POST.get('month', timezone.now().month)),
                year=int(request.POST.get('year', timezone.now().year)),
                defaults={
                    'institute': inst,
                    'basic_pay': Decimal(request.POST.get('basic_pay', '40000')),
                    'allowances': Decimal(request.POST.get('allowances', '5000')),
                    'incentives': Decimal(request.POST.get('incentives', '2500')),
                    'deductions': Decimal(request.POST.get('deductions', '1500')),
                    'status': TeacherPayroll.Status.PAID,
                    'paid_on': timezone.now().date(),
                    'transaction_ref': f"SAL-{uuid.uuid4().hex[:8].upper()}"
                }
            )
            messages.success(request, f"Payroll & Payslip generated for {emp.username}.")
        elif action == 'create_department':
            inst = getattr(request, 'active_institute', None) or Institute.objects.first()
            Department.objects.create(
                institute=inst,
                name=request.POST.get('name'),
                code=request.POST.get('code', f"DPT-{uuid.uuid4().hex[:4].upper()}")
            )
            messages.success(request, "Department created.")
        elif action == 'decide_leave':
            lr = get_object_or_404(LeaveRequest, id=request.POST.get('leave_id'))
            lr.status = request.POST.get('status', LeaveRequest.Status.APPROVED)
            sub_id = request.POST.get('substitute_teacher_id')
            if sub_id:
                lr.substitute_teacher_id = sub_id
            lr.reviewed_by = request.user
            lr.admin_remarks = request.POST.get('admin_remarks', '')
            lr.save()
            Notification.objects.create(
                user=lr.user,
                title=f"Leave Request {lr.get_status_display()}",
                message=f"Dates: {lr.start_date} to {lr.end_date}.",
                link_url="/teacher/schedule/"
            )
            messages.success(request, f"Updated leave request for {lr.user.username}.")
        return redirect('hr_dashboard')

    context = {
        'active_menu': 'hr_payroll',
        'departments': departments,
        'staff_list': staff_list,
        'payrolls': payrolls,
        'reviews': reviews,
        'all_staff_users': all_staff_users,
        'leave_requests': leave_requests,
        'teachers_pool': teachers_pool,
    }
    return render(request, 'enterprise/hr_dashboard.html', context)


@login_required
def download_payslip_pdf_view(request, payroll_id):
    payroll = get_object_or_404(TeacherPayroll, id=payroll_id)
    if not (request.user.is_superadmin or request.user.role == User.Roles.HR_MANAGER or request.user == payroll.employee):
        messages.error(request, "Access denied.")
        return redirect('home')
    buf = generate_payslip_pdf(payroll)
    resp = HttpResponse(buf.getvalue(), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="payslip_{payroll.employee.username}_{payroll.month}_{payroll.year}.pdf"'
    return resp


# ==========================================
# PLACEMENT & CAREER PORTAL
# ==========================================
@login_required
def placement_portal_view(request):
    from apps.placement.models import CareerProfile
    companies = PlacementCompany.objects.all()
    jobs = JobListing.objects.select_related('company').filter(is_open=True)
    my_applications = JobApplication.objects.filter(student=request.user).select_related('job', 'job__company')
    all_applications = JobApplication.objects.select_related('job', 'job__company', 'student').all()[:25] if (request.user.is_superadmin or request.user.role == User.Roles.PLACEMENT_OFFICER) else []
    interviews = InterviewSchedule.objects.select_related('application', 'application__job', 'application__student').all()[:15]
    career_profile, _ = CareerProfile.objects.get_or_create(student=request.user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save_career_profile':
            career_profile.headline = (request.POST.get('headline') or career_profile.headline).strip()
            career_profile.skills = (request.POST.get('skills') or career_profile.skills).strip()
            career_profile.preferred_roles = (request.POST.get('preferred_roles') or career_profile.preferred_roles).strip()
            career_profile.summary = (request.POST.get('summary') or '').strip()
            career_profile.projects_summary = (request.POST.get('projects_summary') or '').strip()
            career_profile.certifications_summary = (request.POST.get('certifications_summary') or '').strip()
            if request.FILES.get('resume_file'):
                career_profile.resume_file = request.FILES['resume_file']
            career_profile.save()
            messages.success(request, "Career profile & resume details saved.")
        elif action == 'apply_job':
            job = get_object_or_404(JobListing, id=request.POST.get('job_id'))
            app, created = JobApplication.objects.get_or_create(
                job=job,
                student=request.user,
                defaults={
                    'cover_note': request.POST.get('cover_note', ''),
                    'resume_file': request.FILES.get('resume_file')
                }
            )
            messages.success(request, f"Application submitted for {job.title} at {job.company.name}!" if created else "You already applied for this role.")
        elif action == 'post_job' and (request.user.is_superadmin or request.user.role == User.Roles.PLACEMENT_OFFICER):
            comp = get_object_or_404(PlacementCompany, id=request.POST.get('company_id'))
            JobListing.objects.create(
                company=comp,
                institute=getattr(request, 'active_institute', None),
                title=request.POST.get('title'),
                job_type=request.POST.get('job_type', 'FULL_TIME'),
                location=request.POST.get('location', 'Hybrid'),
                package_ctc=request.POST.get('package_ctc', '6.0 LPA'),
                skills_required=request.POST.get('skills_required', 'Python, Django, SQL'),
                application_deadline=request.POST.get('deadline') or (timezone.now().date() + timezone.timedelta(days=30)),
                posted_by=request.user
            )
            messages.success(request, "Job listing published.")
        elif action == 'update_application' and (request.user.is_superadmin or request.user.role == User.Roles.PLACEMENT_OFFICER):
            app = get_object_or_404(JobApplication, id=request.POST.get('application_id'))
            app.status = request.POST.get('status')
            app.save()
            messages.success(request, f"Application status updated to {app.get_status_display()}.")
        return redirect('placement_portal')

    context = {
        'active_menu': 'placement',
        'companies': companies,
        'jobs': jobs,
        'my_applications': my_applications,
        'all_applications': all_applications,
        'interviews': interviews,
        'career_profile': career_profile,
        'is_officer': request.user.is_superadmin or request.user.role == User.Roles.PLACEMENT_OFFICER,
    }
    return render(request, 'enterprise/placement_portal.html', context)


# ==========================================
# GAMIFICATION & LEADERBOARD
# ==========================================
@login_required
def gamification_portal_view(request):
    from apps.gamification.services import GamificationService
    profile = getattr(request.user, 'student_profile', None)
    points = profile.gamification_points if profile else 100
    level_info = GamificationService.get_level_info(points)

    leaderboard = StudentProfile.objects.select_related('user').order_by('-gamification_points')[:10]
    my_achievements = StudentAchievement.objects.filter(student=request.user).select_related('badge')
    all_badges = Badge.objects.filter(is_active=True)
    challenges = WeeklyChallenge.objects.filter(is_active=True)
    transactions = RewardTransaction.objects.filter(user=request.user)[:10]

    context = {
        'active_menu': 'gamification',
        'points': points,
        'level_info': level_info,
        'leaderboard': leaderboard,
        'my_achievements': my_achievements,
        'all_badges': all_badges,
        'challenges': challenges,
        'transactions': transactions,
    }
    return render(request, 'enterprise/gamification.html', context)


# ==========================================
# COMMUNICATION 2.0, THREADS, KB & FAQ
# ==========================================
@login_required
def messaging_hub_view(request):
    threads = MessageThread.objects.filter(participants=request.user).prefetch_related('participants', 'messages')
    active_thread = threads.first()
    tid = request.GET.get('thread')
    if tid:
        active_thread = MessageThread.objects.filter(id=tid, participants=request.user).first() or active_thread

    faqs = FAQItem.objects.filter(is_published=True)
    kb_articles = KnowledgeBaseArticle.objects.filter(is_published=True)
    potential_peers = User.objects.filter(is_active=True).exclude(id=request.user.id)[:30]

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'start_thread':
            peer = get_object_or_404(User, id=request.POST.get('peer_id'))
            blocked = UserBlock.objects.filter(Q(blocker=peer, blocked=request.user) | Q(blocker=request.user, blocked=peer)).exists()
            if blocked:
                messages.error(request, "Cannot start conversation due to block policy.")
            else:
                t = MessageThread.objects.create(
                    title=request.POST.get('title') or f"Chat: {request.user.username} & {peer.username}",
                    thread_type=request.POST.get('thread_type', 'DIRECT')
                )
                t.participants.add(request.user, peer)
                Message.objects.create(thread=t, sender=request.user, body=request.POST.get('body', 'Hello!'))
                messages.success(request, "Conversation started.")
                return redirect(f"/messages-hub/?thread={t.id}")
        elif action == 'send_message' and active_thread:
            body = (request.POST.get('body') or '').strip()
            if body:
                Message.objects.create(thread=active_thread, sender=request.user, body=body)
                active_thread.save()
                return redirect(f"/messages-hub/?thread={active_thread.id}")
        elif action == 'flag_message':
            msg = get_object_or_404(Message, id=request.POST.get('message_id'))
            msg.is_flagged_abuse = True
            msg.abuse_reason = request.POST.get('reason', 'Reported by user')
            msg.save()
            messages.warning(request, "Message flagged for moderator review.")
        elif action == 'block_user':
            peer = get_object_or_404(User, id=request.POST.get('peer_id'))
            UserBlock.objects.get_or_create(blocker=request.user, blocked=peer, defaults={'reason': 'User muted/blocked'})
            messages.info(request, f"Blocked {peer.username}.")
        elif action == 'unblock_user':
            UserBlock.objects.filter(blocker=request.user, blocked_id=request.POST.get('peer_id')).delete()
            messages.info(request, "User unblocked.")
        elif action == 'moderate_message' and (request.user.is_superadmin or request.user.is_teacher_user or request.user.is_admin_or_staff):
            msg = get_object_or_404(Message, id=request.POST.get('message_id'))
            if request.POST.get('decision') == 'delete':
                msg.is_deleted_by_mod = True
                msg.body = "[Removed by Community Moderator]"
            msg.is_flagged_abuse = False
            msg.save()
            messages.success(request, "Community moderation action applied.")
        return redirect('messaging_hub')

    is_moderator = request.user.is_superadmin or request.user.is_teacher_user or request.user.is_admin_or_staff
    flagged_messages = Message.objects.filter(is_flagged_abuse=True, is_deleted_by_mod=False).select_related('sender', 'thread')[:20] if is_moderator else []
    my_blocks = UserBlock.objects.filter(blocker=request.user).select_related('blocked')

    context = {
        'active_menu': 'messages',
        'threads': threads,
        'active_thread': active_thread,
        'faqs': faqs,
        'kb_articles': kb_articles,
        'potential_peers': potential_peers,
        'is_moderator': is_moderator,
        'flagged_messages': flagged_messages,
        'my_blocks': my_blocks,
    }
    return render(request, 'enterprise/messaging_hub.html', context)


# ==========================================
# STUDENT ID CARD (QR) & ADMISSIONS
# ==========================================
@login_required
def student_id_card_view(request):
    profile = getattr(request.user, 'student_profile', None)
    return render(request, 'enterprise/student_id_card.html', {'active_menu': 'student_dashboard', 'student_profile': profile})


@login_required
def admissions_portal_view(request):
    admissions = StudentAdmission.objects.select_related('student', 'institute', 'target_course', 'target_batch').all()
    if not (request.user.is_superadmin or request.user.is_admin_or_staff):
        admissions = admissions.filter(student=request.user)

    if request.method == 'POST' and (request.user.is_superadmin or request.user.is_admin_or_staff):
        action = request.POST.get('action')
        if action == 'approve_admission':
            adm = get_object_or_404(StudentAdmission, id=request.POST.get('admission_id'))
            adm.status = StudentAdmission.Status.ONBOARDED
            adm.onboarding_completed = True
            adm.documents_verified = True
            adm.reviewed_by = request.user
            adm.reviewed_at = timezone.now()
            adm.save()
            if adm.target_course:
                Enrollment.objects.get_or_create(user=adm.student, course=adm.target_course, defaults={'batch': adm.target_batch})
            messages.success(request, f"Admission #{adm.application_number} approved and student enrolled.")
        elif action == 'transfer_batch':
            student = get_object_or_404(User, id=request.POST.get('student_id'))
            to_batch = get_object_or_404(Batch, id=request.POST.get('to_batch_id'))
            from_batch = Batch.objects.filter(id=request.POST.get('from_batch_id')).first() if request.POST.get('from_batch_id') else None
            if from_batch:
                BatchStudent.objects.filter(batch=from_batch, student=student).update(is_active=False)
            BatchStudent.objects.update_or_create(batch=to_batch, student=student, defaults={'is_active': True})
            StudentTransferLog.objects.create(
                student=student, from_batch=from_batch, to_batch=to_batch,
                transferred_by=request.user, reason=request.POST.get('reason', 'Batch Upgrade / Transfer'),
                is_promotion='is_promotion' in request.POST
            )
            messages.success(request, f"Transferred {student.username} to batch {to_batch.name}.")
        return redirect('admissions_portal')

    context = {
        'active_menu': 'admissions',
        'admissions': admissions,
        'batches': Batch.objects.all(),
        'students': User.objects.filter(role=User.Roles.STUDENT),
        'is_admin': request.user.is_superadmin or request.user.is_admin_or_staff,
    }
    return render(request, 'enterprise/admissions.html', context)
