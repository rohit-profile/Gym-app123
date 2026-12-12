import io
import json
import zipfile
from pathlib import Path

from django.conf import settings
from django.core import serializers
from django.db import connection, transaction
from django.utils import timezone

BACKUP_APPS = ["auth.user", "core", "settings_app", "staff", "members", "membership", "invoices", "payments",
               "attendance", "expenses", "whatsapp", "sheets"]
MEDIA_FOLDERS = {"gym_logo", "member_photos", "signatures", "gym_stamps"}


def _backup_models():
    from django.apps import apps

    models = []
    for label in BACKUP_APPS:
        if "." in label:
            models.append(apps.get_model(label))
        else:
            models.extend(apps.get_app_config(label).get_models())
    return models


def build_backup():
    """Contains personal data and password hashes: store it somewhere private."""
    with transaction.atomic():
        objects = [obj for model in _backup_models() for obj in model._default_manager.order_by("pk")]
        data = serializers.serialize("json", objects)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data.json", data)
        root = Path(settings.MEDIA_ROOT)
        for folder in MEDIA_FOLDERS:
            for file in (root / folder).glob("*"):
                if file.is_file():
                    archive.write(file, f"media/{folder}/{file.name}")
    return f"gym-backup-{timezone.localtime():%Y%m%d-%H%M%S}.zip", out.getvalue()


def restore_backup(path):
    from apps.members.models import Member

    if Member.objects.exists():
        raise ValueError("Restore only into an empty database (this one already has members).")
    with zipfile.ZipFile(path) as archive:
        data = archive.read("data.json").decode()
        with transaction.atomic(), connection.constraint_checks_disabled():
            for model in reversed(_backup_models()):
                if model._meta.label_lower != "auth.user":
                    model._default_manager.all().delete()
            for obj in serializers.deserialize("json", data):
                obj.save()
            connection.check_constraints()
        root = Path(settings.MEDIA_ROOT)
        for name in archive.namelist():
            parts = Path(name).parts
            if len(parts) == 3 and parts[0] == "media" and parts[1] in MEDIA_FOLDERS:
                target = root / parts[1] / Path(parts[2]).name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(name))
