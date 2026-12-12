import os

from django.core.management.base import BaseCommand

from apps.core.admin_tools import create_admin


class Command(BaseCommand):
    help = "Create the owner login from ADMIN_USERNAME / ADMIN_PASSWORD (used on Render). Never overwrites an existing login."

    def handle(self, *args, **options):
        username, password = os.environ.get("ADMIN_USERNAME", ""), os.environ.get("ADMIN_PASSWORD", "")
        if not (username and password):
            self.stdout.write("ADMIN_USERNAME / ADMIN_PASSWORD not set: skipping owner creation.")
            return
        try:
            result = create_admin(username, password, reset=os.environ.get("ADMIN_RESET") == "1")
        except ValueError as exc:
            # Never fail the whole deploy because of a weak password: say so and carry on.
            self.stderr.write(f"Owner login NOT created: {exc}")
            return
        self.stdout.write(f"Owner login {username!r}: {result}.")
