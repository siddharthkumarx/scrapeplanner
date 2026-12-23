"""Is the key data in the raw HTML, in an embedded JSON blob, or only after JavaScript?"""

from __future__ import annotations

import re

from scrapeplanner.detectors.listing import NAMED
from scrapeplanner.detectors.structured import ABOUT_TYPES
from scrapeplanner.html import HtmlDoc
from scrapeplanner.models import (
    EmbeddedBlob,
    EmbeddedStateReport,
    ListingReport,
    PlatformReport,
    RenderingReport,
    StructuredDataReport,
    StructuredItem,
)

APP_ROOTS = ("#root", "#app", "#__next", "#__nuxt", "#___gatsby", "app-root", "#svelte")
MIN_TEXT_CHARS = 500
"""Below this much visible text a page is treated as thin."""
BARE_TEXT_CHARS = 50
"""At most this much text: the page shows next to nothing without JavaScript. With a
script it is a shell whatever its root element is called; with no script and no link it is
empty, and there is nothing to decide from."""
MIN_DATA_BLOB_BYTES = 5_000
CLIENT_THIN_TEXT_CHARS = 700
"""Below this much text, a page whose <noscript> asks for JavaScript, or that loads a
client-side library (React, Vue, Lit, Angular) as its platform, is drawn by script: the
battle of 9 Dec 2026 found the lists of such pages only after JavaScript ran."""
THIN_MAIN_CHARS = 700
"""Less text than this outside the menu and the footer: what a page has is elsewhere."""
SECONDARY_TYPES = frozenset({"Review", "VideoObject", "FAQPage", "QAPage", "HowTo"})
"""schema.org types that describe or accompany a page's record rather than being it."""
CLIENT_LIBRARIES = frozenset({"react", "vue", "lit", "angular"})
_CONFIG_BLOB = re.compile(
    r"settings|config|viewer[-_]?model|globals|metadata|i18n|translations?|locales?|reviews?\b",
    re.IGNORECASE,
)
_NOSCRIPT_RE = re.compile(
    r"enable javascript|javascript is (?:required|disabled)|requires javascript|"
    r"turn on javascript|need to enable javascript",
    re.IGNORECASE,
)


def config_blob(blob: EmbeddedBlob) -> bool:
    """A widget's or the site's settings (a reviews widget's, a site builder's viewer
    model, translations, globals): configuration, not the page's records."""
    return bool(_CONFIG_BLOB.search(blob.locator))


def _holds_records(blob: EmbeddedBlob) -> bool:
    if config_blob(blob) or blob.matches_page is False:
        return False
    if blob.records is None:  # not plain JSON: its size is all there is to go by
        return blob.bytes >= MIN_DATA_BLOB_BYTES
    return blob.records >= 1


def data_blobs(embedded: EmbeddedStateReport) -> list[EmbeddedBlob]:
    """Inline state that holds the page's records; settings, menus and words left out."""
    return [b for b in embedded.blobs if _holds_records(b)]


def dense(text: str) -> int:
    """Characters to add to a text's length for Chinese and Japanese: one of theirs says what
    takes two or three letters, and a full page looked thin without this."""
    return int(1.5 * sum("\u3040" <= c <= "\u9fff" or "\uac00" <= c <= "\ud7a3" for c in text))


def client_library(platform: PlatformReport | None) -> str | None:
    """The client-side library the page runs as its platform or beside it, if any."""
    if platform is None:
        return None
    for name in (platform.name, *platform.frameworks):
        if name in CLIENT_LIBRARIES:
            return name
    return None


def detect(
    doc: HtmlDoc,
    structured: StructuredDataReport,
    embedded: EmbeddedStateReport,
    platform: PlatformReport | None = None,
    listing: ListingReport | None = None,
) -> RenderingReport:
    text = doc.visible_text
    report = RenderingReport(
        html_bytes=len(doc.html.encode("utf-8")),
        text_chars=len(text),
        dense_chars=dense(text),
        links=len(doc.anchors),
        script_bytes=sum(len(script.text) for script in doc.scripts),
        external_scripts=sum(1 for script in doc.scripts if script.src),
    )
    for selector in APP_ROOTS:
        node = doc.tree.css_first(selector)
        if node is not None and len(node.text(deep=True).strip()) < 50:
            report.app_shell = True
            report.reasons.append(f"empty app root {selector}")
            break
    if _NOSCRIPT_RE.search(doc.noscript_text):
        report.noscript_warning = True
        report.reasons.append("<noscript> asks for JavaScript")
    return decide(
        report,
        record_types(structured, listing),
        data_blobs(embedded),
        client_library(platform),
        listing,
    )


def nothing_seen(listing: ListingReport | None) -> bool:
    """A page with some text, no record in sight, and a script that runs."""
    if listing is None or not listing.checked:
        return False
    return listing.page == "unknown" and (listing.script_runs or listing.frame is not None)


def record_types(
    structured: StructuredDataReport, listing: ListingReport | None = None
) -> list[str]:
    """The schema.org types that are the page's records. Next to a list of others, one
    featured product, the shop's own address or its questions and answers are not."""
    if listing is None or not listing.checked:
        return structured.key_types
    hollow = {i.type for i in structured.items if i.entries_hold == "addresses"}
    if listing.records and listing.page != "record":
        need = listing.records / 2
        good = {
            i.type
            for i in structured.items
            if max(own_count(i), i.entries or 0) >= need and i.entries_hold in (None, "records")
        }
        return [name for name in structured.key_types if name in good]
    said = [name for name in structured.key_types if name not in hollow]
    records = [name for name in said if name not in ABOUT_TYPES]
    if listing.page == "record":
        return records or (said if listing.reason == NAMED else [])
    if listing.empty:
        single = {
            i.type for i in structured.items if own_count(i) <= 1 and not (i.entries or 0) > 1
        }
        beside = single & (ABOUT_TYPES | SECONDARY_TYPES)
        return [name for name in said if name not in beside]
    return records if nothing_seen(listing) else said


def own_count(item: StructuredItem) -> int:
    """How many records of a type the page has: a product's variants are not counted."""
    return item.count - item.nested


def _by_records(
    report: RenderingReport,
    key_types: list[str],
    blobs: list[EmbeddedBlob],
    listing: ListingReport,
) -> bool:
    """The verdict from the records themselves, where the page shows them or their place."""
    blank = listing.blank_field
    seen = ""
    if listing.page == "record" and listing.reason != "running text":
        seen = f"one record in the raw HTML ({listing.reason})"
    elif listing.records and not blank:
        where = f", inside {listing.inside}" if listing.inside else ""
        seen = f"{listing.records} records in the raw HTML ({listing.selector}{where})"
    if seen:
        report.verdict = "raw_html"
        report.reasons.append(seen)
        if blobs:
            report.reasons.append(f"also in {blobs[0].locator}")
        return True
    if blank:
        why = f"{listing.records} records in the raw HTML, each with an empty {blank}"
    elif listing.empty and listing.script_runs:
        why = f"the list is not in the raw HTML: a script fills {listing.empty}"
    elif listing.frame and not key_types and not blobs and listing.main_chars < THIN_MAIN_CHARS:
        why = f"the page shows another one in a frame ({listing.frame})"
    else:
        return False
    report.reasons.append(why)
    if blobs:
        report.verdict = "embedded_json"
        report.reasons.append(f"data in {blobs[0].locator} ({blobs[0].bytes} bytes)")
    else:
        report.verdict = "raw_html" if key_types else "browser_likely"
    return True


def decide(
    report: RenderingReport,
    key_types: list[str],
    blobs: list[EmbeddedBlob],
    library: str | None,
    listing: ListingReport | None = None,
) -> RenderingReport:
    """The verdict from the measured page (text, links, scripts, app root, <noscript>), its
    schema.org types, its inline state and its client-side library. Pure, so a stored
    battle run can be planned again from its recorded features (battle/rescore.py). The
    records come first (``listing``), the amount of text only where they do not answer."""
    chars = report.text_chars + report.dense_chars
    thin = chars < MIN_TEXT_CHARS
    bare = report.text_chars <= BARE_TEXT_CHARS
    if key_types:
        report.reasons.append("schema.org records in the HTML: " + ", ".join(key_types))
    if listing is not None and listing.checked and _by_records(report, key_types, blobs, listing):
        return report
    has_script = report.script_bytes > 0 or report.external_scripts > 0
    if bare and not has_script and not report.links and not key_types and not blobs:
        report.verdict = "unknown"
        report.reasons.append(
            f"the page is empty ({report.text_chars} characters of text, no script, no link)"
        )
        return report
    scripted = (
        report.app_shell
        or report.script_bytes > 10 * max(report.text_chars, 1)
        or (bare and has_script)
    )
    client_thin = chars < CLIENT_THIN_TEXT_CHARS and (
        report.noscript_warning or library is not None
    )
    if (thin and scripted) or (client_thin and not key_types):
        if blobs:
            report.verdict = "embedded_json"
            report.reasons.append(f"data in {blobs[0].locator} ({blobs[0].bytes} bytes)")
        elif key_types:
            report.verdict = "raw_html"
        else:
            report.verdict = "browser_likely"
            why = f"only {report.text_chars:,} characters of text without JavaScript"
            if library and not scripted:
                why += f", and the page runs {library}"
            report.reasons.append(why)
    elif thin and blobs and not key_types:
        report.verdict = "embedded_json"
        report.reasons.append(f"little visible text; data in {blobs[0].locator}")
    else:
        report.verdict = "raw_html"
        report.reasons.append(f"{report.text_chars:,} characters of text, {report.links:,} links")
        if not key_types and not blobs and nothing_seen(listing):
            report.verdict = "unknown"
            report.reasons.append("no list and no single record seen; a script may draw them")
        if blobs:
            report.reasons.append(f"also in {blobs[0].locator}")
    return report
