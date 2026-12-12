"""Storage backend that keeps uploads in the database (enabled with MEDIA_IN_DB=1)."""
import mimetypes
from urllib.parse import quote

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    def _model(self):
        from apps.core.models import StoredFile
        return StoredFile

    def _open(self, name, mode="rb"):
        try:
            row = self._model().objects.get(name=name)
        except self._model().DoesNotExist:
            raise FileNotFoundError(name)
        return ContentFile(bytes(row.data), name=name)

    def _save(self, name, content):
        content.seek(0)
        data = content.read()
        self._model().objects.update_or_create(name=name, defaults={
            "data": data, "size": len(data),
            "content_type": mimetypes.guess_type(name)[0] or "application/octet-stream"})
        return name

    def exists(self, name):
        return self._model().objects.filter(name=name).exists()

    def delete(self, name):
        self._model().objects.filter(name=name).delete()

    def size(self, name):
        return self._model().objects.values_list("size", flat=True).get(name=name)

    def url(self, name):
        return settings.MEDIA_URL + quote(name)

    def get_valid_name(self, name):
        return name
