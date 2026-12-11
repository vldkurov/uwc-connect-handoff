"""Cloudinary media storage using the official SDK and private, byte-preserving assets."""

import logging
from pathlib import PurePosixPath
import re
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import requests
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.core.files.utils import validate_file_name
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils.deconstruct import deconstructible

logger = logging.getLogger(__name__)
MAX_FILE_BYTES = 10 * 1024 * 1024


def cloudinary_options(url, prefix="uwc-connect-demo"):
    """Parse settings without importing the SDK, which itself reads Django settings."""
    try:
        parsed = urlsplit(url)
        valid = (
            parsed.scheme == "cloudinary"
            and parsed.username
            and parsed.password
            and parsed.hostname
            and re.fullmatch(r"[a-zA-Z0-9_-]+", parsed.hostname)
            and parsed.port is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
            and re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", prefix)
        )
    except ValueError:
        valid = False
    if not valid:
        raise ImproperlyConfigured("Set a valid Cloudinary server credential and project prefix.")
    return {
        "cloud_name": parsed.hostname,
        "api_key": unquote(parsed.username),
        "api_secret": unquote(parsed.password),
        "prefix": prefix,
    }


@deconstructible
class CloudinaryMediaStorage(Storage):
    def __init__(self, cloud_name, api_key, api_secret, prefix="uwc-connect-demo"):
        self.credentials = dict(cloud_name=cloud_name, api_key=api_key, api_secret=api_secret)
        self.prefix = prefix

    def _record(self, name):
        from .models import CloudinaryMediaFile

        try:
            row = CloudinaryMediaFile.objects.get(pk=name)
        except CloudinaryMediaFile.DoesNotExist as exc:
            raise FileNotFoundError(name) from exc
        if row.cloud_name != self.credentials["cloud_name"] or not row.public_id.startswith(
            self.prefix + "/"
        ):
            raise ImproperlyConfigured("Media belong to a different Cloudinary account or project.")
        return row

    def _open(self, name, mode="rb"):
        import cloudinary.utils

        if mode not in {"r", "rb"}:
            raise ValueError("Media handles are read-only; save a new file to replace content.")
        row = self._record(name)
        url, _ = cloudinary.utils.cloudinary_url(
            row.public_id,
            resource_type="raw",
            type="private",
            version=row.version,
            secure=True,
            sign_url=True,
            **self.credentials,
        )
        data = bytearray()
        try:
            with requests.get(url, stream=True, timeout=(5, 30)) as response:
                if response.status_code == 404:
                    raise FileNotFoundError(name)
                if response.status_code != 200:
                    raise OSError("Cloudinary media could not be read.")
                for chunk in response.iter_content(64 * 1024):
                    data.extend(chunk)
                    if len(data) > min(row.size, MAX_FILE_BYTES):
                        raise OSError("Unexpected Cloudinary file size.")
        except requests.RequestException:
            # Provider URLs contain access signatures; do not leak them into error logs.
            raise OSError("Cloudinary media download failed.") from None
        if len(data) != row.size:
            raise OSError("Incomplete Cloudinary file.")
        return ContentFile(bytes(data), name=name)

    def _save(self, name, content):
        import cloudinary.exceptions
        import cloudinary.uploader

        from .models import CloudinaryMediaFile

        validate_file_name(name, allow_relative_path=True)
        data = bytearray()
        for chunk in content.chunks():
            data.extend(chunk)
            if len(data) > MAX_FILE_BYTES:
                raise ValueError("Cloudinary demo uploads are limited to 10 MiB per file.")
        public_id = f"{self.prefix}/{uuid4().hex}{PurePosixPath(name).suffix}"
        try:
            result = cloudinary.uploader.upload(
                ContentFile(bytes(data), name=name),
                public_id=public_id,
                resource_type="raw",
                type="private",
                overwrite=False,
                tags=["uwc-connect-demo"],
                **self.credentials,
            )
        except cloudinary.exceptions.Error:
            raise OSError("Cloudinary media upload failed.") from None
        if result.get("public_id") != public_id or result.get("bytes") != len(data):
            raise OSError("Unexpected Cloudinary upload response.")
        while True:
            try:
                with transaction.atomic():
                    CloudinaryMediaFile.objects.create(
                        name=name,
                        public_id=public_id,
                        cloud_name=self.credentials["cloud_name"],
                        size=len(data),
                        version=result["version"],
                    )
                return name
            except IntegrityError:
                if not self.exists(name):
                    raise
                name = self.get_available_name(name, max_length=255)

    def exists(self, name):
        from .models import CloudinaryMediaFile

        return CloudinaryMediaFile.objects.filter(pk=name).exists()

    def delete(self, name):
        from .models import CloudinaryMediaFile

        if not self.exists(name):
            return
        row = self._record(name)
        CloudinaryMediaFile.objects.filter(pk=name).delete()

        def remove_remote():
            import cloudinary.exceptions
            import cloudinary.uploader

            try:
                cloudinary.uploader.destroy(
                    row.public_id,
                    resource_type="raw",
                    type="private",
                    invalidate=True,
                    **self.credentials,
                )
            except cloudinary.exceptions.Error:
                logger.warning("Unreferenced demo media could not be removed from Cloudinary.")

        transaction.on_commit(remove_remote)

    def size(self, name):
        return self._record(name).size

    def url(self, name):
        validate_file_name(name, allow_relative_path=True)
        # Wagtail's collection/document access rules are checked before fetching private bytes.
        return reverse("demo-media", kwargs={"name": name})

    def get_created_time(self, name):
        return self._record(name).created_at

    def get_modified_time(self, name):
        return self._record(name).created_at
