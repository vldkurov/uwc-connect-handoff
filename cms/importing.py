"""Read the sanitized handover format without loading legacy models or credentials."""

import re
from collections import defaultdict
from pathlib import PurePosixPath
from urllib.parse import urlsplit

ALLOWED_MODELS = {
    "auth.group",
    "sites.site",
    "admin_pages.page",
    "admin_pages.section",
    "admin_pages.content",
    "admin_pages.text",
    "admin_pages.image",
    "admin_pages.url",
    "admin_pages.iframe",
    "locations.division",
    "locations.branch",
    "locations.person",
    "locations.phone",
    "locations.email",
}


def safe_external_url(value):
    """Retain ordinary external links and discard executable or credential-bearing URLs."""
    try:
        parsed = urlsplit(value or "")
        if (
            parsed.scheme in {"http", "https"}
            and parsed.hostname
            and not parsed.username
            and not parsed.password
        ):
            return value
    except ValueError:
        pass
    return ""


def safe_media_path(value):
    path = PurePosixPath(value or "")
    if (
        path.is_absolute()
        or ".." in path.parts
        or len(path.parts) != 2
        or path.parts[0] != "images"
    ):
        raise ValueError(f"Unexpected media path: {value!r}")
    return str(path)


def translated(fields, name, language):
    return fields.get(f"{name}_{language}") or fields.get(name) or ""


class LegacyContent:
    def __init__(self, records):
        self.rows = defaultdict(dict)
        self.sections = defaultdict(list)
        self.contents = defaultdict(list)
        self.skipped_embeds = 0
        for row in records:
            model = row.get("model", "")
            if model not in ALLOWED_MODELS:
                raise ValueError(f"Refusing non-handover model: {model}")
            self.rows[model][str(row["pk"])] = row["fields"]
            if model == "admin_pages.section":
                self.sections[row["fields"]["page"]].append((str(row["pk"]), row["fields"]))
            if model == "admin_pages.content":
                self.contents[row["fields"]["section"]].append(row["fields"])

    def page_blocks(self, page_id, language, images):
        blocks = []
        for section_id, section in sorted(
            self.sections[page_id], key=lambda item: item[1].get("order", 0)
        ):
            if section.get("status") != "PB":
                continue
            heading = translated(section, "title", language)
            if heading:
                blocks.append(("heading", heading))
            for content in sorted(self.contents[section_id], key=lambda row: row.get("order", 0)):
                if content.get("status") != "DY":
                    continue
                content_type = content.get("content_type", [])
                if (
                    not isinstance(content_type, list)
                    or len(content_type) != 2
                    or content_type[0] != "admin_pages"
                ):
                    raise ValueError("Content types must use the sanitized natural-key format.")
                kind = content_type[-1]
                item = self.rows[f"admin_pages.{kind}"].get(content["object_id"], {})
                value = translated(item, "content", language)
                if kind == "text" and value:
                    blocks.append(("paragraph", value))
                elif kind == "image" and value in images:
                    blocks.append(
                        (
                            "photo",
                            {
                                "image": images[value],
                                "alt_text": heading or "Ukrainian Welcome Centre",
                                "caption": "",
                            },
                        )
                    )
                elif kind == "url" and safe_external_url(value):
                    blocks.append(("link", {"url": value, "label": urlsplit(value).hostname}))
                elif kind == "iframe":
                    # Historical third-party embeds are not executed on the new site.
                    self.skipped_embeds += 1
        return blocks

    def first_text(self, page_id, language):
        for kind, value in self.page_blocks(page_id, language, {}):
            if kind == "paragraph":
                return value
        return ""


def first_valid_email(values):
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    for value in values:
        for candidate in re.findall(
            r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+", value or ""
        ):
            try:
                validate_email(candidate)
            except ValidationError:
                continue
            return candidate
    return ""
