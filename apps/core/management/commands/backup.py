from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.settings_app.services import build_backup


class Command(BaseCommand):
    help = "Write a full backup zip (database records + uploaded files)."

    def add_arguments(self, parser):
        parser.add_argument("--dir", default=str(settings.BASE_DIR / "backups"))

    def handle(self, *args, **options):
        folder = Path(options["dir"])
        folder.mkdir(parents=True, exist_ok=True)
        name, content = build_backup()
        (folder / name).write_bytes(content)
        self.stdout.write(str(folder / name))
