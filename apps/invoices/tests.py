from decimal import Decimal

from django.urls import reverse

from apps.core.testing import GymTestCase
from apps.settings_app.models import GymSettings

from .services import calculate
from .views import share_url


class InvoiceTests(GymTestCase):
    def test_no_gst_unless_configured(self):
        amounts = calculate(1000, 200, 300, 100, 50, 50)
        self.assertEqual((amounts["subtotal"], amounts["total"], amounts["cgst"]), (1500, 1500, 0))

    def test_gst_split_and_igst(self):
        gym = GymSettings.load()
        gym.gst_enabled, gym.gst_rate = True, Decimal("18")
        gym.save()
        amounts = calculate(1000)
        self.assertEqual((amounts["cgst"], amounts["sgst"], amounts["total"]), (90, 90, 1180))
        gym.gst_interstate = True
        gym.save()
        self.assertEqual(calculate(1000)["igst"], 180)
        with self.assertRaises(ValueError):
            calculate(100, discount=200)

    def test_all_templates_print_and_pdf_with_current_branding(self):
        member = self.make_member(amount_paid=500)
        invoice = member.invoices.get()
        gym = GymSettings.load()
        gym.name = "TITAN"
        gym.save()
        self.client.force_login(self.admin)
        url = reverse("invoice_print", args=[invoice.pk])
        for template, _ in GymSettings.TEMPLATES:
            page = self.client.get(f"{url}?template={template}")
            for text in [invoice.invoice_number, member.member_id, "TITAN GYM", "Thank You for Choosing Titan Gym!",
                         member.payments.get().receipt_number, "PARTIAL"]:
                self.assertContains(page, text)
            self.assertTrue(self.client.get(f"{url}?format=pdf&template={template}").content.startswith(b"%PDF"))
        self.assertContains(self.client.get(reverse("invoices") + "?status=partial"), invoice.invoice_number)

    def test_share_link_works_signed_out_and_rejects_tampering(self):
        invoice = self.make_member().invoices.get()
        path = "/invoices/" + share_url(invoice).split("/invoices/")[1]
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.get(path[:-3] + "zz/").status_code, 404)
