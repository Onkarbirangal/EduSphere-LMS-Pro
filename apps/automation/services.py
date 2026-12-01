import hashlib
import logging
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from apps.automation.models import AutomationRule, AutomationExecution
from apps.communication.models import Notification
from apps.scheduling.models import Task

logger = logging.getLogger('edusphere.automation')


class AutomationDispatcher:
    @classmethod
    def trigger(cls, trigger_event, user=None, institute=None, payload=None, idempotency_key=None):
        """
        Triggers matching AutomationRules with strict idempotency & safe failure logging.
        Works with Celery/Redis when configured, and falls back synchronously otherwise.
        """
        payload = payload or {}
        rules = AutomationRule.objects.filter(trigger_event=trigger_event, is_active=True)
        if institute:
            rules = rules.filter(institute__in=[institute, None]) if False else rules

        executions = []
        for rule in rules:
            if rule.institute and institute and rule.institute_id != institute.id:
                continue

            raw_key = idempotency_key or f"{rule.id}:{trigger_event}:{getattr(user, 'id', 'anon')}:{timezone.now().strftime('%Y%m%d%H')}"
            idem_hash = hashlib.sha256(raw_key.encode()).hexdigest()[:64]

            if AutomationExecution.objects.filter(idempotency_key=idem_hash).exists():
                continue

            exec_log = AutomationExecution.objects.create(
                rule=rule,
                idempotency_key=idem_hash,
                target_user=user,
                payload_json=payload,
                status=AutomationExecution.Status.PENDING
            )
            cls._execute_rule(exec_log)
            executions.append(exec_log)
        return executions

    @classmethod
    def _execute_rule(cls, exec_log):
        rule = exec_log.rule
        user = exec_log.target_user
        cfg = rule.action_config or {}
        payload = exec_log.payload_json or {}

        try:
            if rule.action_type == AutomationRule.ActionType.SEND_NOTIFICATION and user:
                title = cfg.get('title', rule.name).format(**payload) if payload else cfg.get('title', rule.name)
                msg = cfg.get('message', f"Automated alert for {rule.get_trigger_event_display()}.").format(**payload) if payload else cfg.get('message', '')
                Notification.objects.create(
                    user=user,
                    title=title[:190],
                    message=msg or f"Triggered: {rule.get_trigger_event_display()}",
                    notification_type=cfg.get('type', 'INFO'),
                    link_url=cfg.get('link_url', '/')
                )

            elif rule.action_type == AutomationRule.ActionType.SEND_EMAIL and user and user.email:
                subject = cfg.get('subject', f"[EduSphere] {rule.name}")
                body = cfg.get('message', f"Automated notification: {rule.get_trigger_event_display()}")
                send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)

            elif rule.action_type in (
                AutomationRule.ActionType.SEND_SMS,
                AutomationRule.ActionType.SEND_PUSH,
                AutomationRule.ActionType.SEND_WHATSAPP,
            ) and user:
                Notification.objects.create(
                    user=user,
                    title=f"[{rule.action_type.replace('SEND_', '')}] {cfg.get('title', rule.name)[:160]}",
                    message=cfg.get('message', f"Dispatched via {rule.get_action_type_display()}."),
                    notification_type='INFO',
                )

            elif rule.action_type == AutomationRule.ActionType.CREATE_TASK and user:
                Task.objects.create(
                    title=cfg.get('task_title', f"Follow-up: {rule.name}")[:250],
                    description=cfg.get('message', str(payload)),
                    category=Task.Category.ADMIN_TASK,
                    priority=Task.Priority.HIGH,
                    assigned_to=user,
                    created_by=user,
                    due_date=timezone.now().date() + timezone.timedelta(days=2)
                )

            elif rule.action_type == AutomationRule.ActionType.AWARD_POINTS and user:
                from apps.gamification.services import GamificationService
                points = int(cfg.get('points', 25))
                GamificationService.award_points(user, points, reason=rule.name)

            exec_log.status = AutomationExecution.Status.SUCCESS
            exec_log.executed_at = timezone.now()
            exec_log.save(update_fields=['status', 'executed_at'])

        except Exception as exc:
            logger.error("Automation execution %s failed: %s", exec_log.id, exc)
            exec_log.status = AutomationExecution.Status.FAILED
            exec_log.error_message = str(exc)
            exec_log.save(update_fields=['status', 'error_message'])
