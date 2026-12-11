"""Serve hosted demo images from the configured storage while preserving collection restrictions."""

import mimetypes

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.views.decorators.http import require_safe
from wagtail.images import get_image_model

from django.core.files.storage import default_storage


@require_safe
def demo_media(request, name):
    if not getattr(settings, "RENDER_DEMO", False):
        raise Http404
    image_model = get_image_model()
    image = image_model.objects.select_related("collection").filter(file=name).first()
    if image is None:
        rendition = (
            image_model.get_rendition_model()
            .objects.select_related("image__collection")
            .filter(file=name)
            .first()
        )
        image = rendition.image if rendition else None
    private = False
    if image:
        restrictions = list(image.collection.get_view_restrictions())
        if not request.user.is_superuser and any(
            not restriction.accept_request(request) for restriction in restrictions
        ):
            raise Http404
        private = bool(restrictions)
    else:
        # Documents use Wagtail's authenticated serve view, never a public media bypass.
        if not request.user.is_superuser:
            raise Http404
        private = True
    try:
        file = default_storage.open(name)
    except FileNotFoundError as exc:
        raise Http404 from exc
    content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    inline = content_type in {"image/jpeg", "image/png", "image/gif", "image/webp", "image/avif"}
    response = FileResponse(
        file,
        content_type=content_type if inline else "application/octet-stream",
        as_attachment=not inline,
        filename=name.rsplit("/", 1)[-1],
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store" if private else "public, max-age=3600"
    return response


@require_safe
def demo_robots(request):
    if not getattr(settings, "RENDER_DEMO", False):
        raise Http404
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")
