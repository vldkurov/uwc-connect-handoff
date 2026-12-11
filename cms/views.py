from django.db import connection
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from wagtail.models import Locale, Page


def language_entry(request):
    language = getattr(request, "LANGUAGE_CODE", "en")
    return redirect(f"/{'uk' if language == 'uk' else 'en'}/")


def search(request, language):
    if language not in {"en", "uk"}:
        raise Http404
    from django.core.paginator import Paginator

    from .models import ArticlePage, EventPage, LocationPage

    query = request.GET.get("q", "").strip()[:120]
    locale = Locale.objects.filter(language_code=language).first()
    pages = (
        Page.objects.live()
        .public()
        .filter(locale=locale)
        .type(ArticlePage, LocationPage, EventPage)
    )
    results = pages.search(query) if query else pages.none()
    return render(
        request,
        "cms/search.html",
        {
            "search_query": query,
            "results": Paginator(results, 12).get_page(request.GET.get("page")),
            "language": language,
        },
    )


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
