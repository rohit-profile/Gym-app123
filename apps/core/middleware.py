from django.shortcuts import redirect

from .models import UserFlag


class ForcePasswordChangeMiddleware:
    """Temporary passwords must be replaced before anything else is usable."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if (user.is_authenticated and not request.path.startswith(("/password/", "/logout/", "/static/", "/media/"))
                and UserFlag.objects.filter(user=user, must_change_password=True).exists()):
            return redirect("password_change")
        return self.get_response(request)
