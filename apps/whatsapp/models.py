from django.db import models
from django.utils import timezone

KINDS = [("welcome", "New member welcome"), ("payment", "Payment confirmation"), ("receipt", "Payment receipt"),
         ("expiry", "Expiry reminder"), ("pending", "Pending fee reminder"), ("expired", "Membership expired"),
         ("renewal", "Renewal confirmation")]


class MessageTemplate(models.Model):
    kind = models.CharField(max_length=10, choices=KINDS, unique=True)
    template_name = models.CharField("Approved template name in Meta", max_length=120)
    language = models.CharField(max_length=10, default="en")
    enabled = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.get_kind_display()


class MessageLog(models.Model):
    STATUSES = [("queued", "Queued"), ("sending", "Sending"), ("sent", "Sent"), ("delivered", "Delivered"),
                ("read", "Read"), ("failed", "Failed"), ("skipped", "Skipped")]

    member = models.ForeignKey("members.Member", on_delete=models.PROTECT, related_name="messages")
    kind = models.CharField(max_length=10, choices=KINDS)
    dedupe_key = models.CharField(max_length=100, unique=True)
    to = models.CharField(max_length=16)
    parameters = models.JSONField(default=list)
    preview = models.TextField()
    status = models.CharField(max_length=10, choices=STATUSES, default="queued", db_index=True)
    wa_message_id = models.CharField(max_length=200, blank=True, db_index=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    scheduled_at = models.DateTimeField(default=timezone.now)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.get_kind_display()} to {self.to}"
