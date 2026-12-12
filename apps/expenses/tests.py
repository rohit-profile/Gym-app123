from django.urls import reverse

from apps.core.testing import GymTestCase
from apps.core.utils import today

from .models import Expense
from .services import finance_summary


class ExpenseTests(GymTestCase):
    def test_crud_profit_and_export(self):
        self.make_member(amount_paid=1000)
        self.client.force_login(self.admin)
        data = {"name": "Power bill", "category": "electricity", "amount": "250", "payment_date": today(),
                "method": "upi"}
        self.client.post(reverse("expenses"), data)
        expense = Expense.objects.get()
        self.assertEqual(finance_summary()["net_profit"], 750)
        self.client.post(reverse("expense_edit", args=[expense.pk]), {**data, "amount": "300"})
        self.assertEqual(finance_summary()["net_profit"], 700)
        self.assertContains(self.client.get(reverse("expense_report") + "?format=csv"), "Power bill")
        self.client.post(reverse("expense_delete", args=[expense.pk]))
        self.assertEqual(finance_summary()["total_expenses"], 0)
