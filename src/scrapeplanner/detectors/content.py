"""What the analysed address answers with: a web page, data, or a file to download."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

ContentKind = Literal["html", "json", "rss", "atom", "file"]

_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"%PDF", "a PDF document"),
    (b"PK\x03\x04", "a ZIP archive or an office document"),
    (b"\x1f\x8b", "a compressed file"),
    (b"\x89PNG", "an image"),
    (b"\xff\xd8\xff", "an image"),
    (b"GIF8", "an image"),
    (b"RIFF", "an image or a sound"),
    (b"\x00\x00\x00", "a video or a binary file"),
    (b"7z\xbc\xaf", "a compressed file"),
    (b"Rar!", "a compressed file"),
)
_BY_TYPE: tuple[tuple[str, str], ...] = (
    ("application/pdf", "a PDF document"),
    ("application/zip", "a ZIP archive"),
    ("officedocument", "an office document"),
    ("application/msword", "an office document"),
    ("ms-excel", "a spreadsheet"),
    ("text/csv", "a CSV table"),
    ("image/", "an image"),
    ("video/", "a video"),
    ("audio/", "a sound file"),
    ("font/", "a font"),
    ("javascript", "a script"),
    ("text/css", "a style sheet"),
)


@dataclass(frozen=True)
class Content:
    kind: ContentKind
    label: str = ""
    """For a file, in words: "a PDF document"."""


def _is_json(text: str) -> bool:
    if text[:1] not in ("{", "["):
        return False
    try:
        json.loads(text)
    except (ValueError, RecursionError):
        return False
    return True


def classify(content_type: str, body: bytes, text: str) -> Content:
    """The kind of a 2xx answer, from its first bytes first and its declared type second:
    servers send a PDF as text/html and a page as text/plain."""
    start = body.lstrip()[:512]
    for magic, label in _MAGIC:
        if body.startswith(magic):
            return Content("file", label)
    lowered = start.lower()
    if b"<rss" in lowered or b"<rdf:rdf" in lowered:
        return Content("rss")
    if b"<feed" in lowered and b"<html" not in lowered:
        return Content("atom")
    if b"<urlset" in lowered or b"<sitemapindex" in lowered:
        return Content("file", "a sitemap")
    if "html" in content_type:
        return Content("html")
    if _is_json(text.strip()):
        return Content("json")
    if lowered.startswith((b"<!doctype html", b"<html")) or (
        content_type in ("", "text/plain") and start[:1] == b"<"
    ):
        return Content("html")
    for part, label in _BY_TYPE:
        if part in content_type:
            return Content("file", label)
    return Content("file", f"a file of type {content_type}" if content_type else "not a web page")
