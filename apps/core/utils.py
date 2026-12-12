import functools
import hashlib
import io
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.utils import timezone

from .models import ActivityLog


def today():
    return timezone.localdate()


def log(user, action, target="", details=""):
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    return ActivityLog.objects.create(user=user, action=action, target=str(target)[:120], details=details)


def parse_date(value, default=None):
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return default


def money(value):
    """Indian digit grouping: 1234567.5 -> 12,34,567.50"""
    value = Decimal(value or 0).quantize(Decimal("0.01"))
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{sign}{whole}" if frac == "00" else f"{sign}{whole}.{frac}"


def fmt(value):
    if value is None or value == "":
        return "-"
    if hasattr(value, "hour"):
        return timezone.localtime(value).strftime("%d %b %Y, %I:%M %p")
    if hasattr(value, "year"):
        return value.strftime("%d %b %Y")
    return str(value)


def client_ip(request):
    if settings.TRUST_PROXY:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            # The right-most entry is the one appended by our own proxy.
            return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "")


def rate_limited(request, scope, limit, window, extra=""):
    digest = hashlib.sha256(f"{scope}|{client_ip(request)}|{extra}".encode()).hexdigest()
    key = f"rl:{digest}"
    cache.add(key, 0, window)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, window)
        count = 1
    return count > limit


def rate_limit(scope, limit, window=60):
    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method == "POST" and rate_limited(request, scope, limit, window):
                return HttpResponse("Too many attempts. Please wait a minute and try again.", status=429)
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def validate_image(upload):
    """Re-encode uploads so only real raster images are ever stored."""
    from django.core.exceptions import ValidationError
    from django.core.files.base import ContentFile
    from PIL import Image, ImageOps

    if upload is None or not hasattr(upload, "content_type"):
        return upload
    if upload.size > 5 * 1024 * 1024:
        raise ValidationError("Image must be 5 MB or smaller.")
    try:
        upload.seek(0)
        image = Image.open(upload)
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValidationError("Upload a JPG, PNG or WEBP image.")
        image = ImageOps.exif_transpose(image)
        image.thumbnail((1200, 1200))
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError("That file is not a valid image.") from exc
    out = io.BytesIO()
    image.convert("RGBA").save(out, "PNG", optimize=True)
    stem = hashlib.sha256(out.getvalue()).hexdigest()[:24]
    return ContentFile(out.getvalue(), name=f"{stem}.png")


def validate_background(upload):
    """Wallpaper photos: re-encoded as a web-sized JPEG so a big phone photo does not slow every page."""
    from django.core.exceptions import ValidationError
    from django.core.files.base import ContentFile
    from PIL import Image, ImageOps

    if upload is None or not hasattr(upload, "content_type"):
        return upload
    if upload.size > 8 * 1024 * 1024:
        raise ValidationError("The photo must be 8 MB or smaller.")
    try:
        upload.seek(0)
        image = Image.open(upload)
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValidationError("Upload a JPG, PNG or WEBP photo.")
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((1920, 1280))
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError("That file is not a valid photo.") from exc
    out = io.BytesIO()
    image.save(out, "JPEG", quality=78, optimize=True, progressive=True)
    return ContentFile(out.getvalue(), name=f"bg-{hashlib.sha256(out.getvalue()).hexdigest()[:20]}.jpg")
