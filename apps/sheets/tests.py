from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from apps.core.testing import GymTestCase
from apps.payments.services import record_payment

from . import services
from .client import SheetsError
from .models import SyncJob
from .tabs import TABS


class FakeSheet:
    """In-memory stand-in with the same behaviour as SheetsClient."""

    def __init__(self):
        self.tabs, self.fail = {}, False

    def _check(self):
        if self.fail:
            raise SheetsError("HTTP 503")

    def info(self):
        self._check()
        return "Test", {name: name for name in self.tabs}

    def ensure_tab(self, tab, headers, existing):
        self.tabs.setdefault(tab, [headers])
        existing[tab] = tab

    def keys(self, tab):
        return {row[0]: n for n, row in enumerate(self.tabs.get(tab, []), 1) if n > 1}

    def write(self, tab, rows):
        for number, cells in rows.items():
            self.tabs[tab][number - 1] = cells

    def append(self, tab, rows):
        self.tabs[tab].extend(rows)

    def delete_rows(self, tab, numbers):
        for number in sorted(numbers, reverse=True):
            del self.tabs[tab][number - 1]


@override_settings(GOOGLE_SERVICE_ACCOUNT_FILE="x", GOOGLE_SHEET_ID="y")
class SheetSyncTests(GymTestCase):
    def setUp(self):
        super().setUp()
        self.sheet = FakeSheet()
        mock.patch.object(services, "get_client", return_value=self.sheet).start()
        mock.patch("apps.core.tasks.auto_checkout.apply_async").start()
        self.addCleanup(mock.patch.stopall)

    def row(self, tab, key):
        return next((dict(zip(self.sheet.tabs[tab][0], r)) for r in self.sheet.tabs[tab][1:] if r[0] == key), None)

    def test_records_sync_update_in_place_and_pending_view_clears(self):
        from apps.attendance.services import check_in

        member = self.make_member()
        invoice = member.invoices.get()
        services.flush(limit=2000)
        self.assertEqual(self.row("Members", member.member_id)["Name"], member.full_name)
        self.assertEqual(self.row("Fee Pending", invoice.invoice_number)["Pending Amount"], 1000.0)
        member.full_name = '=HYPERLINK("x")'
        member.save()
        record_payment(invoice, 1000, "cash", self.admin)
        visit = check_in(member)
        services.flush(limit=2000)
        self.assertIsNone(self.row("Fee Pending", invoice.invoice_number))
        self.assertEqual(self.row("Invoices", invoice.invoice_number)["Status"], "Paid")
        self.assertEqual(self.row("Attendance", visit.attendance_id)["Attendance Status"], "Present")
        self.assertEqual(len(self.sheet.tabs["Members"]), 2)  # updated, not duplicated
        self.assertFalse(SyncJob.objects.exclude(status="done").exists())

    def test_every_tab_can_be_built(self):
        self.make_member(amount_paid=500)
        services.enqueue_everything()
        services.flush(limit=5000)
        for tab in ["Members", "Payments", "Fee Paid", "Membership Plans", "Subscriptions", "Invoices",
                    "WhatsApp Logs", "Gym Settings", "Activity Logs"]:
            self.assertGreater(len(self.sheet.tabs[tab]), 1, tab)
            self.assertEqual(len(self.sheet.tabs[tab][0]), len(self.sheet.tabs[tab][1]), tab)
        self.assertEqual(len(TABS), 13)

    def test_api_failure_is_kept_and_retried(self):
        self.make_member()
        self.sheet.fail = True
        with self.assertLogs("apps.sheets.services", "WARNING"):
            self.assertEqual(services.flush(), 0)
        job = SyncJob.objects.filter(tab="Members").get()
        self.assertEqual((job.status, job.attempts), ("pending", 1))
        self.assertGreater(job.next_try, timezone.now())
        self.sheet.fail = False
        self.assertEqual(services.flush(), 0)  # backing off
        services.retry_failed()
        self.assertGreater(services.flush(limit=2000), 0)
        self.assertEqual(len(self.sheet.tabs["Members"]), 2)

    def test_repeating_a_sync_never_duplicates_rows(self):
        self.make_member()
        services.flush(limit=2000)
        SyncJob.objects.update(status="pending", next_try=timezone.now() - timedelta(seconds=1))
        services.flush(limit=2000)
        self.assertEqual(len(self.sheet.tabs["Members"]), 2)


@override_settings(GOOGLE_SHEET_ID="sheet123")
class SheetsClientRequestTests(GymTestCase):
    """Checks the REST calls we build. Not a substitute for a test against a real spreadsheet."""

    def test_requests(self):
        from .client import SheetsClient, column

        client = SheetsClient.__new__(SheetsClient)
        client.url = "https://sheets.googleapis.com/v4/spreadsheets/sheet123"
        client.session = mock.Mock()
        response = client.session.request.return_value
        response.ok = True
        response.json.return_value = {"replies": [{"addSheet": {"properties": {"sheetId": 7}}}],
                                      "values": [["Member ID"], ["RG-00001"], [], ["RG-00003"]]}
        existing = {}
        client.ensure_tab("Fee Paid", ["A", "B"], existing)
        self.assertEqual(existing, {"Fee Paid": 7})
        self.assertEqual(client.keys("Fee Paid"), {"RG-00001": 2, "RG-00003": 4})
        client.write("Fee Paid", {3: ["x", "y"]})
        body = client.session.request.call_args.kwargs["json"]
        self.assertEqual(body["valueInputOption"], "RAW")
        self.assertEqual(body["data"][0]["range"], "'Fee Paid'!A3:B3")
        client.delete_rows(7, [2, 5])
        starts = [r["deleteDimension"]["range"]["startIndex"]
                  for r in client.session.request.call_args.kwargs["json"]["requests"]]
        self.assertEqual(starts, [4, 1])  # bottom-up, so earlier deletes do not shift later ones
        self.assertEqual((column(1), column(27)), ("A", "AA"))
        response.ok = False
        response.status_code = 403
        response.json.return_value = {"error": {"message": "no access"}}
        with self.assertRaisesMessage(SheetsError, "no access"):
            client.info()
