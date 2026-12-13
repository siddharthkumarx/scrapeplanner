"""Is the key data in the raw HTML, in an embedded JSON blob, or only after JavaScript?"""

from __future__ import annotations

import re

from scrapeplanner.html import HtmlDoc
from scrapeplanner.models import (
    EmbeddedBlob,
    EmbeddedStateReport,
    PlatformReport,
    RenderingReport,
    StructuredDataReport,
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


def data_blobs(embedded: EmbeddedStateReport) -> list[EmbeddedBlob]:
    """Inline state large enough to hold the page's records, widgets' settings left out."""
    return [b for b in embedded.blobs if b.bytes >= MIN_DATA_BLOB_BYTES and not config_blob(b)]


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
) -> RenderingReport:
    text = doc.visible_text
    report = RenderingReport(
        html_bytes=len(doc.html.encode("utf-8")),
        text_chars=len(text),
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
    return decide(report, structured.key_types, data_blobs(embedded), client_library(platform))


def decide(
    report: RenderingReport,
    key_types: list[str],
    blobs: list[EmbeddedBlob],
    library: str | None,
) -> RenderingReport:
    """The verdict from the measured page (text, links, scripts, app root, <noscript>), its
    schema.org types, its inline state and its client-side library. Pure, so a stored
    battle run can be planned again from its recorded features (battle/rescore.py)."""
    thin = report.text_chars < MIN_TEXT_CHARS
    bare = report.text_chars <= BARE_TEXT_CHARS
    if key_types:
        report.reasons.append("schema.org records in the HTML: " + ", ".join(key_types))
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
    client_thin = report.text_chars < CLIENT_THIN_TEXT_CHARS and (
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
        if blobs:
            report.reasons.append(f"also in {blobs[0].locator}")
    return report
