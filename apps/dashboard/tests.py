from django.urls import reverse

from apps.core.testing import GymTestCase


class DashboardTests(GymTestCase):
    def test_figures_come_from_records(self):
        self.make_member(amount_paid=1000)
        self.make_member("Owes", amount_paid=0)
        self.client.force_login(self.admin)
        stats = self.client.get(reverse("dashboard_stats")).json()
        self.assertEqual(stats["members"]["total"], 2)
        self.assertEqual(stats["members"]["active"], 2)
        self.assertEqual(stats["fees"], {"paid_members": 1, "pending_members": 1, "today": 1000, "month": 1000,
                                         "pending_total": 1000})
        self.assertEqual(stats["invoices"]["paid"], 1)
        self.assertContains(self.client.get("/"), "Recent registrations")
