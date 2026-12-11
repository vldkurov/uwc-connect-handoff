"""Validate amounts and build links to the organisation's existing PayPal.Me profile."""

import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from django import forms
from django.conf import settings
from django.db.models import TextChoices
from django.core.exceptions import ValidationError

MIN_AMOUNT = Decimal("1.00")
MAX_AMOUNT = Decimal("10000.00")

DONATION_COPY = {
    "en": {
        "donate": "Donate",
        "support_work": "Support our work",
        "eyebrow": "A welcome, made possible by you",
        "heading": "Help keep the welcome going.",
        "intro": "Support the Ukrainian Welcome Centre and its work with displaced Ukrainians.",
        "choose": "Choose your gift",
        "one_off": "One-off donation · GBP",
        "custom": "Or enter a different amount",
        "custom_hint": "An amount entered here replaces the selection above. Minimum £1.",
        "continue": "Continue with PayPal",
        "review": "You will review the recipient and amount on PayPal before confirming your payment.",
        "secure": "Payment is completed on PayPal. We do not collect your card details.",
        "error": "Please check your amount.",
        "required": "Choose an amount or enter your own.",
        "unavailable": "Please contact the centre to arrange your donation.",
        "contact": "Contact the centre",
        "other_ways": "Other ways to make a difference",
        "volunteer": "Give your time and skills",
        "other_intro": "Volunteering, fundraising and sharing our work are also ways to support the centre.",
        "recipient": "PayPal recipient",
        "gift_hint": "Every contribution is welcome.",
    },
    "uk": {
        "donate": "Підтримати",
        "support_work": "Підтримати нашу роботу",
        "eyebrow": "Підтримка починається з вас",
        "heading": "Допоможіть продовжити нашу роботу.",
        "intro": "Підтримайте Український центр підтримки та його роботу з переміщеними українцями.",
        "choose": "Оберіть суму внеску",
        "one_off": "Разовий внесок · GBP",
        "custom": "Або введіть іншу суму",
        "custom_hint": "Введена тут сума замінить вибрану вище. Мінімум £1.",
        "continue": "Продовжити в PayPal",
        "review": "Перед підтвердженням платежу ви перевірите отримувача та суму на сайті PayPal.",
        "secure": "Платіж відбувається на сайті PayPal. Ми не збираємо дані вашої картки.",
        "error": "Будь ласка, перевірте суму.",
        "required": "Оберіть суму або введіть власну.",
        "unavailable": "Будь ласка, зв’яжіться з центром, щоб узгодити пожертву.",
        "contact": "Зв’язатися з центром",
        "other_ways": "Інші способи допомогти",
        "volunteer": "Поділіться часом та вміннями",
        "other_intro": "Волонтерство, збір коштів та поширення інформації про центр також допомагають нашій роботі.",
        "recipient": "Отримувач у PayPal",
        "gift_hint": "Кожен внесок має значення.",
    },
}


class DonationFrequency(TextChoices):
    ONCE = "ONCE", "One-off"
    WEEK = "WEEK", "Weekly"
    MONTH = "MONTH", "Monthly"
    YEAR = "YEAR", "Yearly"


def test_mode_enabled():
    return bool(getattr(settings, "DONATIONS_TEST_MODE", True))


def is_paypal_link(value):
    try:
        return urlsplit(value).hostname in {
            "paypal.me",
            "www.paypal.me",
            "paypal.com",
            "www.paypal.com",
        }
    except (ValueError, TypeError):
        return False


DONATION_COPY["en"].update(
    {
        "frequency": "How often would you like to give?",
        "frequency_once": "One-off",
        "frequency_week": "Every week",
        "frequency_month": "Every month",
        "frequency_year": "Every year",
        "test_badge": "Test mode · no charges",
        "test_notice": "This is a local simulation. No money is collected, no PayPal subscription is created and no card details are needed.",
        "test_choices": "One-off or regular · GBP",
        "test_continue": "Review test donation",
        "test_review_hint": "Choose an amount and frequency, then review your test donation here in the app.",
        "test_links_notice": "External payment links are disabled in test mode.",
        "test_review_title": "Review your test donation.",
        "test_review_intro": "These details belong to a test record. No payment has been made.",
        "test_active_title": "Your test subscription is active.",
        "test_confirmed_title": "Your test donation is confirmed.",
        "test_cancelled_title": "Your test donation is cancelled.",
        "test_confirm_recurring": "Confirm test subscription",
        "test_confirm_once": "Confirm test donation",
        "test_cancel": "Cancel test donation",
        "test_new": "Start another test donation",
        "test_summary": "Your test donation",
        "test_amount": "Amount per contribution",
        "test_status": "Test status",
        "test_next_date": "Next simulated date",
        "test_next_hint": "This is an illustrative calendar date. No automatic charges or background payments will run.",
        "test_reference": "Test reference",
        "test_status_review": "Awaiting confirmation",
        "test_status_confirmed": "Confirmed · test only",
        "test_status_cancelled": "Cancelled · test only",
        "test_history": "Your test activity",
        "test_history_intro": "Test donations from this browser session. These are not real payments.",
        "test_history_empty": "You have no test donations in this language yet.",
        "test_view": "View details",
    }
)
DONATION_COPY["uk"].update(
    {
        "frequency": "Як часто ви бажаєте допомагати?",
        "frequency_once": "Одноразово",
        "frequency_week": "Щотижня",
        "frequency_month": "Щомісяця",
        "frequency_year": "Щороку",
        "test_badge": "Тестовий режим · без списань",
        "test_notice": "Це локальна симуляція. Кошти не збираються, підписка в PayPal не створюється, дані картки не потрібні.",
        "test_choices": "Разовий або регулярний внесок · GBP",
        "test_continue": "Перевірити тестовий внесок",
        "test_review_hint": "Оберіть суму та періодичність, а потім перевірте тестовий внесок у застосунку.",
        "test_links_notice": "Зовнішні платіжні посилання вимкнено в тестовому режимі.",
        "test_review_title": "Перевірте тестовий внесок.",
        "test_review_intro": "Ці дані належать тестовому запису. Жодного платежу не здійснено.",
        "test_active_title": "Тестову підписку активовано.",
        "test_confirmed_title": "Тестовий внесок підтверджено.",
        "test_cancelled_title": "Тестовий внесок скасовано.",
        "test_confirm_recurring": "Підтвердити тестову підписку",
        "test_confirm_once": "Підтвердити тестовий внесок",
        "test_cancel": "Скасувати тестовий внесок",
        "test_new": "Створити новий тестовий внесок",
        "test_summary": "Ваш тестовий внесок",
        "test_amount": "Сума кожного внеску",
        "test_status": "Тестовий статус",
        "test_next_date": "Наступна умовна дата",
        "test_next_hint": "Це умовна календарна дата. Автоматичних списань чи фонових платежів не буде.",
        "test_reference": "Тестовий номер",
        "test_status_review": "Очікує підтвердження",
        "test_status_confirmed": "Підтверджено · лише тест",
        "test_status_cancelled": "Скасовано · лише тест",
        "test_history": "Ваші тестові внески",
        "test_history_intro": "Тестові внески цього сеансу браузера. Це не реальні платежі.",
        "test_history_empty": "У вас ще немає тестових внесків цією мовою.",
        "test_view": "Переглянути",
    }
)


def paypal_profile_url(value):
    """Accept only a bare HTTPS PayPal.Me profile, never a caller-provided redirect."""
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme == "https"
            and parsed.netloc.lower() == "paypal.me"
            and not parsed.query
            and not parsed.fragment
            and re.fullmatch(r"/[A-Za-z0-9]{1,20}/?", parsed.path)
        ):
            return f"https://paypal.me/{parsed.path.strip('/')}"
    except ValueError:
        pass
    raise ValidationError(
        "Use an HTTPS PayPal.Me profile, for example https://paypal.me/YourCentre."
    )


def donation_amount(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or not MIN_AMOUNT <= amount <= MAX_AMOUNT:
            raise ValueError
        if amount != amount.quantize(Decimal("0.01")):
            raise ValueError
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationError(
            "Enter an amount from £1 to £10,000 with at most two decimal places."
        ) from exc


def parse_suggested_amounts(value):
    values = [part.strip() for part in value.split(",")]
    if not 1 <= len(values) <= 6 or any(
        not re.fullmatch(r"\d+(?:\.\d{1,2})?", part) for part in values
    ):
        raise ValidationError(
            "Enter one to six amounts, separated by commas, for example 5, 10, 20, 50."
        )
    amounts = [donation_amount(part) for part in values]
    if len(set(amounts)) != len(amounts):
        raise ValidationError("Suggested amounts must be different.")
    return amounts


def paypal_donation_url(profile, amount):
    return f"{paypal_profile_url(profile)}/{donation_amount(amount):.2f}GBP"


class DonationForm(forms.Form):
    frequency = forms.ChoiceField(required=False, widget=forms.RadioSelect)
    amount = forms.ChoiceField(required=False, widget=forms.RadioSelect)
    custom_amount = forms.DecimalField(
        required=False,
        min_value=MIN_AMOUNT,
        max_value=MAX_AMOUNT,
        max_digits=7,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={
                "min": "1",
                "max": "10000",
                "step": "0.01",
                "inputmode": "decimal",
                "placeholder": "£",
                "aria-describedby": "custom-amount-hint",
            }
        ),
    )

    def __init__(self, *args, presets, language="en", allow_recurring=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.copy = DONATION_COPY[language]
        frequencies = DonationFrequency.values if allow_recurring else [DonationFrequency.ONCE]
        self.fields["frequency"].choices = [
            (frequency, self.copy[f"frequency_{frequency.lower()}"]) for frequency in frequencies
        ]
        self.fields["frequency"].initial = DonationFrequency.ONCE
        self.fields["frequency"].label = self.copy["frequency"]
        self.fields["amount"].choices = [
            (f"{amount:.2f}", f"£{amount.normalize():f}") for amount in presets
        ]
        self.fields["amount"].initial = f"{presets[min(1, len(presets) - 1)]:.2f}"
        self.fields["custom_amount"].label = self.copy["custom"]
        for field in self.fields.values():
            field.error_messages.update(
                {
                    key: self.copy["error"]
                    for key in (
                        "invalid",
                        "min_value",
                        "max_value",
                        "max_digits",
                        "max_decimal_places",
                        "max_whole_digits",
                        "invalid_choice",
                    )
                }
            )

    def clean(self):
        cleaned = super().clean()
        custom = cleaned.get("custom_amount")
        selected = cleaned.get("amount")
        if self.errors:
            return cleaned
        if custom is None and not selected:
            raise ValidationError(self.copy["required"])
        cleaned["amount_value"] = donation_amount(custom if custom is not None else selected)
        cleaned["frequency"] = cleaned.get("frequency") or DonationFrequency.ONCE
        return cleaned
