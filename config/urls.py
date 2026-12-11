from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from cms.views import health, language_entry, search
from cms import donation_views, demo_views

urlpatterns = [
    path("demo-media/<path:name>", demo_views.demo_media, name="demo-media"),
    path("robots.txt", demo_views.demo_robots, name="demo-robots"),
    path("health/", health, name="health"),
    path("cms/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("", language_entry, name="language-entry"),
    path("<str:language>/search/", search, name="search"),
    path(
        "<str:language>/donations/test/",
        donation_views.test_donation_history,
        name="test-donation-history",
    ),
    path(
        "<str:language>/donations/test/<uuid:donation_id>/",
        donation_views.test_donation_detail,
        name="test-donation-detail",
    ),
    path(
        "<str:language>/donations/test/<uuid:donation_id>/confirm/",
        donation_views.test_donation_confirm,
        name="test-donation-confirm",
    ),
    path(
        "<str:language>/donations/test/<uuid:donation_id>/cancel/",
        donation_views.test_donation_cancel,
        name="test-donation-cancel",
    ),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
urlpatterns += [path("", include(wagtail_urls))]
