from types import SimpleNamespace

import pytest

from cms.importing import LegacyContent, safe_external_url, safe_media_path, translated


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "data:text/html,test",
        "//example.com",
        "https://name:secret@example.com/",
        "http://[invalid",
        None,
        "",
    ],
)
def test_unsafe_links_are_rejected(value):
    assert safe_external_url(value) == ""


def test_ordinary_external_links_are_preserved():
    assert safe_external_url("https://www.gov.uk/path?a=1") == "https://www.gov.uk/path?a=1"


@pytest.mark.parametrize(
    "path",
    [
        "../.env",
        "/images/test.jpg",
        "images/../../secret",
        "other/file.jpg",
        "images/nested/file.jpg",
        "images",
    ],
)
def test_media_paths_cannot_escape_the_import_directory(path):
    with pytest.raises(ValueError):
        safe_media_path(path)


def test_media_path_preserves_filename_case():
    assert safe_media_path("images/poroshenko.JPG") == "images/poroshenko.JPG"


def test_translation_uses_existing_wording_and_falls_back_explicitly():
    fields = {"content": "Original", "content_en": "English", "content_uk": "Українська"}
    assert translated(fields, "content", "uk") == "Українська"
    assert translated(fields, "content", "fr") == "Original"


def test_import_rejects_account_and_payment_models():
    for model in ("accounts.customuser", "payments.payment", "sessions.session"):
        with pytest.raises(ValueError, match="Refusing"):
            LegacyContent([{"model": model, "pk": "1", "fields": {}}])


def test_only_published_sections_and_displayed_content_are_imported_in_order():
    records = [
        {
            "model": "admin_pages.section",
            "pk": "s",
            "fields": {"page": "p", "title_en": "Original heading", "status": "PB", "order": 2},
        },
        {
            "model": "admin_pages.section",
            "pk": "draft",
            "fields": {"page": "p", "title_en": "DRAFT", "status": "DF", "order": 1},
        },
        {
            "model": "admin_pages.text",
            "pk": "text",
            "fields": {"content_en": "Exact original\r\nparagraph."},
        },
        {
            "model": "admin_pages.content",
            "pk": "c",
            "fields": {
                "section": "s",
                "content_type": ["admin_pages", "text"],
                "object_id": "text",
                "status": "DY",
                "order": 2,
            },
        },
        {
            "model": "admin_pages.content",
            "pk": "hidden",
            "fields": {
                "section": "s",
                "content_type": ["admin_pages", "text"],
                "object_id": "text",
                "status": "HD",
                "order": 1,
            },
        },
    ]
    legacy = LegacyContent(records)
    assert legacy.page_blocks("p", "en", {}) == [
        ("heading", "Original heading"),
        ("paragraph", "Exact original\r\nparagraph."),
    ]
    assert legacy.first_text("p", "en") == "Exact original\r\nparagraph."


def test_iframe_html_is_not_carried_into_the_new_cms():
    records = [
        {"model": "admin_pages.section", "pk": "s", "fields": {"page": "p", "status": "PB"}},
        {
            "model": "admin_pages.iframe",
            "pk": "i",
            "fields": {"content": '<iframe src="https://example.org"></iframe>'},
        },
        {
            "model": "admin_pages.content",
            "pk": "c",
            "fields": {
                "section": "s",
                "status": "DY",
                "content_type": ["admin_pages", "iframe"],
                "object_id": "i",
            },
        },
    ]
    legacy = LegacyContent(records)
    assert legacy.page_blocks("p", "en", {}) == []
    assert legacy.skipped_embeds == 1


def test_photos_use_the_wagtail_object_required_by_chooser_blocks():
    image = SimpleNamespace(pk=4)
    records = [
        {
            "model": "admin_pages.section",
            "pk": "s",
            "fields": {"page": "p", "title": "Photo", "status": "PB"},
        },
        {"model": "admin_pages.image", "pk": "i", "fields": {"content": "images/photo.jpg"}},
        {
            "model": "admin_pages.content",
            "pk": "c",
            "fields": {
                "section": "s",
                "status": "DY",
                "content_type": ["admin_pages", "image"],
                "object_id": "i",
            },
        },
    ]
    assert (
        LegacyContent(records).page_blocks("p", "en", {"images/photo.jpg": image})[-1][1]["image"]
        is image
    )


from cms.importing import first_valid_email


@pytest.mark.parametrize(
    "values,expected",
    [
        (["london@augb.co.uk / http://augb-london.co.uk/"], "london@augb.co.uk"),
        (["http://www.rucc.org.uk/"], ""),
        (["bad", "one@example.org \u00a0two@example.org"], "one@example.org"),
    ],
)
def test_primary_email_is_extracted_from_mixed_legacy_values(values, expected):
    assert first_valid_email(values) == expected
