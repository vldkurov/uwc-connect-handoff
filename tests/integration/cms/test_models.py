from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from wagtail.models import PageViewRestriction

from cms.management.commands.bootstrap_demo import add_page
from cms.models import ArticlePage, EventPage

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_saving_a_draft_revision_does_not_change_the_published_page(client, site_tree):
    article = site_tree["article"]
    article.title = "Unapproved replacement title"
    article.body = [("paragraph", "Unapproved draft-only content")]
    revision = article.save_revision()
    response = client.get("/en/help/arrival-guide/")
    assert response.status_code == 200
    assert b"Arrival guide" in response.content
    assert b"Unapproved draft-only" not in response.content
    revision.publish()
    response = client.get("/en/help/arrival-guide/")
    assert b"Unapproved replacement title" in response.content
    assert b"Unapproved draft-only content" in response.content


def test_related_pages_are_public_and_in_the_same_language(client, site_tree):
    response = client.get("/en/help/arrival-guide/")
    assert site_tree["draft"].pk not in [page.pk for page in response.context["related_pages"]]
    assert site_tree["uk_article"].pk not in [page.pk for page in response.context["related_pages"]]


def test_events_reject_an_end_before_the_start(site_tree):
    event = EventPage(
        title="Invalid event",
        starts_at=timezone.now(),
        ends_at=timezone.now() - timedelta(hours=1),
        venue="Local",
    )
    with pytest.raises(ValidationError) as error:
        event.clean()
    assert "ends_at" in error.value.message_dict


def test_directory_excludes_unpublished_places_and_deduplicates_organisations(client, site_tree):
    directory = site_tree["directory"]
    add_page(
        directory,
        site_tree["place"].__class__(
            title="Birmingham",
            slug="birmingham",
            locale=directory.locale,
            division_key="centres",
            division_name="Community centres",
            address="Birmingham",
        ),
    )
    response = client.get("/en/directory/")
    assert response.context["total_places"] == 2
    assert len(response.context["divisions"]) == 1
    assert b"Hidden Manchester" not in response.content


def test_private_pages_are_excluded_from_collections(client, site_tree):
    article = add_page(
        site_tree["help"],
        ArticlePage(title="Private guide", slug="private", locale=site_tree["home"].locale),
    )
    PageViewRestriction.objects.create(page=article, restriction_type="login")
    response = client.get("/en/help/")
    assert article.pk not in [page.pk for page in response.context["items"]]


def test_homepage_hides_restricted_and_draft_pathways(client, site_tree):
    home = site_tree["home"]
    article = site_tree["article"]
    PageViewRestriction.objects.create(page=article, restriction_type="login")
    home.pathways = [
        (
            "pathway",
            {"title": "Private pathway", "description": "Hidden", "page": article, "icon": "home"},
        ),
        (
            "pathway",
            {
                "title": "Draft pathway",
                "description": "Hidden",
                "page": site_tree["draft"],
                "icon": "home",
            },
        ),
    ]
    home.save_revision().publish()
    response = client.get("/en/")
    assert b"Private pathway" not in response.content
    assert b"Draft pathway" not in response.content
