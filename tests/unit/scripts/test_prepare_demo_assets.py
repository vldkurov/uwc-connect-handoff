import hashlib
from io import BytesIO
from zipfile import ZipFile

import pytest

from scripts.prepare_demo_assets import extract_images, main, verified_download


def test_download_is_verified_before_replacing_existing_file(tmp_path, monkeypatch):
    destination = tmp_path / "asset"
    destination.write_bytes(b"original")
    monkeypatch.setattr(
        "scripts.prepare_demo_assets.urlopen", lambda *args, **kwargs: BytesIO(b"download")
    )
    with pytest.raises(ValueError, match="checksum"):
        verified_download("https://example.org", destination, "0" * 64)
    assert destination.read_bytes() == b"original"
    verified_download("https://example.org", destination, hashlib.sha256(b"download").hexdigest())
    assert destination.read_bytes() == b"download"


@pytest.mark.parametrize(
    "name",
    [
        "../secret",
        "media/images/../../secret",
        "media/images\\bad.png",
        "users.json",
        "/media/images/a.png",
    ],
)
def test_zip_rejects_unexpected_and_traversal_paths(tmp_path, name):
    archive = tmp_path / "bad.zip"
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("media/images/allowed.png", b"valid")
        bundle.writestr(name, b"no")
    with pytest.raises(ValueError):
        extract_images(archive, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_zip_preserves_original_case(tmp_path):
    archive = tmp_path / "good.zip"
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("media/images/Photo.JPG", b"photo")
    extract_images(archive, tmp_path / "output")
    assert (tmp_path / "output/media/images/Photo.JPG").read_bytes() == b"photo"


def test_downloader_refuses_to_touch_local_checkout(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    with pytest.raises(RuntimeError, match="Render builds only"):
        main()
