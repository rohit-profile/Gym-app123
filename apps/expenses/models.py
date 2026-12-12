from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import Sequence
from apps.payments.models import METHODS


class Expense(models.Model):
    CATEGORIES = [("electricity", "Electricity"), ("rent", "Rent"), ("salary", "Staff Salary"),
                  ("equipment", "Equipment"), ("maintenance", "Maintenance"), ("cleaning", "Cleaning"),
                  ("other", "Other Expenses")]

    expense_id = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField("Expense name", max_length=100)
    category = models.CharField(max_length=12, choices=CATEGORIES)
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    payment_date = models.DateField(db_index=True)
    method = models.CharField("Payment method", max_length=6, choices=METHODS)
    description = models.TextField(blank=True)
    is_deleted = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["-payment_date", "-id"]

    def __str__(self):
        return f"{self.expense_id} {self.name}"

    def save(self, *args, **kwargs):
        if not self.expense_id:
            self.expense_id = Sequence.next("expense", "EXP-", 5)
        super().save(*args, **kwargs)
