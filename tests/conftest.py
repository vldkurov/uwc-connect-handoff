import pytest
from wagtail.models import Locale, Page, Site

from cms.management.commands.bootstrap_demo import add_page
from cms.models import ArticlePage, CollectionPage, DirectoryPage, HomePage, LocationPage


@pytest.fixture
def site_tree(db):
    root = Page.get_first_root_node()
    en = Locale.objects.get(language_code="en")
    uk, _ = Locale.objects.get_or_create(language_code="uk")
    home = add_page(root, HomePage(title="UWC", slug="en", locale=en))
    ukrainian_home = add_page(
        root, HomePage(title="УЦП", slug="uk", locale=uk, translation_key=home.translation_key)
    )
    help_page = add_page(home, CollectionPage(title="Find support", slug="help", locale=en))
    community = add_page(
        home,
        CollectionPage(title="Community", slug="community", locale=en, collection_kind="community"),
    )
    directory = add_page(
        home, DirectoryPage(title="Find your community", slug="directory", locale=en)
    )
    article = add_page(
        help_page,
        ArticlePage(
            title="Arrival guide",
            slug="arrival-guide",
            locale=en,
            topic="arriving",
            body=[
                ("heading", "First steps"),
                ("paragraph", "Open a bank account and join a conversation club."),
            ],
            source_attribution="Stefan Dezyk",
            review_required=True,
        ),
    )
    uk_help = add_page(
        ukrainian_home,
        CollectionPage(
            title="Підтримка", slug="help", locale=uk, translation_key=help_page.translation_key
        ),
    )
    uk_article = add_page(
        uk_help,
        ArticlePage(
            title="Прибуття",
            slug="arrival-guide",
            locale=uk,
            topic="arriving",
            translation_key=article.translation_key,
            body=[("paragraph", "Знайдіть свою українську спільноту.")],
        ),
    )
    draft = add_page(
        help_page,
        ArticlePage(
            title="Secret draft ONLY",
            slug="secret",
            locale=en,
            topic="arriving",
            body=[("paragraph", "Never publish draft-secret-token.")],
        ),
        publish=False,
    )
    place = add_page(
        directory,
        LocationPage(
            title="London community",
            slug="london",
            locale=en,
            division_name="Community centres",
            division_key="centres",
            address="6 Example Street, London",
            postcode="W1K 5LT",
            topic="community",
        ),
    )
    hidden_place = add_page(
        directory,
        LocationPage(
            title="Hidden Manchester",
            slug="hidden-manchester",
            locale=en,
            division_name="Community centres",
            division_key="centres",
            address="Manchester",
            postcode="M1",
            topic="community",
        ),
        publish=False,
    )
    Site.objects.all().update(is_default_site=False)
    Site.objects.create(hostname="testserver", port=80, root_page=root, is_default_site=True)
    return {
        "root": root,
        "home": home,
        "uk_home": ukrainian_home,
        "help": help_page,
        "uk_help": uk_help,
        "community": community,
        "directory": directory,
        "article": article,
        "uk_article": uk_article,
        "draft": draft,
        "place": place,
        "hidden_place": hidden_place,
    }


@pytest.fixture
def fake_cloudinary(settings, monkeypatch):
    """Exercise real Django/Wagtail storage with an isolated in-memory provider double."""
    import cloudinary.uploader
    import requests

    options = dict(
        cloud_name="demo-cloud",
        api_key="test-key",
        api_secret="test-secret",
        prefix="uwc-connect-demo",
    )
    state = {"assets": {}, "status": 200, "options": options}
    settings.RENDER_DEMO = True
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {"BACKEND": "cms.cloudinary_storage.CloudinaryMediaStorage", "OPTIONS": options},
    }

    def upload(content, **kwargs):
        assert kwargs["type"] == "private" and kwargs["resource_type"] == "raw"
        assert kwargs["overwrite"] is False
        public_id = kwargs["public_id"]
        assert public_id.startswith("uwc-connect-demo/")
        assert public_id not in state["assets"]
        state["assets"][public_id] = content.read()
        return {"public_id": public_id, "bytes": len(state["assets"][public_id]), "version": 123}

    def destroy(public_id, **kwargs):
        assert kwargs["type"] == "private" and kwargs["resource_type"] == "raw"
        state["assets"].pop(public_id, None)
        return {"result": "ok"}

    class Response:
        def __init__(self, url):
            public_id = next((key for key in state["assets"] if url.endswith("/" + key)), None)
            self.status_code = state["status"] if public_id else 404
            self.data = state["assets"].get(public_id, b"")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_content(self, chunk_size):
            yield self.data

    monkeypatch.setattr(cloudinary.uploader, "upload", upload)
    monkeypatch.setattr(cloudinary.uploader, "destroy", destroy)
    monkeypatch.setattr(requests, "get", lambda url, **kwargs: Response(url))
    return state


@pytest.fixture(autouse=True)
def isolated_wagtail_cache():
    """Database tests reuse image IDs; cached renditions must not cross test boundaries."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()
