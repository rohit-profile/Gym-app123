from decimal import Decimal

from django.urls import reverse

from apps.core.testing import GymTestCase

from . import services


class PaymentTests(GymTestCase):
    def test_pending_partial_full(self):
        member = self.make_member()
        invoice = member.invoices.get()
        self.assertEqual((invoice.status, member.payments.count()), ("pending", 0))
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("fees_pending")), member.member_id)
        self.assertNotContains(self.client.get(reverse("fees_paid")), member.member_id)
        services.record_payment(invoice, 300, "cash", self.admin)
        invoice.refresh_from_db()
        self.assertEqual((invoice.status, invoice.pending_amount), ("partial", 700))
        payment = services.record_payment(invoice, 700, "upi", self.admin, transaction_id="UPI123")
        invoice.refresh_from_db()
        self.assertEqual((invoice.status, invoice.pending_amount), ("paid", 0))
        self.assertContains(self.client.get(reverse("fees_paid")), member.member_id)
        self.assertNotContains(self.client.get(reverse("fees_pending")), member.member_id)
        self.assertContains(self.client.get(reverse("receipt", args=[payment.pk])), payment.receipt_number)
        self.assertTrue(self.client.get(reverse("receipt", args=[payment.pk]) + "?format=pdf").content.startswith(b"%PDF"))
        for period in ["daily", "monthly"]:
            self.assertContains(self.client.get(reverse("collection_report", args=[period])), "1000")

    def test_overpayment_and_duplicate_reference_refused(self):
        a, b = self.make_member(), self.make_member("B")
        with self.assertRaises(ValueError):
            services.record_payment(a.invoices.get(), 1001, "cash", self.admin)
        services.record_payment(a.invoices.get(), 100, "upi", self.admin, transaction_id="X1")
        with self.assertRaises(ValueError):
            services.record_payment(b.invoices.get(), 100, "upi", self.admin, transaction_id="X1")

    def test_edit_and_void_are_audited(self):
        member = self.make_member(amount_paid=1000)
        payment = member.payments.get()
        services.edit_payment(payment.pk, self.admin, "typo", amount=Decimal("900"))
        self.assertEqual(member.invoices.get().status, "partial")
        with self.assertRaises(ValueError):
            services.edit_payment(payment.pk, self.admin, "", amount=Decimal("800"))
        services.edit_payment(payment.pk, self.admin, "bounced", is_void=True)
        self.assertEqual(member.invoices.get().status, "pending")
        self.assertEqual(payment.audits.count(), 2)
        self.assertEqual(member.payments.count(), 1)
