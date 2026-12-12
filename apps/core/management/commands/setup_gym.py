from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.membership.services import ensure_default_plans
from apps.settings_app.models import GymSettings
from apps.whatsapp.services import ensure_templates


class Command(BaseCommand):
    help = "Create the cache table, gym profile, default plans and WhatsApp template settings."

    def handle(self, *args, **options):
        call_command("createcachetable")
        GymSettings.load()
        ensure_default_plans()
        ensure_templates()
        self.stdout.write(self.style.SUCCESS("Gym setup complete. Next: python manage.py createsuperuser"))
