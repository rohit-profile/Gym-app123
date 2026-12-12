from django.core.management.base import BaseCommand, CommandError

from apps.settings_app.services import restore_backup


class Command(BaseCommand):
    help = "Restore a backup zip into an EMPTY, migrated database."

    def add_arguments(self, parser):
        parser.add_argument("path")

    def handle(self, *args, **options):
        try:
            restore_backup(options["path"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS("Backup restored."))
