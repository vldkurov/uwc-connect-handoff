from urllib.parse import urlunsplit

import pytest
from django.core.exceptions import ImproperlyConfigured

from cms.cloudinary_storage import cloudinary_options


def test_valid_server_configuration_decodes_credentials():
    options = cloudinary_options(
        urlunsplit(("cloudinary", "test-key:test%2Bsecret@demo-cloud", "", "", ""))
    )
    assert options == dict(
        cloud_name="demo-cloud",
        api_key="test-key",
        api_secret="test+secret",
        prefix="uwc-connect-demo",
    )


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://example.org",
        "cloudinary://missing",
        "cloudinary://a:b@cloud.invalid",
        "cloudinary://a:b@cloud:123",
        "cloudinary://a:b@cloud/path",
        "cloudinary://a:b@cloud?api_secret=private",
    ],
)
def test_invalid_config_never_echoes_credentials(url):
    with pytest.raises(ImproperlyConfigured) as error:
        cloudinary_options(url)
    assert str(error.value) == "Set a valid Cloudinary server credential and project prefix."


@pytest.mark.parametrize("prefix", ["../other", "/other", "other/", "other?file", "other\\file"])
def test_prefix_is_isolated_and_validated(prefix):
    with pytest.raises(ImproperlyConfigured):
        cloudinary_options(urlunsplit(("cloudinary", "a:b@cloud", "", "", "")), prefix)
