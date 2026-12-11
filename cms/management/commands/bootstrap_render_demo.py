"""Seed a new hosted demo once; never reset later editorial work or passwords."""

import json
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.files.storage import default_storage, storages
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from wagtail.models import Site

from cms.models import HomePage
from cms.demo_storage import DatabaseMediaStorage
from cms.cloudinary_storage import CloudinaryMediaStorage
from cms.importing import LegacyContent, safe_media_path


class Command(BaseCommand):
    help = "Initialize an empty Render demo from sanitized public assets. Never reset content."

    @transaction.atomic
    def handle(self, *args, **options):
        if not getattr(settings, "RENDER_DEMO", False) or not settings.DONATIONS_TEST_MODE:
            raise CommandError("This command requires the protected Render demo profile.")
        if HomePage.objects.exists():
            self.stdout.write("Demo already initialized; content, media and accounts left intact.")
            return
        password = os.environ.get("DEMO_ADMIN_PASSWORD", "")
        if len(password) < 24:
            raise CommandError("Set a unique DEMO_ADMIN_PASSWORD of at least 24 characters.")
        if not isinstance(storages["default"], (CloudinaryMediaStorage, DatabaseMediaStorage)):
            raise CommandError("Render demo requires a supported persistent media storage.")
        source = settings.BASE_DIR / "assets/legacy-content.json"
        legacy = LegacyContent(json.loads(source.read_text()))
        names = {
            safe_media_path(row["content"])
            for row in legacy.rows["admin_pages.image"].values()
            if row.get("content")
        }
        for name in (
            "info2.jpg",
            "vol3.jpg",
            "shirts2.jpg",
            "entranceuwc.jpg",
            "centre_intro_1.jpg",
        ):
            if (settings.MEDIA_ROOT / "images" / name).is_file():
                names.add(f"images/{name}")
        # Wagtail reads file dimensions while importing image records.
        # Upload the bytes first, before creating image records. Cloudinary is external to SQL.
        for name in sorted(names):
            if not default_storage.exists(name):
                with (settings.MEDIA_ROOT / name).open("rb") as image_source:
                    stored = default_storage.save(name, File(image_source))
                if stored != name:
                    raise CommandError("Unexpected media collision; initialization rolled back.")
        call_command("bootstrap_demo", stdout=self.stdout)
        call_command("add_donation_pages", stdout=self.stdout)
        users = get_user_model()
        owner = users.objects.get(username="owner")
        owner.set_password(password)
        owner.email = os.environ.get("DEMO_ADMIN_EMAIL", "")
        owner.save(update_fields=["password", "email"])
        users.objects.filter(username__in=["publisher", "contributor"]).update(is_active=False)
        site = Site.objects.get(is_default_site=True)
        site.hostname = settings.RENDER_DEMO_HOSTNAME
        site.port = 443
        site.save(update_fields=["hostname", "port"])
        (settings.BASE_DIR / "var/LOCAL_ACCESS.md").unlink(missing_ok=True)
        call_command("update_index", stdout=self.stdout)
        self.stdout.write(
            self.style.SUCCESS("Hosted demo initialized. Credentials are not logged.")
        )
