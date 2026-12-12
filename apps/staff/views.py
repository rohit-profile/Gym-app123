from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from apps.core.permissions import requires

from .forms import StaffForm
from .models import Staff
from .services import save_staff


@requires("staff.manage")
def index(request, pk=None):
    instance = get_object_or_404(Staff, pk=pk) if pk else None
    form = StaffForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        if instance and instance.user == request.user and (
                form.cleaned_data["status"] != "active" or form.cleaned_data["role"] != "super_admin"
        ) and not request.user.is_superuser:
            messages.error(request, "You cannot remove your own Super Admin access.")
        else:
            save_staff(form, request.user)
            messages.success(request, "Staff record saved.")
            return redirect("staff")
    return render(request, "staff/staff.html", {"form": form, "editing": instance,
                                                "staff_list": Staff.objects.select_related("user")})
