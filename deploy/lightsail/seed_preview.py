"""Run once through manage.py shell after staging the checksum-pinned demo assets."""

from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import transaction
from django.test.utils import override_settings
from wagtail.models import Site

from cms.models import HomePage


def seed():
    if settings.DEBUG or not settings.DONATIONS_TEST_MODE:
        raise RuntimeError("Use the AWS preview settings.")
    if HomePage.objects.exists():
        print("Preview already initialized.")
        return

    access_file = settings.BASE_DIR / "var" / "LOCAL_ACCESS.md"
    try:
        with transaction.atomic(), override_settings(LOCAL_DEMO=True):
            call_command("bootstrap_demo", source=Path("/srv/uwc-connect/shared/legacy-content.json"))
            call_command("add_donation_pages")
            for account in get_user_model().objects.filter(
                username__in=["owner", "publisher", "contributor"]
            ):
                account.set_unusable_password()
                account.is_active = account.username == "owner"
                account.save(update_fields=["password", "is_active"])
            site = Site.objects.get(is_default_site=True)
            site.hostname = urlsplit(settings.WAGTAILADMIN_BASE_URL).hostname
            site.port = 443
            site.save(update_fields=["hostname", "port"])
            call_command("update_index")
    finally:
        access_file.unlink(missing_ok=True)


seed()
