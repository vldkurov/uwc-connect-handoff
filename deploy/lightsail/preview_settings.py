"""Settings shared by the temporary AWS editorial preview."""

from pathlib import Path

from config.settings.production import *  # noqa: F403

# Gunicorn listens on loopback. Nginx overwrites the header on every request.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
MEDIA_ROOT = Path("/srv/uwc-connect/shared/media")
MEDIA_URL = "/demo-media/"
WAGTAILDOCS_SERVE_METHOD = "serve_view"
# Reuse the existing noindex/robots and permission-checked image routes.
RENDER_DEMO = True
DONATIONS_TEST_MODE = True
MIDDLEWARE = ["cms.demo_middleware.DemoHeadersMiddleware", *MIDDLEWARE]  # noqa: F405
