from io import BytesIO

import pytest
from django.core.files.base import ContentFile
from django.core.exceptions import SuspiciousFileOperation
from PIL import Image as PILImage
from wagtail.images import get_image_model

from cms.demo_storage import DatabaseMediaStorage
from cms.models import DemoMediaFile

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_database_bytes_survive_new_storage_instance_and_disk_removal(tmp_path):
    storage = DatabaseMediaStorage()
    name = storage.save("images/example.png", ContentFile(b"persistent-data"))
    assert DatabaseMediaStorage().open(name).read() == b"persistent-data"
    assert storage.size(name) == 15
    assert storage.get_created_time(name).tzinfo
    assert storage.get_modified_time(name).tzinfo
    assert storage.url(name) == "/demo-media/images/example.png"
    with pytest.raises(NotImplementedError):
        storage.path(name)
    storage.delete(name)
    storage.delete(name)
    with pytest.raises(FileNotFoundError):
        storage.open(name)


def test_collision_preserves_both_files():
    storage = DatabaseMediaStorage()
    one = storage.save("images/same.png", ContentFile(b"one"))
    two = storage.save("images/same.png", ContentFile(b"two"))
    assert one != two
    assert storage.open(one).read() == b"one"
    assert storage.open(two).read() == b"two"


@pytest.mark.parametrize("name", ["../secret", "/secret", "images/../../secret"])
def test_storage_rejects_path_traversal(name):
    with pytest.raises(SuspiciousFileOperation):
        DatabaseMediaStorage().save(name, ContentFile(b"x"))


def test_size_limit_does_not_create_partial_row():
    with pytest.raises(ValueError, match="20 MiB"):
        DatabaseMediaStorage().save("big", ContentFile(b"x" * (20 * 1024 * 1024 + 1)))
    assert not DemoMediaFile.objects.exists()


def test_wagtail_image_upload_rendition_and_regeneration_use_database(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "cms.demo_storage.DatabaseMediaStorage"},
    }
    data = BytesIO()
    PILImage.new("RGB", (80, 60), "blue").save(data, format="PNG")
    image = get_image_model().objects.create(
        title="Upload", file=ContentFile(data.getvalue(), name="upload.png")
    )
    rendition = image.get_rendition("fill-30x20|format-webp")
    assert DatabaseMediaStorage().exists(image.file.name)
    assert DatabaseMediaStorage().exists(rendition.file.name)
    assert rendition.width == 30 and rendition.height == 20
    assert rendition.file.url.startswith("/demo-media/")
    assert get_image_model().objects.get(pk=image.pk).file.open().read() == data.getvalue()
