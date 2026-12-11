import pytest
from wagtail.models import PageViewRestriction

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


@pytest.mark.parametrize(
    "url",
    [
        "/en/",
        "/uk/",
        "/en/help/",
        "/en/community/",
        "/en/directory/",
        "/en/directory/london/",
        "/en/help/arrival-guide/",
        "/uk/help/arrival-guide/",
        "/en/search/",
        "/cms/login/",
        "/health/",
    ],
)
def test_public_routes_render(client, site_tree, url):
    assert client.get(url).status_code == 200


def test_root_respects_the_ukrainian_browser_language(client, site_tree):
    assert client.get("/", HTTP_ACCEPT_LANGUAGE="uk-UA,uk;q=0.9,en;q=0.8")["Location"] == "/uk/"


def test_language_switch_goes_to_the_matching_translation(client, site_tree):
    response = client.get("/en/help/arrival-guide/")
    assert b'href="/uk/help/arrival-guide/" lang="uk"' in response.content
    response = client.get("/uk/help/arrival-guide/")
    assert '<html lang="uk">'.encode() in response.content
    assert "На цій сторінці".encode() in response.content


def test_search_finds_text_inside_content_blocks(client, site_tree):
    response = client.get("/en/search/", {"q": "conversation"})
    assert response.status_code == 200
    assert site_tree["article"].pk in [page.pk for page in response.context["results"]]


def test_search_is_scoped_to_published_public_pages_and_language(client, site_tree):
    assert (
        client.get("/en/search/", {"q": "draft-secret-token"}).context["results"].paginator.count
        == 0
    )
    assert client.get("/uk/search/", {"q": "conversation"}).context["results"].paginator.count == 0
    PageViewRestriction.objects.create(page=site_tree["article"], restriction_type="login")
    assert client.get("/en/search/", {"q": "conversation"}).context["results"].paginator.count == 0


def test_search_escapes_user_input_and_handles_bad_page_numbers(client, site_tree):
    response = client.get("/en/search/", {"q": '<script>alert("x")</script>', "page": "-50"})
    assert response.status_code == 200
    assert b"<script>alert" not in response.content
    assert b"&lt;script&gt;" in response.content


def test_invalid_search_language_is_not_accepted(client, site_tree):
    assert client.get("/ru/search/").status_code == 404


def test_directory_searches_town_organisation_and_postcode_and_respects_filters(client, site_tree):
    assert (
        client.get("/en/directory/", {"q": "Community centres"}).context["places"].paginator.count
        == 1
    )
    assert client.get("/en/directory/", {"q": "W1K"}).context["places"].paginator.count == 1
    assert client.get("/en/directory/", {"q": "Manchester"}).context["places"].paginator.count == 0
    assert (
        client.get("/en/directory/", {"q": "London", "division": "wrong"})
        .context["places"]
        .paginator.count
        == 0
    )


def test_content_body_escapes_raw_html(client, site_tree):
    article = site_tree["article"]
    article.body = [("paragraph", '<script>alert("x")</script>')]
    article.save_revision().publish()
    response = client.get("/en/help/arrival-guide/")
    assert b"<script>alert" not in response.content
    assert b"&lt;script&gt;" in response.content


def test_topic_filter_is_applied_and_pagination_is_robust(client, site_tree):
    response = client.get("/en/help/", {"topic": "arriving", "page": "not-a-number"})
    assert [page.pk for page in response.context["items"]] == [site_tree["article"].pk]
    response = client.get("/en/help/", {"topic": "support"})
    assert response.context["items"].paginator.count == 0
