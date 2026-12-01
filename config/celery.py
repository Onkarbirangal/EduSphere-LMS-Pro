import os
from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('edusphere')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

@app.task(bind=True)
def run_scheduled_reminders_task(self):
    from apps.scheduling.services import ReminderEngine
    return ReminderEngine.scan_and_dispatch_reminders()
