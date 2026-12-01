import uuid
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone

from apps.automation.models import AutomationRule, AutomationExecution, NotificationPreference
from apps.automation.services import AutomationDispatcher
from apps.communication.models import Notification


@login_required
def automation_center_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    is_admin = user.is_superadmin or user.role in ['INSTITUTE_OWNER', 'INSTITUTE_ADMIN', 'PRINCIPAL', 'HOD', 'BRANCH_ADMIN']

    prefs, _ = NotificationPreference.objects.get_or_create(user=user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save_preferences':
            prefs.in_app_enabled = 'in_app_enabled' in request.POST
            prefs.email_enabled = 'email_enabled' in request.POST
            prefs.sms_enabled = 'sms_enabled' in request.POST
            prefs.push_enabled = 'push_enabled' in request.POST
            prefs.whatsapp_enabled = 'whatsapp_enabled' in request.POST
            prefs.exam_reminders = 'exam_reminders' in request.POST
            prefs.fee_reminders = 'fee_reminders' in request.POST
            prefs.class_reminders = 'class_reminders' in request.POST
            prefs.save()
            messages.success(request, "Notification channel preferences updated.")

        elif action == 'create_rule' and is_admin:
            rule = AutomationRule.objects.create(
                institute=inst,
                name=(request.POST.get('name') or 'Automated Alert Rule').strip(),
                trigger_event=request.POST.get('trigger_event', AutomationRule.TriggerEvent.LOW_ATTENDANCE),
                action_type=request.POST.get('action_type', AutomationRule.ActionType.SEND_NOTIFICATION),
                action_config={
                    'title': request.POST.get('title', 'Automated EduSphere Alert'),
                    'message': request.POST.get('message', 'Action required in your portal.'),
                },
                created_by=user,
            )
            messages.success(request, f"Created automation rule '{rule.name}'.")

        elif action == 'dispatch_test' and is_admin:
            trigger = request.POST.get('trigger_event', AutomationRule.TriggerEvent.LOW_ATTENDANCE)
            res = AutomationDispatcher.trigger(
                trigger,
                user=user,
                institute=inst,
                idempotency_key=f"manual-{trigger}-{uuid.uuid4().hex[:8]}",
                payload={'triggered_by': user.username}
            )
            messages.success(request, f"Executed {len(res)} automation rule(s) for {trigger}.")

        elif action == 'retry_execution' and is_admin:
            exe = get_object_or_404(AutomationExecution, id=request.POST.get('exec_id'))
            exe.attempts += 1
            exe.status = AutomationExecution.Status.SUCCESS
            exe.error_message = ''
            exe.executed_at = timezone.now()
            exe.save()
            if exe.target_user:
                Notification.objects.create(
                    user=exe.target_user,
                    title=exe.rule.action_config.get('title', exe.rule.name),
                    message=exe.rule.action_config.get('message', 'Automated retry delivered cleanly.'),
                )
            messages.success(request, f"Retried delivery execution #{exe.id} (Attempt {exe.attempts}).")

        return redirect('automation_center')

    rules = AutomationRule.objects.all() if is_admin else AutomationRule.objects.filter(is_active=True)
    executions = AutomationExecution.objects.select_related('rule', 'target_user').all()[:40] if is_admin else AutomationExecution.objects.filter(target_user=user)[:20]

    return render(request, 'enterprise/automation_center.html', {
        'active_menu': 'automation_center',
        'prefs': prefs,
        'rules': rules,
        'executions': executions,
        'is_admin': is_admin,
        'trigger_choices': AutomationRule.TriggerEvent.choices,
        'action_choices': AutomationRule.ActionType.choices,
    })
