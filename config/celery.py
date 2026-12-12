import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("rohit_gym")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(["apps.core"])

app.conf.beat_schedule = {
    # Safety net for restarts: closes anything whose scheduled checkout has passed.
    "checkout-sweep": {"task": "gym.sweep_checkouts", "schedule": 30.0},
    "whatsapp-queue": {"task": "gym.send_whatsapp_queue", "schedule": 30.0},
    "sheets-sync": {"task": "gym.sync_sheets", "schedule": 45.0},
    # Hourly 09:00-20:00 IST. Every job is idempotent, so a missed 09:00 run is caught up.
    "daily-automations": {"task": "gym.daily_automations", "schedule": crontab(minute=0, hour="9-20")},
}
