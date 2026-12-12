"""Runs the same jobs as the built-in scheduler, in the foreground."""
import time

from django.core.management.base import BaseCommand

from apps.core.scheduler import Cycle


class Command(BaseCommand):
    help = "Run due checkouts, reminders and Google Sheets sync (once, or forever with --loop)."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")
        parser.add_argument("--interval", type=int, default=20)

    def handle(self, *args, **options):
        cycle = Cycle()
        while True:
            cycle.run()
            if not options["loop"]:
                break
            time.sleep(options["interval"])
