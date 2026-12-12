from django import forms

from apps.core.forms import DateInput
from apps.core.utils import today

from .models import Expense


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["name", "category", "amount", "payment_date", "method", "description"]
        widgets = {"payment_date": DateInput(), "description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["payment_date"].initial = today()
