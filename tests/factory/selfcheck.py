"""Check the written-down truth with a real browser, not with scrapeplanner.

For every site with records: are the names and prices in the raw markup, in its JSON-LD, in
an inline state, as the truth says, and does Chromium draw them? For a wall: are they absent?

``python -m tests.factory.selfcheck`` (needs playwright; about a minute).
"""

from __future__ import annotations

import gzip
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zlib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from html import unescape
from html.parser import HTMLParser
from typing import Any

from tests.factory.odd import OddSite
from tests.factory.pages import Site
from tests.factory.sites import build, load

CHROMIUM = os.environ.get("FACTORY_CHROMIUM")
JOBS = 8
AGENT = "Mozilla/5.0 (X11; Linux x86_64) made-up site check"


class _Text(HTMLParser):
    """The text a reader without scripts sees, and every script on its own."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.scripts: list[tuple[str, str]] = []
        self._in = ""
        self._type = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._in, self._type = tag, dict(attrs).get("type") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag == self._in:
            self._in = ""

    def handle_data(self, data: str) -> None:
        if self._in == "script":
            self.scripts.append((self._type, data))
        elif not self._in:
            self.text.append(data)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _unescaped(text: str) -> str:
    """JSON text with its ``\\uXXXX`` written out."""
    return _flat(re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m[1], 16)), text))


def _share(names: list[str], text: str) -> float:
    return sum(_flat(name) in text for name in names) / len(names)


def _raw(address: str) -> str:
    """The page as a reader without scripts gets it (Chromium hands out its own copy)."""
    try:
        with urllib.request.urlopen(address, timeout=20) as answer:
            body, kind = answer.read(), str(answer.headers["content-type"])
            packed = answer.headers["content-encoding"]
    except urllib.error.HTTPError as error:
        body, kind, packed = error.read(), str(error.headers["content-type"]), None
    if packed:
        body = gzip.decompress(body) if packed == "gzip" else zlib.decompress(body)
    named = re.search(r"charset=([\w-]+)", kind) or re.search(
        r'charset="?([\w-]+)', body[:2000].decode("latin-1")
    )
    return str(body.decode(named.group(1) if named else "utf-8", "replace"))


def check(row: dict[str, Any], browser: Any) -> list[str]:
    from tests.factory.server import Factory

    spec, truth = row["spec"], row["truth"]
    if spec.get("trap") in ("limit3", "limit10"):
        spec = {**spec, "trap": "none"}  # a browser asks for more than a reader does
    site = build(spec)
    problems: list[str] = []
    with Factory([site]) as (served,):
        inner = site.site if isinstance(site, OddSite) else site
        if "record" in truth:
            inner = Site({**inner.spec, "record": truth["record"]})
        works = truth.get("works", [])
        count = min(truth.get("per_page", 1), 200)
        names = [inner.record(n).name for n in range(1, count + 1)]
        context = browser.new_context(user_agent=AGENT, locale="en")
        page = context.new_page()
        page.route("**/*", lambda r: r.continue_() if "127.0.0.1" in r.request.url else r.abort())
        page.goto(served.origin + site.start, wait_until="load", timeout=20_000)
        page.wait_for_timeout(150)  # the fetch of a page that calls its API
        drawn = _flat(page.evaluate("document.body ? document.body.innerText : ''"))
        frames = " ".join(_flat(f.locator("body").inner_text()) for f in page.frames[1:])
        raw = _raw(served.origin + site.start)
        context.close()
    parsed = _Text()
    parsed.feed(raw)
    text = _flat(" ".join(parsed.text))
    ld = " ".join(body for kind, body in parsed.scripts if kind == "application/ld+json")
    other = " ".join(body for kind, body in parsed.scripts if kind != "application/ld+json")
    state, attributes = _unescaped(unescape(other)), _unescaped(unescape(raw))
    if truth["page"] != "records":
        if truth["page"] not in ("slow", "forbidden", "moved") and _share(names[:1], drawn) > 0:
            problems.append(f"{truth['page']}: a record is drawn")
        return problems
    where = {
        "html": _share(names, text),
        "structured_data": max(_share(names, _unescaped(ld)), "itemprop" in raw),
        "embedded_json": max(_share(names, state), _share(names, attributes)),
        "browser": max(_share(names, drawn), _share(names, frames)),
    }
    for method, share in where.items():
        if method in works and share < 1:
            problems.append(f"{method}: only {share:.0%} of the records are there")
        if method == "html" and method not in works and share > 0 and "partial_html" not in truth:
            problems.append(f"{method}: {share:.0%} of the records are there after all")
        if method == "embedded_json" and method not in works and spec.get("data") == "drawn":
            problems += ["the packed records can be read"] if share else []
    return problems


def _part(rows: list[dict[str, Any]]) -> list[tuple[int, str, list[str]]]:
    from playwright.sync_api import sync_playwright

    found = []
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=CHROMIUM)
        for row in rows:
            name = row["spec"].get("odd", "matrix")
            try:
                found.append((row["id"], name, check(row, browser)))
            except Exception as error:
                found.append((row["id"], name, [f"{type(error).__name__}: {error}"[:160]]))
        browser.close()
    return found


def main() -> None:
    skip = {"pdf", "download", "picture", "redirect_loop", "json_records", "rss", "login_401"}
    rows = [row for row in load() if row["spec"].get("odd") not in skip]
    parts = [rows[i::JOBS] for i in range(JOBS)]
    with ProcessPoolExecutor(JOBS) as pool:
        found = sorted(item for part in pool.map(_part, parts) for item in part)
    bad = [(number, name, why) for number, name, why in found if why]
    for number, name, why in bad[:60]:
        print(number, name, "; ".join(why))
    kinds = Counter(name for _, name, _ in bad)
    print(json.dumps({"checked": len(found), "against the truth": len(bad), "kinds": kinds}))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
