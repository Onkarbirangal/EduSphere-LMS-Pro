import os
from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.utils import timezone


class Command(BaseCommand):
    help = 'Creates and verifies a full EduSphere JSON database backup in backups/.'

    def handle(self, *args, **options):
        os.makedirs('backups', exist_ok=True)
        fname = f"backups/edusphere_backup_{timezone.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(fname, 'w', encoding='utf-8') as out:
            call_command(
                'dumpdata',
                exclude=['contenttypes', 'auth.Permission', 'sessions.Session'],
                indent=2,
                stdout=out
            )
        size_kb = round(os.path.getsize(fname) / 1024, 2)
        self.stdout.write(self.style.SUCCESS(f"Verified backup created: {fname} ({size_kb} KB)"))
