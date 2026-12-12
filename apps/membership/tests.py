from datetime import date, timedelta

from apps.core.testing import GymTestCase
from apps.core.utils import today

from . import services


class MembershipTests(GymTestCase):
    def test_end_dates(self):
        self.assertEqual(services.end_date_for(date(2026, 1, 15), 1, "months"), date(2026, 2, 14))
        self.assertEqual(services.end_date_for(date(2026, 1, 31), 1, "months"), date(2026, 2, 28))
        self.assertEqual(services.end_date_for(date(2026, 1, 1), 12, "months"), date(2026, 12, 31))
        self.assertEqual(services.end_date_for(date(2026, 1, 1), 15, "days"), date(2026, 1, 15))

    def test_renewal_keeps_history_and_new_invoice(self):
        member = self.make_member(amount_paid=1000)
        old = member.subscriptions.get()
        new = services.renew(member, self.admin, plan=self.plan, start_date=services.next_start_for(member))
        self.assertEqual(new.start_date, old.end_date + timedelta(days=1))
        self.assertEqual((member.subscriptions.count(), member.invoices.count()), (2, 2))
        self.assertEqual(member.invoices.get(subscription=old).status, "paid")
        self.assertEqual(new.invoice.status, "pending")

    def test_overlap_refused(self):
        member = self.make_member()
        with self.assertRaises(ValueError):
            services.create_subscription(member, self.plan, today())

    def test_freeze_unfreeze_extend_cancel(self):
        member = self.make_member()
        sub = member.subscriptions.get()
        end = sub.end_date
        services.freeze(sub, "travel", self.admin)
        sub.frozen_on = today() - timedelta(days=5)
        sub.save()
        services.unfreeze(sub, self.admin)
        self.assertEqual(sub.end_date, end + timedelta(days=5))
        services.extend(sub, 3, "goodwill", self.admin)
        self.assertEqual(sub.end_date, end + timedelta(days=8))
        services.cancel(sub, "moved", self.admin)
        self.assertEqual(sub.invoice.status, "cancelled")
        self.assertEqual(sub.events.count(), 5)
