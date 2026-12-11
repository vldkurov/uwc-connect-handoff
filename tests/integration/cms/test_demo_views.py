from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from PIL import Image as PILImage
from wagtail.images import get_image_model
from wagtail.models import Collection, CollectionViewRestriction

from cms.demo_storage import DatabaseMediaStorage

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


@pytest.fixture
def image(settings):
    settings.RENDER_DEMO = True
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "cms.demo_storage.DatabaseMediaStorage"},
    }
    data = BytesIO()
    PILImage.new("RGB", (40, 30), "yellow").save(data, format="PNG")
    return get_image_model().objects.create(
        title="Public image", file=ContentFile(data.getvalue(), name="public.png")
    )


def test_image_and_rendition_are_served_with_debug_off(client, image, settings):
    settings.DEBUG = False
    for file in (image.file, image.get_rendition("width-20").file):
        response = client.get(file.url)
        assert response.status_code == 200
        assert response["Content-Type"] == "image/png"
        assert response["X-Content-Type-Options"] == "nosniff"
        assert b"".join(response.streaming_content)


def test_private_collection_cannot_be_bypassed_by_original_or_rendition_url(client, image):
    private = Collection.get_first_root_node().add_child(name="Private")
    CollectionViewRestriction.objects.create(collection=private, restriction_type="login")
    image.collection = private
    image.save(update_fields=["collection"])
    urls = [image.file.url, image.get_rendition("width-20").file.url]
    for url in urls:
        assert client.get(url).status_code == 404
    user = get_user_model().objects.create_user(username="reader", password="test-only")
    client.force_login(user)
    response = client.get(urls[0])
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    response.close()


def test_documents_and_unregistered_files_have_no_public_media_bypass(client, image):
    name = DatabaseMediaStorage().save(
        "documents/private.html", ContentFile(b"<script>alert(1)</script>")
    )
    assert client.get(DatabaseMediaStorage().url(name)).status_code == 404
    owner = get_user_model().objects.create_superuser(username="owner", password="test-only")
    client.force_login(owner)
    response = client.get(DatabaseMediaStorage().url(name))
    assert response.status_code == 200
    assert response["Content-Type"] == "application/octet-stream"
    assert response["Content-Disposition"].startswith("attachment;")
    response.close()


def test_demo_routes_disabled_for_local_profile(client, image, settings):
    settings.RENDER_DEMO = False
    assert client.get(image.file.url).status_code == 404
    assert client.get("/robots.txt").status_code == 404


def test_robots_and_media_only_allow_safe_methods(client, image):
    assert client.get("/robots.txt").content == b"User-agent: *\nDisallow: /\n"
    assert client.post(image.file.url).status_code == 405
    assert client.post("/robots.txt").status_code == 405
    assert client.get("/demo-media/images/missing.png").status_code == 404
