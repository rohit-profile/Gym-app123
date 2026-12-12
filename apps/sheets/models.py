from django.db import models
from django.utils import timezone


class SyncJob(models.Model):
    """One durable row per (tab, record). Row content is built at send time, so it is always current."""
    tab = models.CharField(max_length=30)
    key = models.CharField(max_length=40)
    object_id = models.CharField(max_length=40)
    status = models.CharField(max_length=8, default="pending", db_index=True,
                              choices=[("pending", "Pending"), ("done", "Synced"), ("failed", "Failed")])
    version = models.PositiveIntegerField(default=1)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)
    next_try = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["tab", "key"], name="one_job_per_sheet_record")]


class SyncState(models.Model):
    lock_until = models.DateTimeField(null=True, blank=True)
    last_success = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
