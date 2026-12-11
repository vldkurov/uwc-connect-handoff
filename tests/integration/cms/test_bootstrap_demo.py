from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from wagtail.models import GroupApprovalTask, Workflow

from cms.management.commands.bootstrap_demo import Command

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_bootstrap_refuses_production_settings(settings):
    settings.LOCAL_DEMO = False
    with pytest.raises(CommandError, match="local demo"):
        call_command("bootstrap_demo")


def test_rerun_does_not_reset_existing_editorial_content(site_tree):
    before = site_tree["article"].title
    output = StringIO()
    call_command("bootstrap_demo", stdout=output)
    site_tree["article"].refresh_from_db()
    assert site_tree["article"].title == before
    assert "left intact" in output.getvalue()


def test_contributors_cannot_publish_and_publishers_approve_workflow(site_tree):
    command = Command()
    access = []
    command.setup_editorial(site_tree["root"], access)
    users = get_user_model()
    contributor = users.objects.get(username="contributor")
    publisher = users.objects.get(username="publisher")
    article = site_tree["article"]
    assert article.permissions_for_user(contributor).can_edit()
    assert not article.permissions_for_user(contributor).can_publish()
    assert article.permissions_for_user(publisher).can_publish()
    article.body = [("paragraph", "Pending contributor revision.")]
    article.save_revision(user=contributor)
    workflow = Workflow.objects.get(name="Editorial approval")
    state = workflow.start(article, contributor)
    assert state.status == "in_progress"
    assert state.current_task_state.task.specific.groups.filter(
        pk__in=publisher.groups.values("pk")
    ).exists()
    task = GroupApprovalTask.objects.get(name="Editorial approval")
    assert task.user_can_access_editor(article, publisher)
    assert task.get_actions(article, contributor) == []
    assert contributor.has_perm("simple_translation.submit_translation")
    task.on_action(state.current_task_state, publisher, "approve")
    state.refresh_from_db()
    assert state.status == "approved"
    assert (
        b"Pending contributor revision."
        in article.__class__.objects.get(pk=article.pk).body[0].value.encode()
    )
    assert len(access) == 3


def test_full_bootstrap_preserves_text_translations_contacts_and_hidden_states(
    settings, tmp_path, client
):
    import json
    from PIL import Image
    from wagtail.models import Page
    from cms.management.commands.bootstrap_demo import ARTICLE_CONFIG
    from cms.models import ArticlePage, HomePage, LocationPage

    settings.BASE_DIR = tmp_path
    settings.MEDIA_ROOT = tmp_path / "media"
    (settings.MEDIA_ROOT / "images").mkdir(parents=True)
    records = []
    for index, slug in enumerate(ARTICLE_CONFIG):
        pk = f"page-{index}"
        records.extend(
            [
                {
                    "model": "admin_pages.page",
                    "pk": pk,
                    "fields": {"slug": slug, "title_en": slug, "title_uk": f"УК {slug}"},
                },
                {
                    "model": "admin_pages.section",
                    "pk": f"section-{index}",
                    "fields": {
                        "page": pk,
                        "title_en": "Heading",
                        "title_uk": "Розділ",
                        "status": "PB",
                        "order": 0,
                    },
                },
                {
                    "model": "admin_pages.text",
                    "pk": f"text-{index}",
                    "fields": {
                        "content_en": f"Original English {slug}\r\nunchanged",
                        "content_uk": f"Український текст {slug}",
                    },
                },
                {
                    "model": "admin_pages.content",
                    "pk": f"content-{index}",
                    "fields": {
                        "section": f"section-{index}",
                        "object_id": f"text-{index}",
                        "content_type": ["admin_pages", "text"],
                        "status": "DY",
                        "order": 0,
                    },
                },
            ]
        )
    for name in ["info2.jpg", "vol3.jpg", "shirts2.jpg", "entranceuwc.jpg", "centre_intro_1.jpg"]:
        Image.new("RGB", (20, 20), "blue").save(settings.MEDIA_ROOT / "images" / name)
        records.append(
            {"model": "admin_pages.image", "pk": name, "fields": {"content": f"images/{name}"}}
        )
    records.extend(
        [
            {
                "model": "locations.division",
                "pk": "division",
                "fields": {"slug": "community", "title_en": "Community", "title_uk": "Громада"},
            },
            {
                "model": "locations.branch",
                "pk": "live",
                "fields": {
                    "division": "division",
                    "slug": "london",
                    "title_en": "London",
                    "title_uk": "Лондон",
                    "status": "DY",
                    "address": "London",
                },
            },
            {
                "model": "locations.branch",
                "pk": "hidden",
                "fields": {
                    "division": "division",
                    "slug": "hidden",
                    "title_en": "Hidden",
                    "title_uk": "Чернетка",
                    "status": "HD",
                },
            },
            {
                "model": "locations.email",
                "pk": "email",
                "fields": {"branch": "live", "email": "one@example.org / https://example.org/"},
            },
        ]
    )
    source = tmp_path / "sanitized.json"
    source.write_text(json.dumps(records))
    call_command("bootstrap_demo", source=source, stdout=StringIO())
    assert HomePage.objects.count() == 2
    assert ArticlePage.objects.count() == 32
    assert LocationPage.objects.count() == 4
    assert LocationPage.objects.live().count() == 2
    article = ArticlePage.objects.get(legacy_id="page-0", locale__language_code="en")
    assert [(block.block_type, block.value) for block in article.body][:2] == [
        ("heading", "Heading"),
        ("paragraph", "Original English home\r\nunchanged"),
    ]
    assert article.get_translations().get().locale.language_code == "uk"
    london = LocationPage.objects.get(legacy_id="live", locale__language_code="en")
    assert london.contact_email == "one@example.org"
    assert "one@example.org / https://example.org/" in london.body[-1].value
    assert get_user_model().objects.count() == 3
    assert (tmp_path / "var/LOCAL_ACCESS.md").stat().st_mode & 0o777 == 0o600
    for page in Page.objects.live().public().specific():
        if page.depth > 1:
            assert client.get(page.url).status_code == 200
