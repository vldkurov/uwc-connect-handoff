from decimal import Decimal
from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from wagtail.models import PageViewRestriction

from cms.donation_demo import OWNER_SESSION_KEY, next_test_date
from cms.management.commands.bootstrap_demo import add_page
from cms.models import DonationPage, TestDonation as DemoDonation

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


@pytest.fixture
def recurring_pages(site_tree):
    en = add_page(
        site_tree["home"],
        DonationPage(
            title="Support UWC",
            slug="donate",
            locale=site_tree["home"].locale,
            paypal_url="https://paypal.me/UkrWelCen",
            body=[("link", {"label": "PayPal", "url": "http://paypal.me/UkrWelCen"})],
        ),
    )
    uk = add_page(
        site_tree["uk_home"],
        DonationPage(
            title="Підтримайте центр",
            slug="donate",
            locale=site_tree["uk_home"].locale,
            paypal_url=en.paypal_url,
            translation_key=en.translation_key,
        ),
    )
    return en, uk


def action_url(name, donation, language="en"):
    return reverse(
        f"test-donation-{name}", kwargs={"language": language, "donation_id": donation.pk}
    )


def start(client, *, frequency="MONTH", amount="12.50", language="en", **kwargs):
    response = client.post(
        f"/{language}/donate/", {"frequency": frequency, "custom_amount": amount, **kwargs}
    )
    assert response.status_code == 302
    assert response["Location"].startswith(f"/{language}/donations/test/")
    return DemoDonation.objects.latest("created_at"), response


@pytest.mark.parametrize("language", ["en", "uk"])
def test_test_form_exposes_all_frequencies_and_has_no_real_payment_links(
    client, recurring_pages, language
):
    response = client.get(f"/{language}/donate/")
    soup = BeautifulSoup(response.content, "html.parser")
    assert {field["value"] for field in soup.select('input[name="frequency"]')} == {
        "ONCE",
        "WEEK",
        "MONTH",
        "YEAR",
    }
    assert soup.select_one(".donation-test-notice")
    assert not soup.select('a[href*="paypal.me"], a[href*="paypal.com"]')
    assert not soup.select('input[type="password"], input[name="email"], input[name="card"]')


@pytest.mark.parametrize("frequency", ["ONCE", "WEEK", "MONTH", "YEAR"])
def test_complete_test_lifecycle_without_provider_calls(client, recurring_pages, frequency):
    with (
        patch(
            "cms.donations.paypal_donation_url",
            side_effect=AssertionError("Real handoff forbidden"),
        ),
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")),
    ):
        donation, response = start(client, frequency=frequency)
        assert donation.status == "REVIEW"
        assert donation.is_test
        assert donation.amount == Decimal("12.50")
        assert donation.currency == "GBP"
        assert donation.confirmed_at is None
        assert donation.next_occurrence is None
        assert client.get(response["Location"]).status_code == 200
        confirmation = client.post(
            action_url("confirm", donation), {"amount": "9999.00", "frequency": "DAY"}
        )
        assert confirmation.status_code == 302
        donation.refresh_from_db()
        assert donation.status == "CONFIRMED"
        assert donation.amount == Decimal("12.50")
        assert donation.frequency == frequency
        assert donation.next_occurrence == next_test_date(
            timezone.localtime(donation.confirmed_at), frequency
        )
        assert client.get(confirmation["Location"]).status_code == 200
        assert client.post(action_url("cancel", donation)).status_code == 302
        donation.refresh_from_db()
        assert donation.status == "CANCELLED"
        assert donation.cancelled_at is not None
        assert donation.next_occurrence is None


def test_repeated_confirmation_and_cancellation_are_idempotent(client, recurring_pages):
    donation, _ = start(client)
    client.post(action_url("confirm", donation))
    donation.refresh_from_db()
    original_confirmed, original_next = donation.confirmed_at, donation.next_occurrence
    client.post(action_url("confirm", donation))
    donation.refresh_from_db()
    assert (donation.confirmed_at, donation.next_occurrence) == (original_confirmed, original_next)
    assert DemoDonation.objects.count() == 1
    client.post(action_url("cancel", donation))
    donation.refresh_from_db()
    cancelled = donation.cancelled_at
    client.post(action_url("confirm", donation))
    client.post(action_url("cancel", donation))
    donation.refresh_from_db()
    assert donation.status == "CANCELLED"
    assert donation.cancelled_at == cancelled


def test_a_pending_test_can_be_cancelled_before_confirmation(client, recurring_pages):
    donation, _ = start(client)
    client.post(action_url("cancel", donation))
    donation.refresh_from_db()
    assert donation.status == "CANCELLED"
    assert donation.confirmed_at is None
    assert donation.next_occurrence is None


@pytest.mark.parametrize("action", ["detail", "confirm", "cancel"])
def test_another_browser_session_cannot_access_or_change_a_test_record(
    client, recurring_pages, action
):
    donation, _ = start(client)
    outsider = Client()
    response = (
        outsider.get(action_url(action, donation))
        if action == "detail"
        else outsider.post(action_url(action, donation))
    )
    assert response.status_code == 404
    donation.refresh_from_db()
    assert donation.status == "REVIEW"


def test_language_and_publication_restrictions_apply_to_receipts(client, recurring_pages):
    donation, _ = start(client)
    assert client.get(action_url("detail", donation, language="uk")).status_code == 404
    page = recurring_pages[0]
    PageViewRestriction.objects.create(page=page, restriction_type="login")
    assert client.get(action_url("detail", donation)).status_code == 404
    assert client.post(action_url("confirm", donation)).status_code == 404


def test_receipts_and_history_are_private_and_not_cached(client, recurring_pages):
    donation, response = start(client)
    receipt = client.get(response["Location"])
    assert "no-store" in receipt["Cache-Control"]
    history = client.get("/en/donations/test/")
    assert str(donation.pk).encode() in history.content
    assert "no-store" in history["Cache-Control"]
    assert str(donation.pk).encode() not in Client().get("/en/donations/test/").content


def test_mode_cannot_be_overridden_by_a_post_or_unconfigured_paypal_profile(
    client, recurring_pages
):
    page = recurring_pages[0]
    page.paypal_url = ""
    page.save_revision().publish()
    donation, response = start(client, test_mode="false", recipient="SomeoneElse", currency="USD")
    assert "paypal" not in response["Location"]
    assert donation.is_test
    assert donation.currency == "GBP"


def test_confirm_and_cancel_require_post_and_csrf(client, recurring_pages):
    donation, _ = start(client)
    for action in ("confirm", "cancel"):
        assert client.get(action_url(action, donation)).status_code == 405
        protected = Client(enforce_csrf_checks=True)
        protected.cookies = client.cookies.copy()
        assert protected.post(action_url(action, donation)).status_code == 403


def test_mode_off_closes_test_routes(client, recurring_pages, settings):
    donation, _ = start(client)
    settings.DONATIONS_TEST_MODE = False
    assert client.get(action_url("detail", donation)).status_code == 404
    assert client.get("/en/donations/test/").status_code == 404
    assert client.post(action_url("confirm", donation)).status_code == 404
    assert client.post(action_url("cancel", donation)).status_code == 404


@pytest.mark.parametrize(
    "changes", [{"is_test": False}, {"amount": -1}, {"frequency": "DAY"}, {"currency": "USD"}]
)
def test_database_does_not_allow_real_or_invalid_simulation_records(
    client, recurring_pages, changes
):
    donation, _ = start(client)
    with pytest.raises(IntegrityError), transaction.atomic():
        DemoDonation.objects.filter(pk=donation.pk).update(**changes)


@pytest.mark.parametrize(
    "data",
    [
        {"frequency": "DAY", "amount": "10.00"},
        {"frequency": "MONTH", "custom_amount": "NaN"},
        {"frequency": "YEAR", "custom_amount": "-5"},
    ],
)
def test_invalid_details_do_not_create_a_test_record(client, recurring_pages, data):
    assert client.post("/en/donate/", data).status_code == 400
    assert DemoDonation.objects.count() == 0


def test_original_paypal_link_blocks_are_routed_to_the_test_page(
    client, recurring_pages, site_tree
):
    article = site_tree["article"]
    article.body = [("link", {"label": "Original PayPal", "url": "http://paypal.me/UkrWelCen"})]
    article.save_revision().publish()
    soup = BeautifulSoup(client.get("/en/help/arrival-guide/").content, "html.parser")
    assert not soup.select('a[href*="paypal.me"]')
    assert soup.select_one(".resource-link a")["href"] == "/en/donate/"


def test_ukrainian_receipt_uses_ukrainian_period_and_status(client, recurring_pages):
    donation, response = start(client, language="uk", frequency="YEAR")
    html = client.get(response["Location"]).content.decode()
    assert "Щороку" in html
    assert "Тестовий режим" in html
    assert client.post(action_url("confirm", donation, language="uk")).status_code == 302
    html = client.get(response["Location"]).content.decode()
    assert "Тестову підписку активовано" in html


def test_recurring_submission_is_rejected_outside_test_mode(client, recurring_pages, settings):
    settings.DONATIONS_TEST_MODE = False
    response = client.post("/en/donate/", {"amount": "10.00", "frequency": "MONTH"})
    assert response.status_code == 400
    assert "Location" not in response
    assert DemoDonation.objects.count() == 0


def test_gbp_amount_is_unambiguous_even_with_a_different_browser_locale(client, recurring_pages):
    donation, response = start(client, amount="12.50")
    html = client.get(response["Location"], HTTP_ACCEPT_LANGUAGE="uk").content.decode()
    assert "£12.50" in html
    assert "£12,50" not in html
