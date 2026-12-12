from django.db import models
from django.db.models import Q

from apps.core.models import Sequence


class Attendance(models.Model):
    STATUSES = [("present", "Present"), ("checked_out", "Checked out")]
    CHECKOUT_TYPES = [("", "-"), ("auto", "Automatic"), ("manual", "Manual"), ("staff", "Staff")]

    attendance_id = models.CharField(max_length=20, unique=True, editable=False)
    member = models.ForeignKey("members.Member", on_delete=models.PROTECT, related_name="attendance")
    date = models.DateField(db_index=True)
    check_in = models.DateTimeField()
    scheduled_checkout = models.DateTimeField(db_index=True)
    check_out = models.DateTimeField(null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default="present")
    checkout_type = models.CharField(max_length=6, choices=CHECKOUT_TYPES, blank=True)
    source = models.CharField("Check-in method", max_length=20, default="Entrance QR")
    verification = models.CharField(max_length=30, default="Database verified")
    task_id = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ["-check_in", "-id"]
        constraints = [models.UniqueConstraint(fields=["member"], condition=Q(status="present"),
                                               name="one_open_visit_per_member")]

    def __str__(self):
        return f"{self.attendance_id} {self.member_id}"

    def save(self, *args, **kwargs):
        if not self.attendance_id:
            self.attendance_id = Sequence.next("attendance", "ATT-", 7)
        super().save(*args, **kwargs)
