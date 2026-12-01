from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.scheduling.services import ReminderEngine, SchedulingConflictDetector
from apps.scheduling.models import ClassSession, Task, ScheduleConflict

class Command(BaseCommand):
    help = "Runs the automated background tracking, conflict audit, and reminder dispatcher engine"

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Starting EduSphere Automated Scheduling Engine..."))

        # 1. Dispatch Reminders
        dispatched_count = ReminderEngine.scan_and_dispatch_reminders()
        self.stdout.write(self.style.SUCCESS(f"Dispatched {dispatched_count} automated reminders."))

        # 2. Overdue Tasks Scanner
        today = timezone.now().date()
        overdue_updated = 0
        for task in Task.objects.filter(due_date__lt=today).exclude(status__in=[Task.Status.COMPLETED, Task.Status.CANCELLED]):
            if task.check_and_update_overdue():
                overdue_updated += 1
        self.stdout.write(self.style.SUCCESS(f"Updated {overdue_updated} tasks to OVERDUE status."))

        # 3. Schedule Conflict Audit
        active_sessions = ClassSession.objects.filter(
            session_date__gte=today,
            status=ClassSession.Status.SCHEDULED
        )
        conflicts_found = 0
        for session in active_sessions:
            has_conflict, conflicts = SchedulingConflictDetector.check_conflicts(
                teacher=session.teacher,
                session_date=session.session_date,
                start_time=session.start_time,
                end_time=session.end_time,
                classroom=session.classroom,
                batch=session.batch,
                exclude_session_id=session.id
            )
            if has_conflict:
                for conf in conflicts:
                    _, created = ScheduleConflict.objects.get_or_create(
                        session_a=session,
                        conflict_type=conf['type'],
                        defaults={
                            'description': conf['description'],
                            'session_b': conf.get('session_conflict'),
                            'teacher': conf.get('teacher'),
                            'classroom': conf.get('classroom'),
                            'batch': conf.get('batch')
                        }
                    )
                    if created:
                        conflicts_found += 1

        self.stdout.write(self.style.SUCCESS(f"Audit completed: {conflicts_found} new conflict alarm(s) logged."))
        self.stdout.write(self.style.SUCCESS("EduSphere Automated Scheduling Engine run finished successfully."))
