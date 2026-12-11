from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from cms.donations import (
    DONATION_COPY,
    DonationForm,
    donation_amount,
    parse_suggested_amounts,
    paypal_donation_url,
    paypal_profile_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.test/Charity",
        "https://paypal.me.evil.test/Charity",
        "http://paypal.me/Charity",
        "https://user@paypal.me/Charity",
        "https://paypal.me:443/Charity",
        "https://paypal.me/Charity/20",
        "https://paypal.me/Charity?next=evil",
        "https://paypal.me/Charity#fragment",
        "https://paypal.me/",
        "https://paypal.me/../Charity",
        "javascript:alert(1)",
    ],
)
def test_only_bare_https_paypal_me_profiles_are_accepted(url):
    with pytest.raises(ValidationError):
        paypal_profile_url(url)


def test_profile_url_is_canonical_and_amount_and_currency_are_explicit():
    assert paypal_profile_url("https://paypal.me/UkrWelCen/") == "https://paypal.me/UkrWelCen"
    assert (
        paypal_donation_url("https://paypal.me/UkrWelCen/", Decimal("12.50"))
        == "https://paypal.me/UkrWelCen/12.50GBP"
    )


@pytest.mark.parametrize(
    "value", ["NaN", "Infinity", "-Infinity", "0", "-1", "10000.01", "1.001", "not-money", None]
)
def test_invalid_amounts_cannot_be_redirected_to_paypal(value):
    with pytest.raises(ValidationError):
        donation_amount(value)


@pytest.mark.parametrize("value", ["", "5,5", "5.001", "0,10", "1,2,3,4,5,6,7", "one,two", "1e2"])
def test_cms_presets_are_bounded_and_unambiguous(value):
    with pytest.raises(ValidationError):
        parse_suggested_amounts(value)


def test_form_accepts_a_preset_and_prioritises_a_valid_custom_amount():
    presets = parse_suggested_amounts("5, 10, 20, 50")
    form = DonationForm({"amount": "10.00"}, presets=presets)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["amount_value"] == Decimal("10.00")
    form = DonationForm({"amount": "10.00", "custom_amount": "12.50"}, presets=presets)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["amount_value"] == Decimal("12.50")


def test_invalid_custom_amount_does_not_silently_fall_back_to_a_preset():
    form = DonationForm(
        {"amount": "10.00", "custom_amount": "0"}, presets=parse_suggested_amounts("5,10")
    )
    assert not form.is_valid()
    assert "custom_amount" in form.errors


def test_empty_form_and_unconfigured_presets_do_not_proceed():
    assert not DonationForm({}, presets=parse_suggested_amounts("5,10")).is_valid()
    assert not DonationForm(
        {"amount": "999.00"}, presets=parse_suggested_amounts("5,10")
    ).is_valid()


def test_form_supports_a_custom_amount_without_javascript():
    form = DonationForm(
        {"custom_amount": "25.00"}, presets=parse_suggested_amounts("5,10"), language="uk"
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["amount_value"] == Decimal("25.00")
    assert form.fields["custom_amount"].label == "Або введіть іншу суму"


def test_donation_copy_has_the_same_keys_in_both_languages():
    assert DONATION_COPY["en"].keys() == DONATION_COPY["uk"].keys()
