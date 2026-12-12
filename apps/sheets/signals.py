"""Every saved business record is queued for the sheet inside the same transaction."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from . import services
from .tabs import TABS

MODELS = {model for model, *_ in TABS.values()}


@receiver(post_save)
def queue_for_sheets(sender, instance, raw=False, **kwargs):
    if raw or sender not in MODELS:
        return
    services.enqueue_instance(instance)
    # Related summary rows change too.
    name = sender.__name__
    if name in {"Subscription", "Invoice"}:
        services.enqueue("Members", instance.member)
    if name == "Payment":
        services.enqueue("Members", instance.member)
        services.enqueue("Invoices", instance.invoice)
        services.enqueue("Fee Pending", instance.invoice)
