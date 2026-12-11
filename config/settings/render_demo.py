"""Temporary free Render demonstration; real payment handoffs are always disabled."""

import os
import re

from django.core.exceptions import ImproperlyConfigured

RENDER_DEMO_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.onrender\.com", RENDER_DEMO_HOSTNAME):
    raise ImproperlyConfigured("Render demo requires its exact onrender.com hostname.")
os.environ.setdefault("ALLOWED_HOSTS", RENDER_DEMO_HOSTNAME)
os.environ.setdefault("CSRF_TRUSTED_ORIGINS", f"https://{RENDER_DEMO_HOSTNAME}")
os.environ.setdefault("WAGTAILADMIN_BASE_URL", f"https://{RENDER_DEMO_HOSTNAME}")

from .production import *  # noqa: E402,F403
from cms.cloudinary_storage import cloudinary_options

RENDER_DEMO = True
LOCAL_DEMO = True
DONATIONS_TEST_MODE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
MIDDLEWARE = ["cms.demo_middleware.DemoHeadersMiddleware", *MIDDLEWARE]  # noqa: F405
STORAGES = {
    **STORAGES,  # noqa: F405
    "default": {
        "BACKEND": "cms.cloudinary_storage.CloudinaryMediaStorage",
        "OPTIONS": cloudinary_options(
            env("CLOUDINARY_URL"), env("CLOUDINARY_MEDIA_PREFIX", default="uwc-connect-demo")
        ),
    },
}
WAGTAILDOCS_SERVE_METHOD = "serve_view"
DATABASES["default"].update(CONN_MAX_AGE=60, CONN_HEALTH_CHECKS=True)  # noqa: F405

WAGTAILIMAGES_MAX_UPLOAD_SIZE = 10 * 1024 * 1024
