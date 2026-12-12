from django import forms

from apps.core.forms import DateInput
from apps.core.utils import today
from apps.invoices.models import Invoice

from .models import METHODS


class PaymentForm(forms.Form):
    invoice = forms.ModelChoiceField(queryset=Invoice.objects.none(), label="Pending invoice")
    amount = forms.DecimalField(min_value=0.01, decimal_places=2, label="Amount (₹)")
    method = forms.ChoiceField(choices=METHODS, label="Payment method")
    transaction_id = forms.CharField(required=False, max_length=80, label="Transaction ID")
    paid_on = forms.DateField(widget=DateInput(), label="Payment date")
    notes = forms.CharField(required=False, max_length=200)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["invoice"]
        field.queryset = Invoice.objects.filter(status__in=["pending", "partial"]).select_related("member")
        field.label_from_instance = lambda i: (f"{i.invoice_number} · {i.member.full_name} "
                                               f"({i.member.member_id}) · ₹{i.pending_amount} due")
        self.fields["paid_on"].initial = today()


class PaymentEditForm(forms.Form):
    amount = forms.DecimalField(min_value=0.01, decimal_places=2, label="Amount (₹)")
    method = forms.ChoiceField(choices=METHODS)
    transaction_id = forms.CharField(required=False, max_length=80, label="Transaction ID")
    paid_on = forms.DateField(widget=DateInput(), label="Payment date")
    notes = forms.CharField(required=False, max_length=200)
    reason = forms.CharField(max_length=200, label="Reason for change")
