import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.core.testing import GymTestCase
from apps.core.utils import today
from apps.whatsapp.models import MessageLog

from .models import Member
from .services import issue_portal_password


def png():
    out = io.BytesIO()
    Image.new("RGB", (60, 70), "orange").save(out, "PNG")
    return SimpleUploadedFile("p.png", out.getvalue(), content_type="image/png")


class MemberTests(GymTestCase):
    def data(self, **extra):
        return {"full_name": "Asha  Verma", "mobile": "+91 98765 43210", "joining_date": today(), "status": "active",
                "whatsapp_opt_in": "on", "plan": self.plan.pk, "start_date": today(), "method": "cash", **extra}

    def test_register_creates_id_subscription_invoice_payment_and_welcome(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("member_add"), self.data(amount_paid="400", photo=png()))
        member = Member.objects.get()
        self.assertRedirects(response, reverse("member_detail", args=[member.pk]))
        self.assertEqual((member.member_id, member.full_name, member.mobile), ("RG-00001", "Asha Verma", "9876543210"))
        invoice = member.invoices.get()
        self.assertEqual((invoice.total, invoice.amount_paid, invoice.status), (1000, 400, "partial"))
        self.assertEqual(member.payments.count(), 1)
        self.assertTrue(member.photo.name.startswith("member_photos/"))
        self.assertTrue(MessageLog.objects.filter(kind="welcome", member=member).exists())

    def test_duplicate_mobile_and_bad_photo_rejected(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("member_add"), self.data())
        response = self.client.post(reverse("member_add"), self.data())
        self.assertContains(response, "already uses this number")
        bad = SimpleUploadedFile("x.png", b"<script>alert(1)</script>", content_type="image/png")
        response = self.client.post(reverse("member_add"), self.data(mobile="9111111111", photo=bad))
        self.assertEqual(Member.objects.count(), 1)

    def test_failed_payment_rolls_back_whole_registration(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("member_add"), self.data(amount_paid="5000"))
        self.assertFalse(Member.objects.exists())

    def test_edit_view_delete(self):
        member = self.make_member()
        self.client.force_login(self.admin)
        self.client.post(reverse("member_edit", args=[member.pk]), {
            "full_name": "New Name", "mobile": member.mobile, "joining_date": today(), "status": "active"})
        member.refresh_from_db()
        self.assertEqual(member.full_name, "New Name")
        self.assertContains(self.client.get(reverse("member_detail", args=[member.pk])), "New Name")
        self.client.post(reverse("member_delete", args=[member.pk]))
        member.refresh_from_db()
        self.assertTrue(member.is_deleted)
        self.assertEqual(member.invoices.count(), 1)

    def test_qr_tokens_unique_and_card_downloads(self):
        a, b = self.make_member(), self.make_member("Meena")
        self.assertNotEqual(a.qr_token, b.qr_token)
        self.client.force_login(self.admin)
        url = reverse("member_card", args=[a.pk])
        image = self.client.get(url + "?format=png")
        self.assertEqual(Image.open(io.BytesIO(image.content)).size, (1012, 638))
        self.assertTrue(self.client.get(url + "?format=pdf").content.startswith(b"%PDF"))

    def test_member_reports_in_every_format(self):
        member = self.make_member(amount_paid=1000)
        self.client.force_login(self.admin)
        for which in ["all", "profile", "payments", "attendance", "membership"]:
            for kind in ["print", "pdf", "xlsx", "csv"]:
                url = reverse("member_report", args=[member.pk, which]) + f"?format={kind}"
                self.assertEqual(self.client.get(url).status_code, 200, url)


class PortalTests(GymTestCase):
    def test_login_forced_password_change_and_isolation(self):
        mine, other = self.make_member(amount_paid=1000), self.make_member("Other Person", amount_paid=1000)
        password = issue_portal_password(mine, self.admin)
        response = self.client.post(reverse("portal_login"), {"mobile": mine.mobile, "password": password})
        self.assertRedirects(response, reverse("member_portal"), fetch_redirect_response=False)
        self.assertRedirects(self.client.get(reverse("member_portal")), reverse("password_change"))
        self.client.post(reverse("password_change"), {
            "old_password": password, "new_password1": "My-new-pass-77", "new_password2": "My-new-pass-77"})
        page = self.client.get("/member/qr-code/")
        self.assertContains(page, mine.member_id)
        self.assertNotContains(page, "Other Person")
        # Another member's records are unreachable, as are all staff pages and files.
        self.assertEqual(self.client.get(reverse("portal_invoice", args=[other.invoices.get().pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("portal_receipt", args=[other.payments.get().pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("portal_invoice", args=[mine.invoices.get().pk])).status_code, 200)
        for name in ["dashboard_stats", "members", "payments", "settings"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        self.assertEqual(self.client.get(reverse("member_detail", args=[other.pk])).status_code, 403)

    def test_refresh_qr_needs_password(self):
        member = self.make_member()
        password = issue_portal_password(member, self.admin)
        member.user.flag.must_change_password = False
        member.user.flag.save()
        self.client.force_login(member.user)
        old = member.qr_token
        self.client.post(reverse("portal_refresh_qr"), {"password": "wrong"})
        member.refresh_from_db()
        self.assertEqual(member.qr_token, old)
        self.client.post(reverse("portal_refresh_qr"), {"password": password})
        member.refresh_from_db()
        self.assertNotEqual(member.qr_token, old)

    def test_portal_login_is_rate_limited(self):
        for _ in range(8):
            self.client.post(reverse("portal_login"), {"mobile": "9000000001", "password": "x"})
        response = self.client.post(reverse("portal_login"), {"mobile": "9000000001", "password": "x"})
        self.assertEqual(response.status_code, 429)
