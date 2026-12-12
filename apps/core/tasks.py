"""All background jobs. Each one is idempotent: the database, not the queue, decides what is due."""
from celery import shared_task


@shared_task(name="gym.auto_checkout")
def auto_checkout(attendance_pk):
    from apps.attendance.services import auto_checkout as run
    run(attendance_pk)


@shared_task(name="gym.sweep_checkouts")
def sweep_checkouts():
    from apps.attendance.services import sweep
    return sweep()


@shared_task(name="gym.send_whatsapp_queue")
def send_whatsapp_queue():
    from apps.whatsapp.services import process_queue
    return process_queue()


@shared_task(name="gym.sync_sheets")
def sync_sheets():
    from apps.sheets.services import flush
    return flush()


@shared_task(name="gym.daily_automations")
def daily_automations():
    from apps.core.automations import run_daily
    return run_daily()
