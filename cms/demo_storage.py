"""Small-dataset media storage for the temporary Render demo, not production media hosting."""

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.core.files.utils import validate_file_name
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseMediaStorage(Storage):
    def _open(self, name, mode="rb"):
        from .models import DemoMediaFile

        if mode not in {"r", "rb"}:
            raise ValueError("Demo media supports read-only file handles.")
        try:
            row = DemoMediaFile.objects.get(pk=name)
        except DemoMediaFile.DoesNotExist as exc:
            raise FileNotFoundError(name) from exc
        return ContentFile(bytes(row.content), name=name)

    def _save(self, name, content):
        from .models import DemoMediaFile

        validate_file_name(name, allow_relative_path=True)
        data = bytearray()
        for chunk in content.chunks():
            data.extend(chunk)
            if len(data) > 20 * 1024 * 1024:
                raise ValueError("Demo uploads are limited to 20 MiB per file.")
        while True:
            try:
                with transaction.atomic():
                    DemoMediaFile.objects.create(name=name, content=bytes(data), size=len(data))
                return name
            except IntegrityError:
                if not self.exists(name):
                    raise
                name = self.get_available_name(name, max_length=255)

    def exists(self, name):
        from .models import DemoMediaFile

        return DemoMediaFile.objects.filter(pk=name).exists()

    def delete(self, name):
        from .models import DemoMediaFile

        DemoMediaFile.objects.filter(pk=name).delete()

    def size(self, name):
        from .models import DemoMediaFile

        try:
            return DemoMediaFile.objects.values_list("size", flat=True).get(pk=name)
        except DemoMediaFile.DoesNotExist as exc:
            raise FileNotFoundError(name) from exc

    def url(self, name):
        validate_file_name(name, allow_relative_path=True)
        return reverse("demo-media", kwargs={"name": name})

    def get_modified_time(self, name):
        from .models import DemoMediaFile

        return DemoMediaFile.objects.values_list("modified_at", flat=True).get(pk=name)

    def get_created_time(self, name):
        from .models import DemoMediaFile

        return DemoMediaFile.objects.values_list("created_at", flat=True).get(pk=name)
