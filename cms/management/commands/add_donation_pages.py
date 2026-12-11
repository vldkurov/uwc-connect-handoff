"""Add the local fundraising entry points without resetting existing content."""

from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from wagtail.images import get_image_model

from cms.donations import DONATION_COPY, paypal_profile_url
from cms.models import ArticlePage, DonationPage, HomePage


class Command(BaseCommand):
    help = "Add bilingual donation pages to the local demo; leave existing pages unchanged."

    def add_arguments(self, parser):
        parser.add_argument("--paypal-url", default="https://paypal.me/UkrWelCen")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.LOCAL_DEMO:
            raise CommandError("This content setup command is for the local demo only.")
        profile = paypal_profile_url(options["paypal_url"])
        count = 0
        for home in HomePage.objects.all():
            if DonationPage.objects.child_of(home).exists():
                continue
            if home.get_children().filter(slug="donate").exists():
                raise CommandError(
                    f"A different page already uses /{home.slug}/donate/. Nothing was replaced."
                )
            language = home.locale.language_code
            copy = DONATION_COPY[language]
            source = (
                ArticlePage.objects.live()
                .public()
                .filter(locale=home.locale, slug="get-involved")
                .first()
            )
            body = []
            if source:
                include = False
                for block in source.body:
                    if block.block_type == "heading":
                        include = block.value in {"Fundraising", "Збір коштів"}
                    if include:
                        body.append((block.block_type, block.value))
            page = DonationPage(
                title="Support a warm welcome" if language == "en" else "Підтримайте теплий прийом",
                slug="donate",
                locale=home.locale,
                live=False,
                topic="support",
                introduction=copy["intro"],
                paypal_url=profile,
                suggested_amounts="5, 10, 20, 50",
                hero_image=get_image_model().objects.filter(file="images/vol3.jpg").first(),
                translation_key=uuid5(NAMESPACE_URL, "uwc-connect:donation-page"),
                source_attribution="Original UWC website" if body else "",
                body=body,
            )
            home.add_child(instance=page)
            page.save_revision().publish()
            count += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Added {count} donation pages. Existing pages and accounts were left intact."
            )
        )
