import json
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from PIL import Image as PILImage
from wagtail.models import Site

from cms.management.commands.bootstrap_demo import ARTICLE_CONFIG
from cms.models import DemoMediaFile, DonationPage, HomePage

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_hosted_bootstrap_is_disabled_locally():
    with pytest.raises(CommandError, match="protected Render"):
        call_command("bootstrap_render_demo")


def test_hosted_bootstrap_preserves_accounts_and_content_on_rerun(site_tree, settings):
    settings.RENDER_DEMO = True
    owner = get_user_model().objects.create_superuser(
        username="owner", password="keep-this-password"
    )
    before = owner.password
    call_command("bootstrap_render_demo", stdout=StringIO())
    owner.refresh_from_db()
    assert owner.password == before
    assert HomePage.objects.count() == 2


@pytest.mark.parametrize("cloudinary", [False, True])
def test_hosted_bootstrap_creates_secure_fresh_accounts_media_and_site(
    settings, tmp_path, monkeypatch, client, request, cloudinary
):
    settings.RENDER_DEMO = True
    settings.RENDER_DEMO_HOSTNAME = "uwc-demo.onrender.com"
    settings.BASE_DIR = tmp_path
    settings.MEDIA_ROOT = tmp_path / "media"
    if cloudinary:
        request.getfixturevalue("fake_cloudinary")
    else:
        settings.STORAGES = {
            **settings.STORAGES,
            "default": {"BACKEND": "cms.demo_storage.DatabaseMediaStorage"},
        }
    (tmp_path / "assets").mkdir()
    (settings.MEDIA_ROOT / "images").mkdir(parents=True)
    records = [
        {
            "model": "admin_pages.page",
            "pk": slug,
            "fields": {"slug": slug, "title_en": slug, "title_uk": slug},
        }
        for slug in ARTICLE_CONFIG
    ]
    for name in ["info2.jpg", "vol3.jpg", "shirts2.jpg", "entranceuwc.jpg", "centre_intro_1.jpg"]:
        PILImage.new("RGB", (20, 20), "blue").save(settings.MEDIA_ROOT / "images" / name)
        records.append(
            {"model": "admin_pages.image", "pk": name, "fields": {"content": f"images/{name}"}}
        )
    (tmp_path / "assets/legacy-content.json").write_text(json.dumps(records))
    with pytest.raises(CommandError, match="at least 24"):
        call_command("bootstrap_render_demo")
    password = "fresh-demo-only-credential-123456"
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", password)
    output = StringIO()
    call_command("bootstrap_render_demo", stdout=output)
    assert password not in output.getvalue()
    owner = get_user_model().objects.get(username="owner")
    assert owner.check_password(password)
    assert (
        not get_user_model()
        .objects.filter(username__in=["publisher", "contributor"], is_active=True)
        .exists()
    )
    assert HomePage.objects.count() == 2 and DonationPage.objects.count() == 2
    if cloudinary:
        from cms.models import CloudinaryMediaFile

        assert CloudinaryMediaFile.objects.count() == 5
        assert DemoMediaFile.objects.count() == 0
    else:
        assert DemoMediaFile.objects.count() == 5
    assert Site.objects.get(is_default_site=True).hostname == "uwc-demo.onrender.com"
    assert not (tmp_path / "var/LOCAL_ACCESS.md").exists()
    # Original files can disappear without affecting database media or renditions.
    for file in settings.MEDIA_ROOT.rglob("*.jpg"):
        file.unlink()
    assert client.get("/en/").status_code == 200
    assert client.get("/en/donate/").status_code == 200
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "do-not-reset")
    call_command("bootstrap_render_demo", stdout=StringIO())
    owner.refresh_from_db()
    assert owner.check_password(password)
