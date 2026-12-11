from io import StringIO

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from wagtail.models import PageViewRestriction

from cms.management.commands.bootstrap_demo import add_page
from cms.models import DonationPage

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


@pytest.fixture
def giving_pages(site_tree):
    page = add_page(
        site_tree["home"],
        DonationPage(
            title="Support UWC",
            slug="donate",
            locale=site_tree["home"].locale,
            paypal_url="https://paypal.me/UkrWelCen",
        ),
    )
    uk_page = add_page(
        site_tree["uk_home"],
        DonationPage(
            title="Підтримайте центр",
            slug="donate",
            locale=site_tree["uk_home"].locale,
            paypal_url=page.paypal_url,
            translation_key=page.translation_key,
        ),
    )
    return page, uk_page


@pytest.mark.parametrize("url", ["/en/donate/", "/uk/donate/"])
def test_donation_page_and_translated_amount_form_render(client, giving_pages, url):
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert len(soup.select(".donation-amount input[type=radio]")) == 4
    assert soup.select_one('input[name="custom_amount"]')
    assert "Stefan Dezyk" not in response.content.decode()
    assert "Стефан Дезик" not in response.content.decode()
    assert soup.select_one("form[method=post] input[name=csrfmiddlewaretoken]")


def test_visible_donation_paths_point_to_the_current_language(client, giving_pages):
    response = client.get("/en/")
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one(".header-donate")["href"] == "/en/donate/"
    assert soup.select_one(".hero-giving a")["href"] == "/en/donate/"
    assert soup.select_one(".donation-callout a")["href"] == "/en/donate/"
    assert soup.select_one(".footer-donate")["href"] == "/en/donate/"
    soup = BeautifulSoup(client.get("/uk/").content, "html.parser")
    assert soup.select_one(".header-donate")["href"] == "/uk/donate/"


def test_valid_post_redirects_to_the_existing_paypal_profile_without_a_payment_side_effect(
    client, giving_pages, settings
):
    settings.DONATIONS_TEST_MODE = False
    response = client.post(
        "/en/donate/",
        {
            "amount": "10.00",
            "custom_amount": "12.50",
            "next": "https://evil.test",
            "recipient": "SomeoneElse",
        },
    )
    assert response.status_code == 302
    assert response["Location"] == "https://paypal.me/UkrWelCen/12.50GBP"


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"amount": "5.00", "custom_amount": "-1"},
        {"amount": "5.00", "custom_amount": "NaN"},
        {"amount": "2.00"},
        {"custom_amount": "10000.01"},
    ],
)
def test_invalid_post_stays_on_the_page_with_accessible_errors(client, giving_pages, data):
    response = client.post("/en/donate/", data)
    assert response.status_code == 400
    assert b'role="alert"' in response.content
    assert "Location" not in response


def test_donation_form_is_csrf_protected(giving_pages):
    assert (
        Client(enforce_csrf_checks=True).post("/en/donate/", {"amount": "10.00"}).status_code == 403
    )


def test_unconfigured_recipient_and_unsupported_methods_do_not_redirect(
    client, giving_pages, settings
):
    settings.DONATIONS_TEST_MODE = False
    page = giving_pages[0]
    page.paypal_url = ""
    page.save_revision().publish()
    assert client.post("/en/donate/", {"amount": "10.00"}).status_code == 400
    assert client.put("/en/donate/").status_code == 405


def test_preset_configuration_is_validated_before_publishing(site_tree):
    page = DonationPage(
        title="Donation",
        locale=site_tree["home"].locale,
        suggested_amounts="5, 5",
        paypal_url="https://example.org/",
    )
    with pytest.raises(ValidationError) as exc:
        page.clean()
    assert set(exc.value.message_dict) == {"suggested_amounts", "paypal_url"}


def test_unpublished_and_private_donation_pages_are_not_advertised(client, giving_pages):
    page = giving_pages[0]
    page.refresh_from_db()
    page.unpublish()
    assert not BeautifulSoup(client.get("/en/").content, "html.parser").select(".header-donate")
    assert client.get("/en/donate/").status_code == 404
    page.save_revision().publish()
    PageViewRestriction.objects.create(page=page, restriction_type="login")
    assert not BeautifulSoup(client.get("/en/").content, "html.parser").select(".header-donate")


def test_author_provenance_is_private_in_public_article_and_footer(client, site_tree):
    assert site_tree["article"].source_attribution == "Stefan Dezyk"
    for url in ["/en/", "/en/help/arrival-guide/", "/uk/help/arrival-guide/"]:
        html = client.get(url).content.decode()
        assert "Stefan Dezyk" not in html
        assert "Стефан Дезик" not in html


def test_content_setup_is_idempotent_and_keeps_accounts_and_editorial_changes(site_tree):
    owner = get_user_model().objects.create_superuser(
        username="existing-owner", password="test-only"
    )
    call_command("add_donation_pages", stdout=StringIO())
    assert DonationPage.objects.count() == 2
    page = DonationPage.objects.get(locale__language_code="en")
    page.title = "My fundraising page"
    page.save_revision().publish()
    call_command("add_donation_pages", stdout=StringIO())
    page.refresh_from_db()
    assert page.title == "My fundraising page"
    assert DonationPage.objects.count() == 2
    assert get_user_model().objects.filter(pk=owner.pk).exists()


def test_local_content_setup_refuses_production(settings):
    settings.LOCAL_DEMO = False
    with pytest.raises(CommandError, match="local demo"):
        call_command("add_donation_pages", stdout=StringIO())


def test_unapproved_donation_configuration_does_not_change_the_public_payment_target(
    client, giving_pages, settings
):
    settings.DONATIONS_TEST_MODE = False
    page = giving_pages[0]
    page.paypal_url = "https://paypal.me/DifferentRecipient"
    page.suggested_amounts = "99, 100"
    page.save_revision()
    response = client.post("/en/donate/", {"amount": "10.00"})
    assert response.status_code == 302
    assert response["Location"] == "https://paypal.me/UkrWelCen/10.00GBP"
