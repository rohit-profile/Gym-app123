"""Tests for the Render / easy-setup additions."""
import io
import json
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import override_settings
from django.urls import reverse
from PIL import Image

from apps.core.admin_tools import create_admin
from apps.core.models import StoredFile, UserFlag
from apps.core.storage import DatabaseStorage
from apps.core.testing import GymTestCase
from apps.members.validators import clean_mobile
from apps.settings_app.integrations import SCRIPT_URL_RE, sheet_id_from, whatsapp_number_from
from apps.settings_app.models import GymSettings, Integration
from apps.sheets import services as sheets
from apps.sheets.models import SyncJob
from apps.whatsapp.services import international


def png():
    out = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(out, "PNG")
    return out.getvalue()


class PhoneAndPasswordTests(GymTestCase):
    def test_country_code_never_needed(self):
        for typed in ["9876543210", "+91 98765 43210", "919876543210", "09876543210", "98765-43210", "0091 9876543210"]:
            self.assertEqual(clean_mobile(typed), "9876543210", typed)
        for bad in ["12345", "5876543210", "abc", ""]:
            with self.assertRaises(Exception):
                clean_mobile(bad)
        self.assertEqual(clean_mobile("+44 7911 123456"), "+447911123456")

    def test_whatsapp_gets_gym_country_code(self):
        self.assertEqual(international("9876543210"), "919876543210")
        gym = GymSettings.load()
        gym.country_code = "971"
        gym.save()
        self.assertEqual(international("501234567"), "971501234567")
        self.assertEqual(clean_mobile("0501234567"), "501234567")

    def test_member_login_created_and_member_changes_own_password(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("member_add"), {
            "full_name": "Amit Kumar", "mobile": "9811122233", "gender": "male", "joining_date": "2026-12-01",
            "status": "active", "create_login": "on", "plan": self.plan.pk, "start_date": "2026-12-12",
            "amount_paid": "0", "payment_method": "cash", "discount": "0"}, follow=True)
        self.assertContains(response, "Member login ready")
        member = response.context["member"]
        password = response.context["new_password"]
        self.assertRegex(password, r"^[a-z]+\d{4}$")
        self.client.logout()
        # members sign in on the normal page with their mobile number
        response = self.client.post("/login/", {"username": "98111 22233", "password": password})
        self.assertRedirects(response, "/member/qr-code/", fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/member/qr-code/"), "/password/", fetch_redirect_response=False)
        response = self.client.post("/password/", {"old_password": password, "new_password1": "amit12",
                                                   "new_password2": "amit12"})
        self.assertRedirects(response, "/member/qr-code/", fetch_redirect_response=False)
        self.assertFalse(UserFlag.objects.get(user=member.user).must_change_password)
        self.assertEqual(self.client.get("/member/qr-code/").status_code, 200)
        self.assertContains(self.client.get("/password/"), "Back")

    def test_admin_create(self):
        self.assertEqual(create_admin("gymowner", "easy12"), "created")
        self.assertEqual(create_admin("gymowner", "other99"), "exists")
        self.assertTrue(User.objects.get(username="gymowner").check_password("easy12"))
        self.assertEqual(create_admin("gymowner", "other99", reset=True), "reset")
        self.assertTrue(User.objects.get(username="gymowner").is_superuser)
        for username, password in [("x", "easy12"), ("gym owner", "easy12"), ("okname", "123")]:
            with self.assertRaises(ValueError):
                create_admin(username, password)


class RenderTests(GymTestCase):
    def test_healthz_needs_no_login(self):
        self.assertContains(self.client.get("/healthz/"), "ok")

    @override_settings(STORAGES={"default": {"BACKEND": "apps.core.storage.DatabaseStorage"},
                                 "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
    def test_uploads_live_in_the_database(self):
        storage = DatabaseStorage()
        name = storage.save("gym_logo/test.png", ContentFile(png()))
        self.assertTrue(storage.exists(name))
        self.assertEqual(StoredFile.objects.get(name=name).size, len(png()))
        response = self.client.get("/media/gym_logo/test.png")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), png())
        self.assertEqual(self.client.get("/media/member_photos/test.png").status_code, 404)
        storage.delete(name)
        self.assertFalse(storage.exists(name))
        self.assertEqual(self.client.get("/media/gym_logo/test.png").status_code, 404)

    def test_scheduler_cycle_runs_every_job(self):
        from apps.core.scheduler import Cycle

        member = self.make_member()
        Cycle().run()  # must not raise with nothing configured
        self.assertTrue(member.pk)

    def test_background_setting_and_toggle(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/"), 'data-bg="dashboard"')
        self.assertContains(self.client.get("/members/"), 'data-bg="members"')
        gym = GymSettings.load()
        gym.backgrounds_on = False
        gym.save()
        self.assertContains(self.client.get("/"), "no-bg")


class IntegrationTests(GymTestCase):
    def test_link_parsers(self):
        self.assertEqual(sheet_id_from("https://docs.google.com/spreadsheets/d/1AbC_dEf-1234567890XYZ/edit#gid=0"),
                         "1AbC_dEf-1234567890XYZ")
        self.assertEqual(sheet_id_from("https://example.com/x"), "")
        for typed in ["9876543210", "+91 98765 43210", "https://wa.me/919876543210",
                      "https://api.whatsapp.com/send?phone=919876543210&text=hi", "wa.me/919876543210"]:
            self.assertEqual(whatsapp_number_from(typed), "919876543210", typed)
        self.assertTrue(SCRIPT_URL_RE.match("https://script.google.com/macros/s/AKfycbx-_1/exec"))
        self.assertFalse(SCRIPT_URL_RE.match("https://evil.example/macros/s/abc/exec"))
        self.assertFalse(SCRIPT_URL_RE.match("http://script.google.com/macros/s/abc/exec"))

    def test_settings_screen_saves_and_keeps_secrets(self):
        self.client.force_login(self.admin)
        url = reverse("settings") + "?tab=integrations"
        self.assertContains(self.client.get(url), "Google Sheet")
        bad = self.client.post(url, {"which": "google", "google_script_url": "https://evil.example/exec"})
        self.assertContains(bad, "script.google.com")
        self.assertEqual(Integration.load().google_script_url, "")
        good = "https://script.google.com/macros/s/AKfycbx-_1/exec"
        self.client.post(url, {"which": "google", "google_script_url": good,
                               "google_sheet_url": "https://docs.google.com/spreadsheets/d/1AbC_dEf-1234567890XYZ/edit"})
        self.assertTrue(sheets.is_configured())
        self.client.post(url, {"which": "whatsapp", "whatsapp_token": "TOKEN123", "whatsapp_phone_id": "1122334455",
                               "whatsapp_number": "9876543210"})
        row = Integration.load()
        self.assertEqual((row.whatsapp_token, row.whatsapp_number), ("TOKEN123", "919876543210"))
        self.client.post(url, {"which": "whatsapp", "whatsapp_token": "", "whatsapp_phone_id": "1122334455"})
        self.assertEqual(Integration.load().whatsapp_token, "TOKEN123")  # empty box keeps the saved token
        page = self.client.get(url)
        self.assertNotContains(page, "TOKEN123")
        self.assertContains(page, Integration.load().google_script_secret)  # the script needs it
        self.client.post(url, {"which": "whatsapp", "disconnect": "1"})
        self.assertEqual(Integration.load().whatsapp_token, "")

    def test_receptionist_cannot_open_integrations(self):
        self.client.force_login(self.make_staff("receptionist"))
        self.assertEqual(self.client.get(reverse("settings") + "?tab=integrations").status_code, 403)

    @mock.patch("apps.whatsapp.services.requests.get")
    def test_whatsapp_test_uses_saved_credentials(self, get):
        get.return_value = mock.Mock(ok=True, json=lambda: {"verified_name": "Rohit", "display_phone_number": "+91 99"})
        row = Integration.load()
        row.whatsapp_token, row.whatsapp_phone_id = "TOK", "555"
        row.save()
        from apps.whatsapp import services

        ok, detail = services.test_connection()
        self.assertTrue(ok)
        self.assertIn("/555", get.call_args.args[0])
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer TOK")


class FakeScript:
    """Behaves like connector.gs, returning what Google would."""

    def __init__(self, secret):
        self.secret, self.tabs, self.calls = secret, {}, []

    def post(self, url, data, timeout, headers):
        req = json.loads(data.decode())
        self.calls.append(req["action"])
        if req["secret"] != self.secret:
            return self._reply({"ok": False, "error": "wrong secret"})
        tab, action = req.get("tab"), req["action"]
        out = {}
        if action == "info":
            out = {"title": "Sheet", "tabs": [{"title": t, "id": i + 1} for i, t in enumerate(self.tabs)]}
        elif action == "ensure_tab":
            rows = self.tabs.setdefault(tab, [req["headers"] or []])
            if req["headers"]:
                rows[0] = req["headers"]
            out = {"id": list(self.tabs).index(tab) + 1}
        elif action == "keys":
            out = {"keys": {str(r[0]): n for n, r in enumerate(self.tabs[tab], 1) if n > 1 and r and r[0] != ""}}
        elif action == "write":
            for n, cells in req["rows"].items():
                self.tabs[tab][int(n) - 1] = cells
        elif action == "append":
            self.tabs[tab].extend(req["rows"])
        elif action == "delete_rows":
            name = list(self.tabs)[req["sheet_id"] - 1]
            for n in sorted(req["numbers"], reverse=True):
                del self.tabs[name][n - 1]
        return self._reply({"ok": True, **out})

    @staticmethod
    def _reply(body):
        return mock.Mock(json=lambda: body, ok=True)


class ScriptConnectorTests(GymTestCase):
    def setUp(self):
        super().setUp()
        row = Integration.load()
        row.google_script_url = "https://script.google.com/macros/s/AKfycbx-_1/exec"
        row.save()
        self.script = FakeScript(row.google_script_secret)
        patcher = mock.patch("requests.post", side_effect=self.script.post)
        patcher.start()
        self.addCleanup(patcher.stop)
        mock.patch("apps.core.tasks.auto_checkout.apply_async").start()
        self.addCleanup(mock.patch.stopall)

    def test_connection_and_full_sync_without_duplicates(self):
        ok, detail = sheets.test_connection()
        self.assertTrue(ok, detail)
        member = self.make_member()
        sheets.enqueue_everything()
        self.assertGreater(sheets.flush(force=True), 0)
        ids = [r[0] for r in self.script.tabs["Members"][1:]]
        self.assertEqual(ids, [member.member_id])
        member.full_name = "Rahul Verma"
        member.save()
        sheets.enqueue_instance(member)
        sheets.flush(force=True)
        sheets.enqueue_everything()
        sheets.flush(force=True)
        self.assertEqual(len(self.script.tabs["Members"]), 2)
        self.assertIn("Rahul Verma", self.script.tabs["Members"][1])
        self.assertFalse(SyncJob.objects.exclude(status="done").exists())

    def test_wrong_secret_and_html_reply_give_readable_errors(self):
        row = Integration.load()
        row.google_script_secret = "something-else"
        row.save()
        ok, detail = sheets.test_connection()
        self.assertFalse(ok)
        self.assertIn("wrong secret", detail)
        with mock.patch("requests.post", return_value=mock.Mock(json=mock.Mock(side_effect=ValueError))):
            ok, detail = sheets.test_connection()
        self.assertFalse(ok)
        self.assertIn("Anyone", detail)


class FollowUpTests(GymTestCase):
    def test_dashboard_shows_whatsapp_links(self):
        from datetime import timedelta

        from apps.core.utils import today
        from apps.members.models import Member

        member = self.make_member("Neha Singh", start=today() - timedelta(days=27))
        Member.objects.filter(pk=member.pk).update(date_of_birth=today().replace(year=1995))
        self.client.force_login(self.admin)
        page = self.client.get("/").content.decode()
        self.assertIn("Today's follow-ups", page)
        self.assertIn(f"https://wa.me/91{member.mobile}?text=", page)
        self.assertIn("Happy%20Birthday%20Neha", page)
        self.assertEqual(self.client.get(f"/members/{member.pk}/").status_code, 200)
