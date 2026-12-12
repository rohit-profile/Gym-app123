import logging
from datetime import timedelta

from django.core.cache import cache
from django.db.models import F, Q
from django.utils import timezone

from apps.settings_app.integrations import cfg

from .client import SheetsError, make_client
from .models import SyncJob, SyncState
from .tabs import TABS, cell

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 8


def is_configured():
    return bool(cfg().sheets_mode)


def get_client():
    return make_client()


def enqueue(tab, instance):
    key = TABS[tab][2](instance)
    job, created = SyncJob.objects.get_or_create(tab=tab, key=key, defaults={"object_id": str(instance.pk)})
    if not created:
        SyncJob.objects.filter(pk=job.pk).update(
            status="pending", version=F("version") + 1, attempts=0, error="", object_id=str(instance.pk),
            next_try=timezone.now(), updated_at=timezone.now())


def enqueue_instance(instance):
    for tab, (model, *_rest) in TABS.items():
        if type(instance) is model:
            enqueue(tab, instance)


def enqueue_everything():
    count = 0
    for tab, (model, *_rest) in TABS.items():
        for instance in model._default_manager.all().iterator():
            enqueue(tab, instance)
            count += 1
    return count


def refresh_date_dependent_rows():
    """Days overdue and Active/Expired change with the calendar, not with a save."""
    from apps.core.utils import today
    from apps.invoices.models import Invoice
    from apps.membership.models import Subscription

    for invoice in Invoice.objects.filter(status__in=["pending", "partial"]):
        enqueue("Fee Pending", invoice)
    window = (today() - timedelta(days=3), today())
    for sub in Subscription.objects.filter(Q(end_date__range=window) | Q(start_date__range=window)).select_related("member"):
        enqueue("Subscriptions", sub)
        enqueue("Members", sub.member)


def _acquire_lock():
    SyncState.objects.get_or_create(pk=1)
    now = timezone.now()
    return SyncState.objects.filter(Q(lock_until__isnull=True) | Q(lock_until__lt=now), pk=1).update(
        lock_until=now + timedelta(minutes=5))


def _sync_tab(client, tab, jobs, existing):
    model, builder, _key, headers = TABS[tab]
    client.ensure_tab(tab, headers, existing)
    rows_by_key = client.keys(tab)
    updates, appends, deletes = {}, [], []
    objects = {str(o.pk): o for o in model._default_manager.filter(pk__in=[j.object_id for j in jobs])}
    for job in jobs:
        instance = objects.get(job.object_id)
        row = builder(instance) if instance is not None else None
        number = rows_by_key.get(job.key)
        if row is None:
            # Only the Fee views ever drop rows; business records are marked, not removed.
            if number:
                deletes.append(number)
        elif number:
            updates[number] = [cell(v) for v in row]
        else:
            appends.append([cell(v) for v in row])
    client.write(tab, updates)
    client.append(tab, appends)
    client.delete_rows(existing[tab], deletes)


def flush(limit=500, force=False):
    """Push pending records. Safe to repeat: rows are matched on their unique key."""
    if not is_configured():
        return 0
    if not _acquire_lock():
        return 0
    state = SyncState.objects.get(pk=1)
    synced = 0
    try:
        due = SyncJob.objects.filter(status="pending")
        if not force:
            due = due.filter(next_try__lte=timezone.now())
        jobs = list(due.order_by("updated_at")[:limit])
        if not jobs:
            return 0
        by_tab = {}
        for job in jobs:
            by_tab.setdefault(job.tab, []).append(job)
        try:
            client = get_client()
            _title, existing = client.info()
        except SheetsError as exc:
            _failed(jobs, exc)
            state.last_error = str(exc)
            return 0
        for tab, tab_jobs in by_tab.items():
            try:
                _sync_tab(client, tab, tab_jobs, existing)
            except SheetsError as exc:
                _failed(tab_jobs, exc)
                state.last_error = f"{tab}: {exc}"
                continue
            for job in tab_jobs:
                # If the record changed while we were sending, the version differs and it stays pending.
                SyncJob.objects.filter(pk=job.pk, version=job.version).update(
                    status="done", error="", attempts=0, updated_at=timezone.now())
            synced += len(tab_jobs)
            state.last_success = timezone.now()
    finally:
        state.lock_until = None
        state.save()
    return synced


def _failed(jobs, exc):
    logger.warning("Sheets sync failed: %s", exc)
    for job in jobs:
        attempts = job.attempts + 1
        SyncJob.objects.filter(pk=job.pk, version=job.version).update(
            attempts=attempts, error=str(exc)[:500], updated_at=timezone.now(),
            status="failed" if attempts >= MAX_ATTEMPTS else "pending",
            next_try=timezone.now() + timedelta(minutes=min(2 ** attempts, 120)))


def retry_failed():
    return SyncJob.objects.exclude(error="").exclude(status="done").update(
        status="pending", attempts=0, next_try=timezone.now())


def config_status():
    state = SyncState.objects.filter(pk=1).first()
    return {
        "configured": is_configured(),
        "mode": cfg().sheets_mode,
        "missing": [] if is_configured() else ["Connector link"],
        "pending": SyncJob.objects.filter(status="pending").count(),
        "failed": SyncJob.objects.filter(status="failed").count(),
        "done": SyncJob.objects.filter(status="done").count(),
        "last_success": state.last_success if state else None,
        "last_error": state.last_error if state else "",
    }


def test_connection():
    if not is_configured():
        return False, "First paste the Google connector link in Settings > Integrations and save."
    try:
        title, tabs = get_client().info()
    except SheetsError as exc:
        return False, str(exc)
    return True, f"Connected to “{title}” ({len(tabs)} tabs)."


def member_in_sheet(member_id):
    """True/False from the Members tab, or None when Google cannot be consulted."""
    if not is_configured():
        return None
    ids = cache.get("sheet-member-ids")
    if ids is None or member_id not in ids:
        if cache.get("sheet-down"):
            return None
        try:
            client = get_client()
            client.timeout = 4  # never keep someone waiting at the door
            ids = set(client.keys("Members"))
        except SheetsError:
            cache.set("sheet-down", 1, 60)
            return None
        cache.set("sheet-member-ids", ids, 60)
    return member_id in ids
