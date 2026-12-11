from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .donation_demo import cancel_test_donation, confirm_test_donation, detail_url, owner_key
from .donations import DONATION_COPY, DonationFrequency, test_mode_enabled
from .models import DonationPage, TestDonation


def visible_test_donations(request, language):
    if not test_mode_enabled() or language not in {"en", "uk"}:
        raise Http404
    key = owner_key(request)
    if key is None:
        return TestDonation.objects.none()
    pages = DonationPage.objects.live().public().filter(locale__language_code=language)
    return TestDonation.objects.filter(owner_key=key, page__in=pages).select_related("page__locale")


def donation_labels(donation, language):
    copy = DONATION_COPY[language]
    confirmed = donation.status == TestDonation.Status.CONFIRMED
    recurring = donation.frequency != DonationFrequency.ONCE
    if donation.status == TestDonation.Status.REVIEW:
        title = copy["test_review_title"]
    elif donation.status == TestDonation.Status.CANCELLED:
        title = copy["test_cancelled_title"]
    elif recurring:
        title = copy["test_active_title"]
    else:
        title = copy["test_confirmed_title"]
    return {
        "title": title,
        "frequency": copy[f"frequency_{donation.frequency.lower()}"],
        "status": copy[f"test_status_{donation.status.lower()}"],
        "confirm": copy["test_confirm_recurring" if recurring else "test_confirm_once"],
        "can_confirm": donation.status == TestDonation.Status.REVIEW,
        "can_cancel": donation.status
        in {TestDonation.Status.REVIEW, TestDonation.Status.CONFIRMED},
        "active_recurring": confirmed and recurring,
    }


@never_cache
@require_GET
def test_donation_detail(request, language, donation_id):
    donation = get_object_or_404(visible_test_donations(request, language), pk=donation_id)
    context = donation.page.get_context(request)
    context.update(test_donation=donation, test_labels=donation_labels(donation, language))
    return render(request, "cms/test_donation_detail.html", context)


@never_cache
@require_POST
def test_donation_confirm(request, language, donation_id):
    donation = get_object_or_404(visible_test_donations(request, language), pk=donation_id)
    confirm_test_donation(donation)
    return redirect(detail_url(donation))


@never_cache
@require_POST
def test_donation_cancel(request, language, donation_id):
    donation = get_object_or_404(visible_test_donations(request, language), pk=donation_id)
    cancel_test_donation(donation)
    return redirect(detail_url(donation))


@never_cache
@require_GET
def test_donation_history(request, language):
    donations = visible_test_donations(request, language).order_by("-created_at")
    items = Paginator(donations, 20).get_page(request.GET.get("page"))
    request.uwc_language = language
    return render(
        request,
        "cms/test_donation_history.html",
        {
            "page": DonationPage.objects.live()
            .public()
            .filter(locale__language_code=language)
            .first(),
            "language": language,
            "history": items,
            "test_rows": [
                {"donation": donation, "labels": donation_labels(donation, language)}
                for donation in items
            ],
        },
    )
