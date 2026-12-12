import tempfile
from pathlib import Path

from django.urls import reverse

from apps.core.testing import GymTestCase
from apps.members.models import Member
from apps.payments.models import Payment

from .models import GymSettings
from .services import build_backup, restore_backup


class SettingsTests(GymTestCase):
    def test_default_name_and_rename_everywhere(self):
        self.assertEqual(GymSettings.load().title, "ROHIT GYM")
        self.client.force_login(self.admin)
        self.client.post(reverse("settings") + "?tab=profile", {"name": "IRON HOUSE"})
        for url in ["/", reverse("settings"), reverse("members"), reverse("portal_login")]:
            self.assertContains(self.client.get(url), "IRON HOUSE GYM")

    def test_every_settings_page(self):
        self.client.force_login(self.admin)
        for tab in ["profile", "invoice", "terms", "automation", "integrations", "permissions", "activity", "more"]:
            self.assertEqual(self.client.get(reverse("settings") + f"?tab={tab}").status_code, 200, tab)

    def test_backup_and_restore(self):
        member = self.make_member(amount_paid=1000)
        name, content = build_backup()
        with self.assertRaises(ValueError):
            restore_backup("unused.zip")
        from apps.attendance.models import Attendance
        from apps.invoices.models import Invoice
        from apps.membership.models import Subscription
        from apps.whatsapp.models import MessageLog
        from django.contrib.auth.models import User

        for model in [MessageLog, Attendance, Payment, Invoice, Subscription, Member]:
            model.objects.all().delete()
        User.objects.all().delete()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_bytes(content)
            restore_backup(path)
        restored = Member.objects.get()
        self.assertEqual((restored.member_id, restored.qr_token), (member.member_id, member.qr_token))
        self.assertEqual(restored.invoices.get().status, "paid")
        self.assertTrue(User.objects.get(username="owner").check_password("Str0ng-pass!"))
