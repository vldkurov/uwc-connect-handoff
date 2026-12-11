from io import BytesIO

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from PIL import Image as PILImage
from wagtail.images import get_image_model

from cms.models import CloudinaryMediaFile, DemoMediaFile

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_bytes_are_external_metadata_survives_new_storage_instances(fake_cloudinary):
    from cms.cloudinary_storage import CloudinaryMediaStorage

    name = default_storage.save("images/Photo.JPG", ContentFile(b"original-bytes"))
    row = CloudinaryMediaFile.objects.get(pk=name)
    assert row.public_id.startswith("uwc-connect-demo/") and row.public_id.endswith(".JPG")
    assert not DemoMediaFile.objects.exists()
    assert row.size == 14
    other = CloudinaryMediaStorage(**fake_cloudinary["options"])
    assert other.open(name).read() == b"original-bytes"
    assert other.url(name) == "/demo-media/images/Photo.JPG"
    assert other.get_created_time(name).tzinfo
    with pytest.raises(NotImplementedError):
        other.path(name)


def test_collision_never_overwrites_remote_files(fake_cloudinary):
    first = default_storage.save("same.png", ContentFile(b"first"))
    second = default_storage.save("same.png", ContentFile(b"second"))
    assert first != second
    assert default_storage.open(first).read() == b"first"
    assert default_storage.open(second).read() == b"second"
    assert len(fake_cloudinary["assets"]) == 2


def test_delete_is_deferred_until_database_commit(
    fake_cloudinary, django_capture_on_commit_callbacks
):
    name = default_storage.save("images/remove.png", ContentFile(b"remove"))
    asset = CloudinaryMediaFile.objects.get(pk=name).public_id
    with django_capture_on_commit_callbacks(execute=True):
        default_storage.delete(name)
        assert asset in fake_cloudinary["assets"]
    assert asset not in fake_cloudinary["assets"]
    assert not default_storage.exists(name)


def test_rollback_does_not_delete_cloudinary_file(
    fake_cloudinary, django_capture_on_commit_callbacks
):
    name = default_storage.save("images/keep.png", ContentFile(b"keep"))
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(RuntimeError):
            with transaction.atomic():
                default_storage.delete(name)
                raise RuntimeError("rollback")
    assert default_storage.open(name).read() == b"keep"


def test_account_mismatch_does_not_fetch_or_delete_other_cloud_assets(fake_cloudinary):
    name = default_storage.save("images/keep.png", ContentFile(b"keep"))
    CloudinaryMediaFile.objects.filter(pk=name).update(cloud_name="another-cloud")
    with pytest.raises(ImproperlyConfigured, match="different Cloudinary"):
        default_storage.open(name)
    with pytest.raises(ImproperlyConfigured):
        default_storage.delete(name)
    assert len(fake_cloudinary["assets"]) == 1


def test_size_limit_rejects_before_remote_upload(fake_cloudinary):
    with pytest.raises(ValueError, match="10 MiB"):
        default_storage.save("large", ContentFile(b"x" * (10 * 1024 * 1024 + 1)))
    assert not fake_cloudinary["assets"]
    assert not CloudinaryMediaFile.objects.exists()


def test_wagtail_upload_rendition_and_private_view_use_cloudinary(fake_cloudinary, client):
    data = BytesIO()
    PILImage.new("RGB", (80, 60), "blue").save(data, format="PNG")
    image = get_image_model().objects.create(
        title="Upload", file=ContentFile(data.getvalue(), name="upload.png")
    )
    rendition = image.get_rendition("fill-30x20|format-webp")
    assert rendition.width == 30 and rendition.height == 20
    assert CloudinaryMediaFile.objects.count() == 2
    assert not DemoMediaFile.objects.exists()
    for file in [image.file, rendition.file]:
        response = client.get(file.url)
        assert response.status_code == 200
        assert b"".join(response.streaming_content)


@pytest.mark.parametrize("status", [401, 403, 500])
def test_provider_errors_do_not_return_error_pages_as_images(fake_cloudinary, monkeypatch, status):
    name = default_storage.save("image.png", ContentFile(b"image"))
    fake_cloudinary["status"] = status
    with pytest.raises(OSError, match="could not be read"):
        default_storage.open(name)


def test_incomplete_and_missing_provider_files_fail_closed(fake_cloudinary):
    name = default_storage.save("image.png", ContentFile(b"image"))
    asset = CloudinaryMediaFile.objects.get(pk=name).public_id
    fake_cloudinary["assets"][asset] = b"bad"
    with pytest.raises(OSError, match="Incomplete"):
        default_storage.open(name)
    del fake_cloudinary["assets"][asset]
    with pytest.raises(FileNotFoundError):
        default_storage.open(name)


def test_cloudinary_collection_gate_runs_before_provider_download(
    fake_cloudinary, client, monkeypatch
):
    from django.contrib.auth import get_user_model
    from wagtail.models import Collection, CollectionViewRestriction
    import requests

    data = BytesIO()
    PILImage.new("RGB", (40, 30), "yellow").save(data, format="PNG")
    private = Collection.get_first_root_node().add_child(name="Private cloud media")
    CollectionViewRestriction.objects.create(collection=private, restriction_type="login")
    image = get_image_model().objects.create(
        title="Private", collection=private, file=ContentFile(data.getvalue(), name="private.png")
    )
    rendition = image.get_rendition("width-20")
    original_get = requests.get
    requests_seen = []

    def tracked_get(*args, **kwargs):
        requests_seen.append(True)
        return original_get(*args, **kwargs)

    monkeypatch.setattr(requests, "get", tracked_get)
    for url in (image.file.url, rendition.file.url):
        assert client.get(url).status_code == 404
    assert not requests_seen
    reader = get_user_model().objects.create_user(username="cloud-reader", password="test-only")
    client.force_login(reader)
    response = client.get(image.file.url)
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert b"".join(response.streaming_content) == data.getvalue()


def test_download_exception_does_not_leak_provider_access_url(fake_cloudinary, monkeypatch):
    import requests

    name = default_storage.save("images/example.png", ContentFile(b"image"))

    def fail(*args, **kwargs):
        raise requests.RequestException("sensitive-signed-provider-url")

    monkeypatch.setattr(requests, "get", fail)
    with pytest.raises(OSError) as error:
        default_storage.open(name)
    assert str(error.value) == "Cloudinary media download failed."
    assert error.value.__suppress_context__
