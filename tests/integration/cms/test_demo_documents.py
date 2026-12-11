import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from wagtail.documents import get_document_model
from wagtail.models import Collection, CollectionViewRestriction

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


@pytest.mark.parametrize("cloudinary", [False, True])
def test_private_document_uses_wagtail_permissions_with_database_storage(
    client, settings, request, cloudinary
):
    settings.RENDER_DEMO = True
    settings.WAGTAILDOCS_SERVE_METHOD = "serve_view"
    if cloudinary:
        request.getfixturevalue("fake_cloudinary")
    else:
        settings.STORAGES = {
            **settings.STORAGES,
            "default": {"BACKEND": "cms.demo_storage.DatabaseMediaStorage"},
        }
    private = Collection.get_first_root_node().add_child(name="Private documents")
    CollectionViewRestriction.objects.create(collection=private, restriction_type="login")
    doc = get_document_model().objects.create(
        title="Private document",
        collection=private,
        file=ContentFile(b"private-pdf-content", name="private.pdf"),
    )
    assert client.get(doc.file.url).status_code == 404
    denied = client.get(doc.url)
    assert denied.status_code in {200, 302, 403}
    assert b"private-pdf-content" not in denied.content
    user = get_user_model().objects.create_user(username="document-reader", password="test-only")
    client.force_login(user)
    allowed = client.get(doc.url)
    assert allowed.status_code == 200
    assert b"".join(allowed.streaming_content) == b"private-pdf-content"
