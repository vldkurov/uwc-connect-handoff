"""Local test donation lifecycle. This module never calls a payment provider."""

import calendar
from datetime import timedelta
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.http import Http404
from django.urls import reverse
from django.utils import timezone

from .donations import DonationFrequency, donation_amount, test_mode_enabled

OWNER_SESSION_KEY = "donation_test_owner"


def next_test_date(start, frequency):
    """Keep the same local calendar time and clamp month/year dates when necessary."""
    if frequency == DonationFrequency.ONCE:
        return None
    if frequency == DonationFrequency.WEEK:
        return start + timedelta(days=7)
    if frequency == DonationFrequency.MONTH:
        year = start.year + (start.month == 12)
        month = start.month % 12 + 1
    elif frequency == DonationFrequency.YEAR:
        year, month = start.year + 1, start.month
    else:
        raise ValidationError("Choose a supported donation frequency.")
    day = min(start.day, calendar.monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day)


def owner_key(request, *, create=False):
    value = request.session.get(OWNER_SESSION_KEY)
    if value:
        try:
            return UUID(value)
        except (ValueError, TypeError, AttributeError):
            pass
    if not create:
        return None
    key = uuid4()
    request.session[OWNER_SESSION_KEY] = str(key)
    return key


def start_test_donation(request, page, amount, frequency):
    from .models import TestDonation

    if not test_mode_enabled():
        raise Http404
    if frequency not in DonationFrequency.values:
        raise ValidationError("Choose a supported donation frequency.")
    donation = TestDonation(
        page=page,
        owner_key=owner_key(request, create=True),
        amount=donation_amount(amount),
        frequency=frequency,
    )
    donation.full_clean()
    donation.save()
    return donation


def confirm_test_donation(donation):
    from .models import TestDonation

    if not test_mode_enabled():
        raise Http404
    now = timezone.localtime(timezone.now())
    TestDonation.objects.filter(pk=donation.pk, status=TestDonation.Status.REVIEW).update(
        status=TestDonation.Status.CONFIRMED,
        confirmed_at=now,
        next_occurrence=next_test_date(now, donation.frequency),
    )
    donation.refresh_from_db()
    return donation


def cancel_test_donation(donation):
    from .models import TestDonation

    if not test_mode_enabled():
        raise Http404
    TestDonation.objects.filter(
        pk=donation.pk, status__in=[TestDonation.Status.REVIEW, TestDonation.Status.CONFIRMED]
    ).update(
        status=TestDonation.Status.CANCELLED, cancelled_at=timezone.now(), next_occurrence=None
    )
    donation.refresh_from_db()
    return donation


def detail_url(donation):
    return reverse(
        "test-donation-detail",
        kwargs={
            "language": donation.page.locale.language_code,
            "donation_id": donation.pk,
        },
    )
