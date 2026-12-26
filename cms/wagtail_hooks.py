from django.contrib.auth.decorators import permission_required
from django.core.paginator import Paginator
from django.shortcuts import render
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from wagtail import hooks
from wagtail.admin.menu import MenuItem
from wagtail.admin.ui.components import Component
from wagtail.models import Page
from wagtail.permission_policies.pages import PagePermissionPolicy

from .models import (
    ArticlePage,
    CollectionPage,
    DirectoryPage,
    DonationPage,
    EventPage,
    HomePage,
    LocationPage,
)


@permission_required("wagtailadmin.access_admin", login_url="wagtailadmin_login")
def editorial_workspace(request):
    allowed = PagePermissionPolicy().instances_user_has_permission_for(request.user, "change")
    pages = (
        Page.objects.filter(pk__in=allowed)
        .type(
            HomePage,
            CollectionPage,
            ArticlePage,
            DirectoryPage,
            LocationPage,
            EventPage,
            DonationPage,
        )
        .specific()
    )
    review_pages = [page for page in pages if page.review_required]
    query = request.GET.get("q", "").strip()[:120]
    language = request.GET.get("language", "")
    state = request.GET.get("state", "review")
    return_to = request.GET.get("return_to", "")
    if not (
        return_to.startswith(("/en/", "/uk/"))
        and url_has_allowed_host_and_scheme(return_to, allowed_hosts=set())
    ):
        return_to = ""
    visible = list(pages)
    if query:
        visible = [page for page in visible if query.casefold() in page.title.casefold()]
    if language in {"en", "uk"}:
        visible = [page for page in visible if page.locale.language_code == language]
    if state == "review":
        visible = [page for page in visible if page.review_required]
    elif state == "draft":
        visible = [page for page in visible if page.has_unpublished_changes or not page.live]
    elif state == "live":
        visible = [page for page in visible if page.live]
    visible.sort(key=lambda page: (page.title.casefold(), page.locale.language_code))
    return render(
        request,
        "cms/editorial_workspace.html",
        {
            "page_title": "Editorial workspace",
            "pages": pages,
            "display_pages": Paginator(visible, 20).get_page(request.GET.get("page")),
            "editorial_query": query,
            "selected_language": language,
            "selected_state": state,
            "return_to": return_to,
            "review_pages": review_pages,
            "live_count": sum(page.live for page in pages),
            "draft_count": sum(page.has_unpublished_changes or not page.live for page in pages),
            "languages": {
                code: [page for page in pages if page.locale.language_code == code]
                for code in ("en", "uk")
            },
        },
    )


@hooks.register("register_admin_urls")
def register_editorial_urls():
    return [path("editorial/", editorial_workspace, name="editorial-workspace")]


@hooks.register("register_admin_menu_item")
def register_editorial_menu():
    return MenuItem(
        "Editorial workspace", reverse("editorial-workspace"), icon_name="doc-full", order=100
    )


@hooks.register("insert_global_admin_css")
def admin_css():
    from django.templatetags.static import static

    return format_html('<link rel="stylesheet" href="{}">', static("css/editorial.css"))


class EditorialPanel(Component):
    name = "uwc-editorial"
    order = 50
    template_name = "cms/editorial_panel.html"


@hooks.register("construct_homepage_panels")
def add_editorial_panel(request, panels):
    panels.append(EditorialPanel())
