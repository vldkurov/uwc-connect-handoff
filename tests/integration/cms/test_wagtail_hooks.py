import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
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
