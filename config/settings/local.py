from .base import *  # noqa: F403

DEBUG = True
LOCAL_DEMO = True
SECRET_KEY = "local-only-uwc-connect-development-key-not-for-deployment"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
(BASE_DIR / "var").mkdir(exist_ok=True)  # noqa: F405
DATABASES = {
    "default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'var' / 'db.sqlite3'}")
}  # noqa: F405
STORAGES["staticfiles"]["BACKEND"] = "django.contrib.staticfiles.storage.StaticFilesStorage"  # noqa: F405
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]

# Runserver serves source assets directly; collected production assets must not mask edits.
MIDDLEWARE = [name for name in MIDDLEWARE if name != "whitenoise.middleware.WhiteNoiseMiddleware"]  # noqa: F405

DONATIONS_TEST_MODE = True
