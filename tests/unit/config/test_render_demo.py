import json
import os
import subprocess
import sys
from urllib.parse import urlunsplit

import pytest


@pytest.mark.parametrize(
    "host", ["", "evil.example", "example.onrender.com/evil", "*.onrender.com"]
)
def test_render_profile_rejects_missing_or_untrusted_hostname(host):
    environment = {**os.environ, "RENDER_EXTERNAL_HOSTNAME": host}
    result = subprocess.run(
        [sys.executable, "-c", "import config.settings.render_demo"],
        env=environment,
        capture_output=True,
    )
    assert result.returncode != 0
    assert b"exact onrender.com hostname" in result.stderr


def test_render_settings_force_test_payments_secure_proxy_and_cloudinary_media():
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {"ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "WAGTAILADMIN_BASE_URL"}
    }
    environment.update(
        RENDER_EXTERNAL_HOSTNAME="uwc-example.onrender.com",
        SECRET_KEY="test-configuration-only",
        DATABASE_URL="postgres://test:test@127.0.0.1/test",
        DONATIONS_TEST_MODE="False",
    )
    environment["CLOUDINARY_URL"] = urlunsplit(
        ("cloudinary", "test-key:test-secret@demo-cloud", "", "", "")
    )
    program = """
import json
from config.settings import render_demo as s
print(json.dumps(dict(test=s.DONATIONS_TEST_MODE, debug=s.DEBUG, hosts=s.ALLOWED_HOSTS, csrf=s.CSRF_TRUSTED_ORIGINS, proxy=s.SECURE_PROXY_SSL_HEADER, media=s.STORAGES['default']['BACKEND'])))
"""
    result = subprocess.run(
        [sys.executable, "-c", program], env=environment, check=True, capture_output=True, text=True
    )
    data = json.loads(result.stdout)
    assert data == dict(
        test=True,
        debug=False,
        hosts=["uwc-example.onrender.com"],
        csrf=["https://uwc-example.onrender.com"],
        proxy=["HTTP_X_FORWARDED_PROTO", "https"],
        media="cms.cloudinary_storage.CloudinaryMediaStorage",
    )


@pytest.mark.parametrize("with_credential", [False, True])
def test_manage_py_loads_complete_render_settings_or_fails_closed(with_credential):
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {
            "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "WAGTAILADMIN_BASE_URL", "CLOUDINARY_URL"
        }
    }
    environment.update(
        DJANGO_SETTINGS_MODULE="config.settings.render_demo",
        RENDER_EXTERNAL_HOSTNAME="uwc-settings-test.onrender.com",
        SECRET_KEY="isolated-management-settings-test-key",
        DATABASE_URL="postgresql://test:test@127.0.0.1/test",
    )
    if with_credential:
        environment["CLOUDINARY_URL"] = urlunsplit(
            ("cloudinary", "test-key:test-secret@demo-cloud", "", "", "")
        )
    program = """
import json
from django.conf import settings
print(json.dumps(dict(
    demo=getattr(settings, "RENDER_DEMO", False),
    donations=settings.DONATIONS_TEST_MODE,
    storage=settings.STORAGES["default"]["BACKEND"],
)))
"""
    result = subprocess.run(
        [sys.executable, "manage.py", "shell", "--no-imports", "-c", program],
        env=environment,
        capture_output=True,
        text=True,
    )
    if with_credential:
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == dict(
            demo=True, donations=True, storage="cms.cloudinary_storage.CloudinaryMediaStorage"
        )
    else:
        assert result.returncode != 0, (
            "Missing credentials must not silently select partial production settings."
        )
        assert "Set the CLOUDINARY_URL environment variable" in result.stderr
        assert not result.stdout.strip()
