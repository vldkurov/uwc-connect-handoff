"""Download only the checksum-pinned, already-public handover fixture and image bundle."""

import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

BASE_URL = "https://github.com/vldkurov/uwc-connect-handoff/releases/download/handoff-2026-12-11/"
SOURCE_SHA256 = "93b75be4d9a733b4cd844c2d2e9eac9cd8dbaf1f7a54c93c86b8b4af081c1f1c"
MEDIA_SHA256 = "96f88620eb6af2243cb29802e1fa1239c47824d909b8c0e7258268bba2037b4b"


def verified_download(url, destination, expected_digest):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        downloaded = Path(temp) / "download"
        digest = hashlib.sha256()
        with urlopen(url, timeout=60) as response, downloaded.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != expected_digest:
            raise ValueError("Public demo asset checksum mismatch; refusing to import.")
        shutil.copyfile(downloaded, destination)


def extract_images(archive, destination):
    destination = Path(destination).resolve()
    with ZipFile(archive) as bundle:
        entries = bundle.infolist()
        if len(entries) > 100 or sum(item.file_size for item in entries) > 100 * 1024 * 1024:
            raise ValueError("Unexpected demo media archive size.")
        for item in entries:
            path = PurePosixPath(item.filename)
            if (
                not item.filename.startswith("media/images/")
                or ".." in path.parts
                or "\\" in item.filename
                or path.is_absolute()
                or item.is_dir()
            ):
                raise ValueError("Unexpected path in public media archive.")
        for item in entries:
            target = destination / item.filename
            if not target.resolve().is_relative_to(destination):
                raise ValueError("Unsafe media destination.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(item) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


def main():
    if os.environ.get("RENDER") != "true":
        raise RuntimeError(
            "This downloader is for Render builds only; local media are left intact."
        )
    root = Path(__file__).resolve().parents[1]
    verified_download(
        BASE_URL + "uwc-demo.json", root / "assets/legacy-content.json", SOURCE_SHA256
    )
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / "media.zip"
        verified_download(BASE_URL + "uwc-media.zip", archive, MEDIA_SHA256)
        extract_images(archive, root)
    print("Verified public demo content and 47 original images are ready.")


if __name__ == "__main__":
    main()
