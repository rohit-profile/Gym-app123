from datetime import timedelta
from unittest import mock

from django.db import IntegrityError, transaction
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import GymTestCase
from apps.core.utils import today
from apps.settings_app.models import GymSettings

from . import services
from .models import Attendance


@override_settings(USE_CELERY=True)
class AttendanceTests(GymTestCase):
    def setUp(self):
        super().setUp()
        self.schedule = mock.patch("apps.core.tasks.auto_checkout.apply_async").start()
        self.revoke = mock.patch.object(services, "_revoke").start()
        self.addCleanup(mock.patch.stopall)
        self.token = GymSettings.load().gym_qr_token

    def kiosk(self, member_id, name="kiosk", **extra):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse(name, args=[self.token]), {"member_id": member_id, **extra})

    def test_kiosk_check_in_schedules_exactly_60_minutes(self):
        member = self.make_member()
        self.assertContains(self.client.get(reverse("kiosk", args=[self.token])), "Please enter your Member ID")
        response = self.kiosk("rg 1")
        self.assertContains(response, "ATTENDANCE MARKED SUCCESSFULLY!")
        visit = Attendance.objects.get()
        self.assertEqual(visit.scheduled_checkout - visit.check_in, timedelta(minutes=60))
        self.assertEqual(self.schedule.call_args.kwargs["eta"], visit.scheduled_checkout)
        self.assertContains(self.kiosk(member.member_id), "already checked in")
        self.assertEqual(Attendance.objects.count(), 1)

    def test_invalid_expired_and_stale_token(self):
        self.assertContains(self.kiosk("RG-99999"), "Invalid Member ID. Please Try Again.")
        expired = self.make_member(start=today() - timedelta(days=60))
        self.assertContains(self.kiosk(expired.member_id), "Your Membership Has Expired. Please Contact Reception.")
        self.assertFalse(Attendance.objects.exists())
        self.assertEqual(self.client.get(reverse("kiosk", args=["old-token"])).status_code, 404)

    def test_optional_mobile_digits(self):
        member = self.make_member()
        GymSettings.objects.update(require_mobile_digits=True)
        self.assertContains(self.kiosk(member.member_id, digits="0000"), "do not match")
        self.assertContains(self.kiosk(member.member_id, digits=member.mobile[-4:]), "SUCCESSFULLY")

    def test_auto_checkout_after_an_hour_happens_once(self):
        member = self.make_member()
        visit = services.check_in(member)
        self.assertIsNone(services.auto_checkout(visit.pk))  # too early
        later = timezone.now() + timedelta(minutes=61)
        with mock.patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(services.sweep(), 1)
            self.assertEqual(services.sweep(), 0)
            self.assertIsNone(services.auto_checkout(visit.pk))
        visit.refresh_from_db()
        self.assertEqual((visit.status, visit.checkout_type, visit.duration_minutes), ("checked_out", "auto", 60))
        self.assertEqual(visit.check_out, visit.scheduled_checkout)

    def test_manual_checkout_cancels_pending_job(self):
        member = self.make_member()
        self.kiosk(member.member_id)
        self.assertContains(self.kiosk(member.member_id, "kiosk_checkout"), "CHECKED OUT SUCCESSFULLY!")
        visit = Attendance.objects.get()
        self.assertEqual(visit.checkout_type, "manual")
        self.revoke.assert_called_once_with(visit.task_id)
        self.assertContains(self.kiosk(member.member_id, "kiosk_checkout"), "do not have an active check-in")
        self.assertIsNone(services.auto_checkout(visit.pk))

    def test_database_refuses_two_open_visits(self):
        visit = services.check_in(self.make_member())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Attendance.objects.create(member=visit.member, date=today(), check_in=timezone.now(),
                                      scheduled_checkout=timezone.now())

    def test_scheduling_survives_redis_being_down(self):
        self.schedule.side_effect = OSError("redis down")
        member = self.make_member()
        with self.assertLogs("apps.attendance.services", "WARNING"), self.captureOnCommitCallbacks(execute=True):
            services.check_in(member)
        self.assertEqual(Attendance.objects.get().status, "present")

    def test_personal_qr_records_only_through_authorised_scanner(self):
        member = self.make_member()
        url = reverse("scan", args=[member.qr_token])
        public = self.client.get(url)
        self.assertNotContains(public, member.full_name)
        response = self.client.post(reverse("scan_confirm", args=[member.qr_token]), {"action": "checkin"})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)
        self.client.force_login(self.make_staff("receptionist"))
        self.assertContains(self.client.get(url), "CHECK IN")
        self.assertFalse(Attendance.objects.exists())  # viewing never records
        self.client.post(reverse("scan_confirm", args=[member.qr_token]), {"action": "checkin"})
        self.assertContains(self.client.get(url), "CHECK OUT")
        self.client.post(reverse("scan_confirm", args=[member.qr_token]), {"action": "checkout"})
        self.assertEqual(Attendance.objects.get().status, "checked_out")

    def test_regenerated_token_revokes_old_qr(self):
        from apps.members.services import regenerate_qr

        member = self.make_member()
        old = member.qr_token
        regenerate_qr(member, self.admin)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("scan", args=[old])), "Invalid QR code")

    @override_settings(GOOGLE_SERVICE_ACCOUNT_FILE="x", GOOGLE_SHEET_ID="y")
    def test_sheet_verification_and_fallback(self):
        from apps.sheets.client import SheetsError

        member = self.make_member()
        with mock.patch("apps.sheets.services.get_client") as client:
            client.return_value.keys.return_value = {member.member_id: 2}
            self.kiosk(member.member_id)
            self.assertEqual(Attendance.objects.get().verification, "Sheet verified")
            from django.core.cache import cache
            cache.clear()
            client.side_effect = SheetsError("down")
            other = self.make_member("B")
            self.kiosk(other.member_id)
        self.assertEqual(other.attendance.get().verification, "Database verified")
