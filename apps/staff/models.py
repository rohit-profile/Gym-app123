from django.conf import settings
from django.db import models

from apps.core.models import Sequence


class Staff(models.Model):
    ROLES = [("super_admin", "Super Admin"), ("manager", "Gym Manager"),
             ("receptionist", "Receptionist"), ("trainer", "Trainer")]
    STATUSES = [("active", "Active"), ("inactive", "Inactive")]

    staff_id = models.CharField(max_length=20, unique=True, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="staff_profile")
    name = models.CharField("Staff name", max_length=80)
    mobile = models.CharField("Mobile number", max_length=15, unique=True)
    email = models.EmailField(blank=True)
    role = models.CharField(max_length=20, choices=ROLES)
    salary = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    joining_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUSES, default="active")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "staff"

    def __str__(self):
        return f"{self.name} ({self.staff_id})"

    def save(self, *args, **kwargs):
        if not self.staff_id:
            self.staff_id = Sequence.next("staff", "ST-", 4)
        super().save(*args, **kwargs)
