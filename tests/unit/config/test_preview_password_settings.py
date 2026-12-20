import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("settings_module", "password_management", "expected"),
    [
        ("config.settings.production", None, False),
        ("preview_settings", "true", True),
    ],
)
def test_password_change_can_be_enabled_without_email_reset(
    settings_module, password_management, expected
):
    preview_directory = Path(__file__).resolve().parents[3] / "deploy" / "lightsail"
    environment = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": settings_module,
        "PYTHONPATH": str(preview_directory),
        "SECRET_KEY": "test-configuration-only",
        "ALLOWED_HOSTS": "testserver",
        "CSRF_TRUSTED_ORIGINS": "https://testserver",
        "DATABASE_URL": "postgresql://test:test@127.0.0.1/test",
    }
    environment.pop("WAGTAIL_PASSWORD_MANAGEMENT_ENABLED", None)
    if password_management is not None:
        environment["WAGTAIL_PASSWORD_MANAGEMENT_ENABLED"] = password_management

    program = """
import json
from wagtail.admin.views.account import password_management_enabled, password_reset_enabled
print(json.dumps([password_management_enabled(), password_reset_enabled()]))
"""
    result = subprocess.run(
        [sys.executable, "manage.py", "shell", "--no-imports", "-c", program],
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(result.stdout) == [expected, False]
