"""Sitemap and sitemap-index parsing: URL count, lastmod range, sample URLs."""

from __future__ import annotations

import gzip
import io
import re
import zlib
from collections import Counter
from dataclasses import dataclass, field
from typing import cast
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, ParseError, XMLPullParser

from scrapeplanner.models import SitemapReport

MAX_DECOMPRESSED = 60_000_000  # the sitemaps.org limit is 50 MB uncompressed
SAMPLE_SIZE = 5


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _maybe_gunzip(body: bytes) -> tuple[bytes, bool]:
    """Return (xml bytes, truncated)."""
    if not body.startswith(b"\x1f\x8b"):
        return body, False
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        data = decompressor.decompress(body, MAX_DECOMPRESSED)
    except zlib.error:
        try:  # a cut-off gzip stream still yields its first part
            return gzip.GzipFile(fileobj=io.BytesIO(body)).read(MAX_DECOMPRESSED), True
        except (OSError, EOFError):
            return b"", True
    return data, bool(decompressor.unconsumed_tail) or not decompressor.eof


MAX_CHILDREN_KEPT = 500
_DTD_RE = re.compile(rb"<!(?:doctype|entity)", re.IGNORECASE)


MAX_KINDS = 5_000
MAX_PATHS = 100_000
"""The addresses kept to look for the page's own: twice what one sitemap may hold."""
Kind = tuple[int, str]
"""How deep an address lies, and what its first part (or, one level deep, its ending) is."""
_LOCALE = re.compile(r"^[a-z]{2}(?:[-_][a-z]{2})?$", re.IGNORECASE)
_ENDING = re.compile(r"\.[a-z]{2,5}$", re.IGNORECASE)


def kind_of(url: str) -> Kind | None:
    """``/en/objects/1884-212`` -> (2, "objects"); ``None`` for a front page."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    steps = [step for step in parts.path.lower().split("/") if step]
    if len(steps) > 1 and _LOCALE.match(steps[0]):
        steps = steps[1:]
    if not steps or (len(steps) == 1 and _LOCALE.match(steps[0])):
        return None
    if len(steps) == 1:
        ending = _ENDING.search(steps[0])
        return 1, steps[0] if parts.query else ending.group(0) if ending else ""
    return len(steps), "#" if steps[0].isdigit() else steps[0]


def _path(url: str) -> str:
    """The address without its scheme, its host and the slash at its end."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    return f"{parts.path.rstrip('/')}?{parts.query}"


@dataclass
class Tally:
    """The addresses of a sitemap by their kind, with the first few of each."""

    count: Counter[Kind] = field(default_factory=Counter)
    first: dict[Kind, list[str]] = field(default_factory=dict)
    paths: set[str] = field(default_factory=set)

    def add(self, url: str) -> None:
        if len(self.paths) < MAX_PATHS:
            self.paths.add(_path(url))
        kind = kind_of(url)
        if kind is None or (kind not in self.count and len(self.count) >= MAX_KINDS):
            return
        self.count[kind] += 1
        first = self.first.setdefault(kind, [])
        if len(first) < SAMPLE_SIZE:
            first.append(url)

    def like(self, records: list[str]) -> tuple[int, list[str]] | None:
        """How many addresses look like those of the page's records, and the first ones.
        ``None`` when nothing is known of the records' addresses."""
        known = Counter(kind for url in records if (kind := kind_of(url)))
        if not known:
            return None
        kinds = {kind for kind, times in known.items() if times >= 0.2 * known.total()}
        found = [kind for kind in self.count if kind in kinds]
        depths = {depth for depth, _ in kinds if depth > 1}
        # /kitchen/pan-1 beside /garden/rake-7: the first part is a category, not a kind
        level = [kind for kind in self.count if kind[0] in depths and self.count[kind] >= 3]
        if found and len(level) >= 5:
            found = level
        if not found:
            found = [
                (depth, stem)
                for depth, stem in self.count
                if depth > 1 and any(stem == s and abs(depth - d) == 1 for d, s in kinds)
            ]
        flat = all(depth == 1 for depth, _ in kinds)
        if flat and len(self.paths) < MAX_PATHS and not self.paths & set(map(_path, records)):
            return 0, []  # /blue-lamp and /about look alike: none of the page's own is there
        total = sum(self.count[kind] for kind in found)
        return total, [url for kind in found for url in self.first[kind]][:SAMPLE_SIZE]


def parse(
    body: bytes, *, truncated: bool = False, tally: Tally | None = None
) -> tuple[SitemapReport, list[str]]:
    """Parse sitemap XML (plain or gzipped). Never resolves entities or DTDs.

    Returns the report and, for a sitemap index, the child sitemap URLs (capped).
    ``tally`` counts every address of a list of pages by its kind.
    """
    report = SitemapReport()
    locs: list[str] = []
    xml, cut = _maybe_gunzip(body)
    report.truncated = truncated or cut
    if _DTD_RE.search(xml):  # anywhere: a comment before it must not hide it (audit P-29)
        report.kind = "invalid"
        report.note = "DTD or entity declarations refused"
        return report, []
    parser: XMLPullParser[Element] = XMLPullParser(events=("start", "end"))
    root: str | None = None
    count = 0
    lastmods: list[str] = []
    sample: list[str] = []
    in_entry = False
    entry_has_loc = False  # image:loc and video:loc nest inside <url>; keep the first <loc>
    try:
        for offset in range(0, len(xml), 65536):
            parser.feed(xml[offset : offset + 65536])
            for item in parser.read_events():
                event, element = cast("tuple[str, object]", item)
                if not isinstance(element, Element):
                    continue
                tag = _local(str(element.tag))
                if event == "start":
                    if root is None:
                        root = tag
                    if tag in ("url", "sitemap"):
                        in_entry = True
                        entry_has_loc = False
                    continue
                if tag in ("url", "sitemap") and in_entry:
                    count += 1
                    in_entry = False
                    element.clear()
                elif tag == "loc" and in_entry and not entry_has_loc and element.text:
                    entry_has_loc = True
                    if tally is not None and root == "urlset":
                        tally.add(element.text.strip())
                    if len(sample) < SAMPLE_SIZE:
                        sample.append(element.text.strip())
                    if len(locs) < MAX_CHILDREN_KEPT:
                        locs.append(element.text.strip())
                elif tag == "lastmod" and in_entry and element.text:
                    lastmods.append(element.text.strip()[:10])
        parser.close()
    except ParseError:
        if count == 0 and root is None:
            report.kind = "invalid"
            report.note = "not XML"
            return report, []
        report.broken = not report.truncated  # cut off by the site, not by this tool's cap
        report.truncated = True
        if report.broken:
            report.note = "the file breaks off or is not well formed: an XML parser refuses it"
    if root == "urlset":
        report.kind = "urlset"
        report.url_count = count
    elif root == "sitemapindex":
        report.kind = "sitemapindex"
        report.child_sitemaps = count
    else:
        report.kind = "invalid"
        report.note = f"root element <{root}> is not a sitemap" if root else "empty"
        return report, []
    dated = sorted(value for value in lastmods if len(value) == 10 and value[4] == "-")
    report.with_lastmod = len(dated)
    if dated:
        report.newest_lastmod = dated[-1]
        report.oldest_lastmod = dated[0]
    report.sample_urls = sample
    return report, locs if root == "sitemapindex" else []


_OTHER_PAGES = re.compile(
    r"pages?\b|static|categor|taxonom|collection|tags?\b|author|users?\b|image|video|misc",
    re.IGNORECASE,
)
_PART = re.compile(r"\d+|\.gz$", re.IGNORECASE)


_LATEST = re.compile(r"news|image|video", re.IGNORECASE)


def pick_listed(urls: list[str], hints: tuple[str, ...]) -> str:
    """Which of the sitemaps that robots.txt names is read. One for news holds the articles
    of two days, one for images no pages: only where there is no other."""
    whole = [url for url in urls if not _LATEST.search(urlsplit(url).path)] or urls
    return next((url for hint in hints for url in whole if hint in url.lower()), whole[0])


def pick_child(urls: list[str], hints: tuple[str, ...]) -> tuple[str, bool] | None:
    """The child sitemap with the page's records, and whether that is known: the one whose
    name says so, or the one kind of file that is left without those for other pages. With
    several kinds left it is a guess: a count of blog posts says nothing about a list of flats."""
    for hint in hints:
        for url in urls:
            if hint in url.lower():
                return url, True
    if not urls:
        return None
    names = {
        url: _PART.sub("", urlsplit(url)._replace(scheme="", netloc="").geturl()) for url in urls
    }
    rest = [url for url in urls if not _OTHER_PAGES.search(names[url])] or urls
    if len({names[url] for url in rest}) == 1:
        return rest[0], True
    return urls[0], False
