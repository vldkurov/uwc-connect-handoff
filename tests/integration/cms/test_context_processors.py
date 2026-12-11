import pytest
from django.test import RequestFactory

from cms.context_processors import COPY, site_context

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_ui_dictionary_has_matching_languages():
    assert COPY["en"].keys() == COPY["uk"].keys()


def test_site_context_selects_the_matching_locale(site_tree):
    context = site_context(RequestFactory().get("/uk/help/"))
    assert context["home"].pk == site_tree["uk_home"].pk
    assert context["language"] == "uk"
    assert context["navigation"][0]["page"].pk == site_tree["uk_help"].pk


def test_cms_preview_preserves_the_page_language(site_tree):
    request = RequestFactory().get("/cms/pages/10/preview/")
    site_tree["uk_home"].get_context(request)
    assert site_context(request)["language"] == "uk"


def test_local_asset_version_changes_when_source_changes(settings, tmp_path, site_tree):
    settings.DEBUG = True
    settings.BASE_DIR = tmp_path
    css = tmp_path / "static/css/site.css"
    css.parent.mkdir(parents=True)
    css.write_text("body{color:navy}")
    request = RequestFactory().get("/en/")
    assert site_context(request)["asset_version"] == css.stat().st_mtime_ns
    settings.DEBUG = False
    assert site_context(request)["asset_version"] == ""
