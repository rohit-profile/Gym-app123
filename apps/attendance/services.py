"""Attendance rules.

The database row (scheduled_checkout) is the durable job. The Celery ETA task makes checkout
punctual; the periodic sweep guarantees it still happens after a restart or a lost task.
"""
import logging
import uuid
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.utils import log, today
from apps.settings_app.models import GymSettings

from .models import Attendance

logger = logging.getLogger(__name__)


class AttendanceError(Exception):
    pass


def membership_problem(member):
    if member.is_deleted or member.status != "active":
        return "Your membership is not active. Please contact reception."
    states = {s.state for s in member.subscriptions.all()}
    if "active" in states:
        return None
    if "frozen" in states:
        return "Your membership is frozen. Please contact reception."
    if "upcoming" in states and "expired" not in states:
        return "Your membership has not started yet. Please contact reception."
    return "Your Membership Has Expired. Please Contact Reception."


def open_visit(member):
    """The member's current visit, closing it first if its hour is already over."""
    visit = Attendance.objects.filter(member=member, status="present").first()
    if visit and visit.scheduled_checkout <= timezone.now():
        _close(visit.pk, visit.scheduled_checkout, "auto")
        return None
    return visit


def _schedule(attendance_pk, eta, task_id):
    from django.conf import settings

    if not settings.USE_CELERY:  # the built-in scheduler's sweep closes visits instead
        return
    from apps.core.tasks import auto_checkout

    try:
        auto_checkout.apply_async(args=[attendance_pk], eta=eta, task_id=task_id, retry=False)
    except Exception as exc:  # Redis down: the sweep will still close this visit.
        logger.warning("Could not schedule checkout task: %s", exc)


def check_in(member, source="Entrance QR", verification="Database verified", actor=None):
    problem = membership_problem(member)
    if problem:
        raise AttendanceError(problem)
    if open_visit(member):
        raise AttendanceError("You are already checked in.")
    now = timezone.now()
    minutes = GymSettings.load().auto_checkout_minutes
    try:
        with transaction.atomic():
            visit = Attendance.objects.create(
                member=member, date=timezone.localdate(now), check_in=now, source=source,
                verification=verification, scheduled_checkout=now + timedelta(minutes=minutes),
                task_id=str(uuid.uuid4()))
            log(actor, "Check-in", member.member_id, source)
            transaction.on_commit(lambda: _schedule(visit.pk, visit.scheduled_checkout, visit.task_id))
    except IntegrityError:
        raise AttendanceError("You are already checked in.")
    return visit


@transaction.atomic
def _close(pk, when, kind):
    """Close a visit exactly once, however many callers race to do it."""
    visit = Attendance.objects.select_for_update().filter(pk=pk, status="present").first()
    if visit is None:
        return None
    visit.status = "checked_out"
    visit.check_out = when
    visit.checkout_type = kind
    visit.duration_minutes = max(int((when - visit.check_in).total_seconds() // 60), 0)
    visit.save()
    return visit


def _revoke(task_id):
    from django.conf import settings

    if not settings.USE_CELERY:
        return
    from config.celery import app

    try:
        with app.connection_for_write() as connection:
            connection.ensure_connection(max_retries=0, timeout=2)
            app.control.revoke(task_id, connection=connection)
    except Exception as exc:  # Harmless: the task finds the visit already closed.
        logger.warning("Could not revoke checkout task: %s", exc)


def check_out(member, kind="manual", actor=None):
    visit = Attendance.objects.filter(member=member, status="present").first()
    if visit is None:
        return None
    now = timezone.now()
    if visit.scheduled_checkout <= now:
        return _close(visit.pk, visit.scheduled_checkout, "auto")
    closed = _close(visit.pk, now, kind)
    if closed:
        log(actor, "Check-out", member.member_id, kind)
        transaction.on_commit(lambda: _revoke(closed.task_id))
    return closed


def auto_checkout(pk):
    visit = Attendance.objects.filter(pk=pk, status="present").first()
    # The tolerance absorbs small clock differences between worker and web server.
    if visit and visit.scheduled_checkout <= timezone.now() + timedelta(seconds=5):
        return _close(pk, visit.scheduled_checkout, "auto")
    return None


def sweep():
    due = Attendance.objects.filter(status="present", scheduled_checkout__lte=timezone.now())
    return sum(1 for visit in due if _close(visit.pk, visit.scheduled_checkout, "auto"))


def stats(day=None):
    from django.db.models import Avg

    day = day or today()
    visits = Attendance.objects.filter(date=day)
    return {
        "present_today": visits.values("member").distinct().count(),
        "inside": Attendance.objects.filter(status="present", scheduled_checkout__gt=timezone.now()).count(),
        "checked_out": visits.filter(status="checked_out").values("member").distinct().count(),
        "total_today": visits.count(),
        "month": Attendance.objects.filter(date__year=day.year, date__month=day.month).count(),
        "average_minutes": round(visits.aggregate(a=Avg("duration_minutes"))["a"] or 0),
    }
