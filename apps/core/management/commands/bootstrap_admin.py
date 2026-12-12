
import os

from django.core.management.base import BaseCommand, CommandError
from apps.core.admin_tools import create_admin


class Command(BaseCommand):
    help = "Create or reset gym owner login"

    def handle(self, *args, **options):
        username = os.environ.get("ADMIN_USERNAME", "").strip()
        password = os.environ.get("ADMIN_PASSWORD", "")

        if not username or not password:
            raise CommandError(
                "ADMIN_USERNAME and ADMIN_PASSWORD are required."
            )

        try:
            result = create_admin(
                username,
                password,
                reset=True
            )
        except ValueError as exc:
            raise CommandError(str(exc))

        self.stdout.write(
            self.style.SUCCESS(
                f"Owner login {username!r}: {result}"
            )
        )
