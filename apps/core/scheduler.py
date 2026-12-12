"""Built-in automation loop: closes visits, sends queued WhatsApp messages, syncs Google Sheets and runs the daily jobs.

It replaces Celery + Redis on small hosts. Every job is idempotent and protected by database claims,
so running it from more than one place (or restarting it) can never double-send or double-close.
"""
import logging
import threading
import time

from django.db import close_old_connections
from django.utils import timezone

logger = logging.getLogger(__name__)
_started = threading.Event()


class Cycle:
    """One pass over every job. Remembers when the daily jobs last ran."""

    def __init__(self):
        self.last_daily = None

    def run(self):
        from apps.attendance.services import sweep
        from apps.core.automations import run_daily
        from apps.sheets.services import flush
        from apps.whatsapp.services import process_queue

        close_old_connections()
        now = timezone.localtime()
        jobs = [sweep, process_queue, flush]
        if 9 <= now.hour <= 20 and self.last_daily != (now.date(), now.hour):
            jobs.insert(0, run_daily)
            self.last_daily = (now.date(), now.hour)
        for job in jobs:
            try:
                job()
            except Exception:
                logger.exception("Automation job %s failed", job.__name__)
        close_old_connections()


def _loop(interval):
    cycle = Cycle()
    time.sleep(5)  # let the web server finish starting
    while True:
        try:
            cycle.run()
        except Exception:
            logger.exception("Scheduler cycle failed")
        time.sleep(interval)


def start(interval=20):
    """Start the background thread once per process."""
    if _started.is_set():
        return False
    _started.set()
    threading.Thread(target=_loop, args=(interval,), name="gym-scheduler", daemon=True).start()
    logger.info("Gym scheduler started (every %ss)", interval)
    return True
