from django.conf import settings
from django.db import models, transaction


class Sequence(models.Model):
    """Gap-tolerant, never-reused counters for business IDs."""
    key = models.CharField(max_length=40, primary_key=True)
    value = models.PositiveIntegerField(default=0)

    @classmethod
    def next(cls, key, prefix, width=5):
        with transaction.atomic():
            row, _ = cls.objects.select_for_update().get_or_create(key=key)
            row.value += 1
            row.save(update_fields=["value"])
            return f"{prefix}{row.value:0{width}d}"


class ActivityLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=120, blank=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.action} {self.target}"


class UserFlag(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="flag")
    must_change_password = models.BooleanField(default=False)


class StoredFile(models.Model):
    """Uploaded images kept in the database, for hosts (like Render's free plan) with a disk that is wiped on restart."""
    name = models.CharField(max_length=300, unique=True)
    content_type = models.CharField(max_length=80, default="application/octet-stream")
    data = models.BinaryField()
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
