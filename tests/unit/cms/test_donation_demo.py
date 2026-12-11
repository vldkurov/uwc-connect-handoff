from datetime import datetime
from types import SimpleNamespace
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError

from cms.donation_demo import OWNER_SESSION_KEY, next_test_date, owner_key
from cms.donations import (
    DonationForm,
    parse_suggested_amounts,
    test_mode_enabled as demo_mode_enabled,
)


@pytest.mark.parametrize(
    "start,frequency,expected",
    [
        (datetime(2026, 1, 31, 10, 15), "MONTH", datetime(2026, 2, 28, 10, 15)),
        (datetime(2024, 1, 31, 10, 15), "MONTH", datetime(2024, 2, 29, 10, 15)),
        (datetime(2024, 2, 29, 10, 15), "YEAR", datetime(2025, 2, 28, 10, 15)),
        (datetime(2026, 12, 31, 10, 15), "MONTH", datetime(2027, 1, 31, 10, 15)),
        (datetime(2026, 11, 13, 10, 15), "WEEK", datetime(2026, 11, 20, 10, 15)),
        (datetime(2026, 11, 13, 10, 15), "ONCE", None),
    ],
)
def test_simulated_next_date_handles_calendar_boundaries(start, frequency, expected):
    assert next_test_date(start, frequency) == expected


def test_weekly_date_keeps_london_wall_clock_time_across_dst():
    start = datetime(2026, 3, 27, 10, 15, tzinfo=ZoneInfo("Europe/London"))
    result = next_test_date(start, "WEEK")
    assert result.hour == 10
    assert result.utcoffset().total_seconds() == 3600


def test_unknown_frequency_is_never_silently_accepted():
    with pytest.raises(ValidationError):
        next_test_date(datetime(2026, 11, 13), "DAY")


def test_session_owner_is_generated_only_for_a_submitted_test_donation():
    request = SimpleNamespace(session={})
    assert owner_key(request) is None
    assert request.session == {}
    key = owner_key(request, create=True)
    assert isinstance(key, UUID)
    assert owner_key(request) == key
    assert request.session[OWNER_SESSION_KEY] == str(key)


def test_invalid_owner_token_is_replaced_on_creation_only():
    request = SimpleNamespace(session={OWNER_SESSION_KEY: "invalid"})
    assert owner_key(request) is None
    key = owner_key(request, create=True)
    assert UUID(request.session[OWNER_SESSION_KEY]) == key


@pytest.mark.parametrize("frequency", ["ONCE", "WEEK", "MONTH", "YEAR"])
def test_recurring_frequency_and_custom_amount_are_validated_together(frequency):
    form = DonationForm(
        {"frequency": frequency, "custom_amount": "12.50"},
        presets=parse_suggested_amounts("5,10"),
        allow_recurring=True,
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["frequency"] == frequency


@pytest.mark.parametrize("frequency", ["DAY", "week", "<script>", "MONTHLY"])
def test_unrecognised_frequencies_are_rejected(frequency):
    assert not DonationForm(
        {"frequency": frequency, "amount": "10.00"},
        presets=parse_suggested_amounts("5,10"),
        allow_recurring=True,
    ).is_valid()


def test_real_paypal_handoff_does_not_accept_a_recurring_frequency():
    form = DonationForm(
        {"frequency": "MONTH", "amount": "10.00"},
        presets=parse_suggested_amounts("5,10"),
        allow_recurring=False,
    )
    assert not form.is_valid()


def test_mode_is_controlled_by_server_settings(settings):
    settings.DONATIONS_TEST_MODE = True
    assert demo_mode_enabled()
    settings.DONATIONS_TEST_MODE = False
    assert not demo_mode_enabled()
