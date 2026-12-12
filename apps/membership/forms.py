from django import forms

from apps.core.forms import DateInput
from apps.core.permissions import has_perm
from apps.core.utils import today
from apps.payments.models import METHODS

from .models import Plan


class PlanForm(forms.ModelForm):
    class Meta:
        model = Plan
        fields = ["name", "membership_type", "duration", "duration_unit", "fee", "discount", "access_type",
                  "personal_training", "pt_charge", "locker", "additional_services", "services_charge",
                  "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}


class SubscriptionForm(forms.Form):
    plan = forms.ModelChoiceField(Plan.objects.filter(is_active=True), label="Membership plan")
    start_date = forms.DateField(widget=DateInput(), label="Membership start date")
    fee = forms.DecimalField(label="Membership fee (₹)", required=False, min_value=0, decimal_places=2,
                             help_text="Blank = plan price")
    registration_fee = forms.DecimalField(label="Registration fee (₹)", required=False, min_value=0, decimal_places=2)
    pt_charge = forms.DecimalField(label="Personal training (₹)", required=False, min_value=0, decimal_places=2)
    services_charge = forms.DecimalField(label="Additional services (₹)", required=False, min_value=0, decimal_places=2)
    discount = forms.DecimalField(label="Discount (₹)", required=False, min_value=0, decimal_places=2)
    coupon_discount = forms.DecimalField(label="Coupon discount (₹)", required=False, min_value=0, decimal_places=2)
    amount_paid = forms.DecimalField(label="Amount received now (₹)", required=False, min_value=0, decimal_places=2,
                                     help_text="Leave 0 if nothing was collected.")
    method = forms.ChoiceField(choices=METHODS, label="Payment method", required=False)
    transaction_id = forms.CharField(required=False, max_length=80)

    def __init__(self, *args, user, first=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["start_date"].initial = today()
        if not has_perm(user, "payments.record"):
            for name in ["amount_paid", "method", "transaction_id"]:
                del self.fields[name]
        if not first:
            self.fields["registration_fee"].help_text = "Usually 0 on renewal"

    def service_data(self):
        data = dict(self.cleaned_data)
        for name in ["registration_fee", "coupon_discount", "amount_paid"]:
            data[name] = data.get(name) or 0
        data["method"] = data.get("method") or "cash"
        data["transaction_id"] = data.get("transaction_id", "")
        return data
