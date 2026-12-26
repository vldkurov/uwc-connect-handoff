from urllib.parse import urlencode

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.utils.html import escape
from wagtail.models import GroupPagePermission

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def test_editorial_workspace_requires_a_cms_account(client, site_tree):
    assert client.get("/cms/editorial/").status_code == 302
    outsider = get_user_model().objects.create_user(username="outsider")
    client.force_login(outsider)
    assert client.get("/cms/editorial/").status_code in {302, 403}


def test_workspace_counts_only_pages_the_editor_can_edit(client, site_tree):
    user = get_user_model().objects.create_user(username="restricted", is_staff=True)
    group = Group.objects.create(name="Limited editor")
    group.permissions.add(
        Permission.objects.get(codename="access_admin", content_type__app_label="wagtailadmin")
    )
    GroupPagePermission.objects.create(
        group=group,
        page=site_tree["help"],
        permission=Permission.objects.get(
            codename="change_page", content_type__app_label="wagtailcore"
        ),
    )
    user.groups.add(group)
    client.force_login(user)
    response = client.get("/cms/editorial/")
    assert response.status_code == 200
    assert "London community" not in response.content.decode()
    assert "Українська" not in [p.locale.get_display_name() for p in response.context["pages"]]
    assert site_tree["article"].pk in [p.pk for p in response.context["review_pages"]]


def test_custom_admin_home_renders(client, site_tree):
    owner = get_user_model().objects.create_superuser(username="test-owner", password="test-only")
    client.force_login(owner)
    response = client.get("/cms/")
    assert response.status_code == 200
    assert b"Open editorial workspace" in response.content


def test_workspace_filters_by_title_language_and_publication_state(client, site_tree):
    user = get_user_model().objects.create_superuser(username="filter-owner", password="test-only")
    client.force_login(user)
    response = client.get(
        "/cms/editorial/", {"q": "Arrival", "language": "en", "state": "live", "page": "invalid"}
    )
    assert [page.pk for page in response.context["display_pages"]] == [site_tree["article"].pk]
    response = client.get("/cms/editorial/", {"language": "uk", "state": "all"})
    assert all(page.locale.language_code == "uk" for page in response.context["display_pages"])


def test_workspace_returns_to_public_page_after_login_and_filtering(client, site_tree):
    source = "/uk/help/arrival-guide/?q=Arrival%20guide&sort=title"
    workspace = "/cms/editorial/"
    workspace_link = f"{workspace}?{urlencode({'return_to': source})}"
    response = client.get(source)
    assert response.status_code == 200
    assert f'href="{workspace_link}"'.encode() in response.content

    response = client.get(workspace_link, follow=True)
    assert response.request["PATH_INFO"] == "/cms/login/"
    assert response.context["next"] == workspace_link

    user = get_user_model().objects.create_superuser(username="return-owner", password="test-only")
    response = client.post(
        "/cms/login/",
        {"username": user.username, "password": "test-only", "next": workspace_link},
        follow=True,
    )
    assert response.request["PATH_INFO"] == workspace
    assert response.context["return_to"] == source
    assert f'href="{escape(source)}"'.encode() in response.content
    assert b"Back to website" in response.content
    assert f'name="return_to" value="{escape(source)}"'.encode() in response.content

    response = client.get(workspace, {"q": "arrival", "return_to": source})
    assert f'href="{escape(source)}"'.encode() in response.content


@pytest.mark.parametrize("return_to", ["", "https://example.org/en/", "//example.org/en/", "/cms/"])
def test_workspace_links_to_site_home_without_a_valid_source(client, site_tree, return_to):
    user = get_user_model().objects.create_superuser(username="fallback-owner", password="test-only")
    client.force_login(user)
    response = client.get("/cms/editorial/", {"return_to": return_to})
    assert response.status_code == 200
    assert b'href="/" class="button bicolor button--icon"' in response.content
    assert b'name="return_to"' not in response.content


def test_public_pages_deny_framing_while_editor_preview_allows_same_origin(client, site_tree):
    from django.urls import reverse

    assert client.get("/en/help/arrival-guide/")["X-Frame-Options"] == "DENY"
    owner = get_user_model().objects.create_superuser(
        username="preview-owner", password="test-only"
    )
    client.force_login(owner)
    preview = client.get(
        reverse("wagtailadmin_pages:preview_on_edit", args=[site_tree["article"].pk])
    )
    assert preview["X-Frame-Options"] == "SAMEORIGIN"
