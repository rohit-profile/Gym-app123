from apps.attendance.services import sweep
from apps.membership.services import refresh_statuses
from apps.sheets.services import refresh_date_dependent_rows
from apps.whatsapp.services import queue_daily_reminders

from .utils import log, today


def run_daily():
    from .models import ActivityLog

    result = {"statuses_updated": refresh_statuses(), "reminders_queued": queue_daily_reminders(),
              "checkouts_closed": sweep()}
    first_run = not ActivityLog.objects.filter(action="Daily automations", created_at__date=today()).exists()
    if first_run:
        refresh_date_dependent_rows()
    if first_run or any(result.values()):
        log(None, "Daily automations", "", ", ".join(f"{k}={v}" for k, v in result.items()))
    return result
