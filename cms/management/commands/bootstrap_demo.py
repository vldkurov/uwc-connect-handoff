import json
import secrets
from datetime import timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from wagtail.images import get_image_model
from wagtail.models import (
    Collection,
    GroupApprovalTask,
    GroupCollectionPermission,
    GroupPagePermission,
    Locale,
    Page,
    Site,
    Workflow,
    WorkflowPage,
    WorkflowTask,
)

from cms.importing import (
    first_valid_email,
    LegacyContent,
    safe_external_url,
    safe_media_path,
    translated,
)
from cms.models import ArticlePage, CollectionPage, DirectoryPage, EventPage, HomePage, LocationPage

# This mapping changes information architecture, never original article wording.
ARTICLE_CONFIG = {
    "home": ("community", "centre", "info2.jpg", "welcome"),
    "arrivals": ("help", "arriving", "centre_intro_1.jpg", "arrivals"),
    "pre-arrivals-and-visas": ("help", "arriving", "entranceuwc.jpg", "pre-arrivals-and-visas"),
    "after-you-are-here": ("help", "settling", "homeliving_1.jpg", "after-you-are-here"),
    "visas-and-upe": ("help", "settling", "upe_leaflet.png", "visas-and-upe"),
    "important-contacts": ("help", "settling", "info1.jpg", "important-contacts"),
    "for-refugees": ("help", "arriving", "info2.jpg", "for-refugees"),
    "sponsor-a-refugee": ("help", "support", "homes4ukr.jpg", "sponsor-a-refugee"),
    "ukrainian-heritage": ("community", "community", "shirts2.jpg", "ukrainian-heritage"),
    "get-involved": ("community", "support", "vol3.jpg", "get-involved"),
    "our-impact": ("community", "centre", "Picture2_king.png", "our-impact"),
    "uwc-in-the-news": ("community", "centre", "centreopening1.jpg", "uwc-in-the-news"),
    "schedule-and-workshops": ("community", "community", "window1.jpg", "schedule-and-workshops"),
    "our-distinguished-guests": (
        "community",
        "centre",
        "Picture2_king.png",
        "our-distinguished-guests",
    ),
    "about-us": ("home", "centre", "centre_intro_1.jpg", "about-us"),
    "contact": ("home", "centre", "entranceuwc.jpg", "contact"),
}

HOME_COPY = {
    "en": {
        "hero": "Help, heart,\nand home.",
        "intro": "The Ukrainian Welcome Centre is a non-profit organisation dedicated to aiding and supporting displaced persons from Ukraine.",
        "help": "Find the support you need",
        "help_intro": "Practical information for arriving, settling in and building a life in the UK.",
        "community": "A little closer to home",
        "community_intro": "Explore Ukrainian culture, the life of the centre and ways to get involved.",
        "directory": "Find your community",
        "directory_intro": "Ukrainian organisations, community branches and places of worship across the UK.",
        "events": "What’s on",
        "events_intro": "Upcoming events and gatherings at the Ukrainian Welcome Centre.",
        "pathways": [
            (
                "Before you arrive",
                "Prepare for your journey to the UK.",
                "pre-arrivals-and-visas",
                "arrival",
            ),
            (
                "Finding your feet",
                "Practical support for your first steps and beyond.",
                "after-you-are-here",
                "home",
            ),
            (
                "Staying connected",
                "Keep your culture close and find your community.",
                "ukrainian-heritage",
                "people",
            ),
            (
                "Making a difference",
                "Share your time, skills and support.",
                "get-involved",
                "heart",
            ),
        ],
        "features": [
            (
                "ukrainian-heritage",
                "Culture that connects us",
                "Stay connected to your Ukrainian heritage.",
                "shirts2.jpg",
            ),
            (
                "get-involved",
                "A welcome, made together",
                "Volunteer your time and skills to support Ukrainians in the UK.",
                "vol3.jpg",
            ),
            (
                "about-us",
                "Step inside our centre",
                "Get to know the people and the story behind the Ukrainian Welcome Centre.",
                "info2.jpg",
            ),
        ],
    },
    "uk": {
        "hero": "Допомога,\nсерце, дім.",
        "intro": "Український центр підтримки — це некомерційна організація, яка допомагає та підтримує переміщених осіб з України.",
        "help": "Знайдіть потрібну підтримку",
        "help_intro": "Практична інформація про прибуття, облаштування та життя у Великій Британії.",
        "community": "Трохи ближче до дому",
        "community_intro": "Українська культура, життя центру та можливості долучитися до спільноти.",
        "directory": "Знайдіть свою громаду",
        "directory_intro": "Українські організації, осередки громади та церкви по всій Великій Британії.",
        "events": "Події",
        "events_intro": "Майбутні події та зустрічі в Українському центрі підтримки.",
        "pathways": [
            (
                "Перед прибуттям",
                "Підготуйтеся до подорожі до Великої Британії.",
                "pre-arrivals-and-visas",
                "arrival",
            ),
            (
                "Перші кроки",
                "Практична підтримка для облаштування та життя.",
                "after-you-are-here",
                "home",
            ),
            (
                "Зв’язок з Україною",
                "Збережіть свою культуру та знайдіть спільноту.",
                "ukrainian-heritage",
                "people",
            ),
            (
                "Допомогти іншим",
                "Поділіться своїм часом, вміннями та підтримкою.",
                "get-involved",
                "heart",
            ),
        ],
        "features": [
            (
                "ukrainian-heritage",
                "Культура, що єднає",
                "Залишайтеся на зв’язку з українською спадщиною.",
                "shirts2.jpg",
            ),
            (
                "get-involved",
                "Створюємо підтримку разом",
                "Допомагайте українцям, ділячись часом та вміннями.",
                "vol3.jpg",
            ),
            (
                "about-us",
                "Завітайте до нашого центру",
                "Познайомтеся з людьми та історією Українського центру підтримки.",
                "info2.jpg",
            ),
        ],
    },
}


def translation_key(value):
    return uuid5(NAMESPACE_URL, f"uwc-connect:{value}")


def add_page(parent, page, *, publish=True):
    page.live = False
    parent.add_child(instance=page)
    revision = page.save_revision()
    if publish:
        revision.publish()
    return page


class Command(BaseCommand):
    help = "Import the sanitized local handover into an empty UWC Connect database. Never resets content."

    def add_arguments(self, parser):
        parser.add_argument(
            "--source", type=Path, default=settings.BASE_DIR / "assets" / "legacy-content.json"
        )

    def handle(self, *args, **options):
        if not settings.LOCAL_DEMO:
            raise CommandError("Demo bootstrap is allowed only in local demo settings.")
        if HomePage.objects.exists():
            self.stdout.write(
                "Already bootstrapped. Existing editorial changes and accounts were left intact."
            )
            return
        source = options["source"]
        if not source.is_file():
            raise CommandError(
                "Sanitized content is missing. See README.md for the explicit local copy step."
            )
        try:
            legacy = LegacyContent(json.loads(source.read_text()))
        except (ValueError, KeyError) as exc:
            raise CommandError(str(exc)) from exc
        for item in legacy.rows["admin_pages.image"].values():
            if item.get("content"):
                path = safe_media_path(item["content"])
                if not (settings.MEDIA_ROOT / path).is_file():
                    raise CommandError(f"Missing local media: {path}")
        access = []
        with transaction.atomic():
            root = Page.get_first_root_node()
            # Only remove Wagtail's stock, empty welcome page, on a new database.
            for stock in root.get_children():
                if (
                    stock.specific_class == Page
                    and stock.slug == "home"
                    and stock.title == "Welcome to your new Wagtail site!"
                ):
                    stock.delete()
            images = {}
            for item in legacy.rows["admin_pages.image"].values():
                path = item.get("content")
                if path and path not in images:
                    photo = get_image_model()(title=Path(path).stem.replace("_", " "), file=path)
                    photo.full_clean()
                    photo.save()
                    images[path] = photo
            for name in (
                "info2.jpg",
                "vol3.jpg",
                "shirts2.jpg",
                "entranceuwc.jpg",
                "centre_intro_1.jpg",
            ):
                path = f"images/{name}"
                if path not in images and (settings.MEDIA_ROOT / path).is_file():
                    images[path] = get_image_model().objects.create(
                        title=Path(name).stem, file=path
                    )
            for language in ("en", "uk"):
                locale, _ = Locale.objects.get_or_create(language_code=language)
                copy = HOME_COPY[language]
                home = add_page(
                    root,
                    HomePage(
                        title="Ukrainian Welcome Centre"
                        if language == "en"
                        else "Український центр підтримки",
                        slug=language,
                        locale=locale,
                        translation_key=translation_key("home"),
                        hero_title=copy["hero"],
                        introduction=copy["intro"],
                        hero_image=images.get("images/info2.jpg"),
                        source_attribution="Stefan Dezyk · original website content",
                    ),
                )
                parents = {"home": home}
                for key, kind in [
                    ("help", "guides"),
                    ("community", "community"),
                    ("events", "events"),
                ]:
                    parents[key] = add_page(
                        home,
                        CollectionPage(
                            title=copy[key],
                            introduction=copy[f"{key}_intro"],
                            slug=key,
                            locale=locale,
                            collection_kind=kind,
                            translation_key=translation_key(key),
                        ),
                    )
                directory = add_page(
                    home,
                    DirectoryPage(
                        title=copy["directory"],
                        slug="directory",
                        introduction=copy["directory_intro"],
                        locale=locale,
                        translation_key=translation_key("directory"),
                    ),
                )
                articles = {}
                for pk, row in legacy.rows["admin_pages.page"].items():
                    source_slug = row["slug"]
                    if source_slug not in ARTICLE_CONFIG:
                        raise CommandError(f"Unmapped original page: {source_slug}")
                    group, topic, image_name, slug = ARTICLE_CONFIG[source_slug]
                    body = legacy.page_blocks(pk, language, images)
                    articles[source_slug] = add_page(
                        parents[group],
                        ArticlePage(
                            title=translated(row, "title", language),
                            slug=slug,
                            locale=locale,
                            translation_key=translation_key(f"article:{pk}"),
                            legacy_id=pk,
                            body=body,
                            topic=topic,
                            hero_image=images.get(f"images/{image_name}"),
                            introduction="",
                            source_attribution="Stefan Dezyk · original website content",
                            review_required=True,
                        ),
                        publish=bool(body),
                    )
                for pk, row in legacy.rows["locations.branch"].items():
                    division = legacy.rows["locations.division"][row["division"]]
                    phones = [
                        item.get("number", "")
                        for item in legacy.rows["locations.phone"].values()
                        if item["branch"] == pk
                    ]
                    emails = [
                        item.get("email", "")
                        for item in legacy.rows["locations.email"].values()
                        if item["branch"] == pk
                    ]
                    details = translated(row, "other_details", language)
                    add_page(
                        directory,
                        LocationPage(
                            title=translated(row, "title", language),
                            slug=row["slug"],
                            locale=locale,
                            translation_key=translation_key(f"location:{pk}"),
                            legacy_id=pk,
                            topic="community",
                            division_key=division["slug"],
                            division_name=translated(division, "title", language),
                            address=translated(row, "address", language),
                            postcode=row.get("postcode") or "",
                            contact_phone=next((value for value in phones if value), ""),
                            contact_email=first_valid_email(emails),
                            website=safe_external_url(row.get("url")),
                            body=([("paragraph", details)] if details else [])
                            + [("paragraph", value) for value in phones + emails if value],
                            review_required=True,
                            source_attribution="Original UWC public directory",
                        ),
                        publish=row.get("status") == "DY",
                    )
                home.pathways = [
                    (
                        "pathway",
                        {"title": title, "description": desc, "page": articles[slug], "icon": icon},
                    )
                    for title, desc, slug, icon in copy["pathways"]
                ]
                home.features = [
                    (
                        "feature",
                        {
                            "page": articles[slug],
                            "label": label,
                            "description": desc,
                            "image": images[f"images/{image_name}"],
                            "alt_text": label,
                        },
                    )
                    for slug, label, desc, image_name in copy["features"]
                ]
                home.save_revision().publish()
                add_page(
                    parents["events"],
                    EventPage(
                        title="Example event — editorial practice only"
                        if language == "en"
                        else "Приклад події — для навчання редакції",
                        slug="editorial-example",
                        locale=locale,
                        translation_key=translation_key("example-event"),
                        introduction="An unpublished example. Replace all details before publishing.",
                        starts_at=timezone.now() + timedelta(days=14),
                        ends_at=timezone.now() + timedelta(days=14, hours=1),
                        venue="Example venue — replace before publishing",
                        topic="community",
                        review_required=True,
                    ),
                    publish=False,
                )
            self.setup_editorial(root, access)
            Site.objects.all().update(is_default_site=False)
            Site.objects.update_or_create(
                hostname="127.0.0.1",
                port=8001,
                defaults={"root_page": root, "site_name": "UWC Connect", "is_default_site": True},
            )
        access_path = settings.BASE_DIR / "var" / "LOCAL_ACCESS.md"
        access_path.parent.mkdir(exist_ok=True)
        access_path.write_text(
            "# Local demo accounts\n\nGenerated for this isolated local database. Never deploy or publish these accounts.\n\n"
            + "\n".join(access)
        )
        access_path.chmod(0o600)
        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {ArticlePage.objects.count()} articles, {LocationPage.objects.count()} directory entries, {len(images)} images across English and Ukrainian.\n"
                f"Historical publication states were preserved. {legacy.skipped_embeds} third-party embed blocks skipped.\n"
                f"Local access details: {access_path}\nOpen http://127.0.0.1:8001/en/ and /cms/"
            )
        )

    def setup_editorial(self, root, access):
        contributors, _ = Group.objects.get_or_create(name="UWC Contributors")
        publishers, _ = Group.objects.get_or_create(name="UWC Publishers")
        admin_access = Permission.objects.get(
            content_type__app_label="wagtailadmin", codename="access_admin"
        )
        collection = Collection.get_first_root_node()
        for group in (contributors, publishers):
            group.permissions.add(admin_access)
            group.permissions.add(
                Permission.objects.get(
                    content_type__app_label="simple_translation", codename="submit_translation"
                )
            )
            codenames = ["add_page", "change_page"]
            if group == publishers:
                codenames += ["publish_page", "lock_page", "unlock_page"]
            for codename in codenames:
                permission = Permission.objects.get(
                    content_type__app_label="wagtailcore", codename=codename
                )
                GroupPagePermission.objects.get_or_create(
                    group=group, page=root, permission=permission
                )
            for permission in Permission.objects.filter(
                content_type__app_label__in=["wagtailimages", "wagtaildocs"],
                codename__in=[
                    "add_image",
                    "change_image",
                    "choose_image",
                    "add_document",
                    "change_document",
                    "choose_document",
                ],
            ):
                GroupCollectionPermission.objects.get_or_create(
                    group=group, collection=collection, permission=permission
                )
        task = GroupApprovalTask.objects.create(name="Editorial approval")
        task.groups.add(publishers)
        workflow = Workflow.objects.create(name="Editorial approval", active=True)
        WorkflowTask.objects.create(workflow=workflow, task=task, sort_order=0)
        for home in HomePage.objects.all():
            WorkflowPage.objects.create(page=home, workflow=workflow)
        for username, group, is_superuser in [
            ("owner", None, True),
            ("publisher", publishers, False),
            ("contributor", contributors, False),
        ]:
            if get_user_model().objects.filter(username=username).exists():
                raise CommandError(
                    f"Account {username} already exists; refusing to replace credentials."
                )
            password = secrets.token_urlsafe(18)
            user = get_user_model().objects.create_user(
                username=username, password=password, is_staff=True, is_superuser=is_superuser
            )
            if group:
                user.groups.add(group)
            access.append(
                f"- **{username}** ({'owner' if is_superuser else group.name}): `{password}`"
            )
