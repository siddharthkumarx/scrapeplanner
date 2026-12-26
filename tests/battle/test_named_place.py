"""The battle reads inline data where the plan says it stands (FX-1226-01, cause c).

Since 0.2.2 a plan can name JSON in an attribute, assigned with ``var``, given to a call or
written as a string. The battle's reader knew script tags and window globals only, so 13
right plans of battle-2026-12-26 came out undecided.
"""

from __future__ import annotations

import gzip
import html as html_lib
import json
from pathlib import Path

import pytest

from battle import judge
from battle import records as rec
from scrapeplanner.detectors import embedded
from scrapeplanner.html import HtmlDoc

ROOT = Path(__file__).resolve().parents[2]
ITEMS = [
    {"id": i, "title": f"Laptop Model {i}", "description": "15.6 inch, 8 GB", "price": 400 + i}
    for i in range(9)
]
NAMES = [f"Laptop Model {i}" for i in range(9)]


def _attribute(name: str, value: object, tag: str = "div") -> str:
    said = html_lib.escape(json.dumps(value))
    return f"<html><body><p>Laptops</p><{tag} class='row' {name}=\"{said}\"></{tag}></body></html>"


def _script(text: str) -> str:
    return f"<html><body><div id='list'></div><script>{text}</script></body></html>"


def _astro(value: object) -> object:
    if isinstance(value, list):
        return [1, [_astro(v) for v in value]]
    if isinstance(value, dict):
        return [0, {k: _astro(v) for k, v in value.items()}]
    return [0, value]


JS_STRING = json.dumps(json.dumps({"rows": ITEMS})).replace("Laptop", "\\x4captop")
PLACES = {
    "div[data-items]": _attribute("data-items", ITEMS),
    "var data": _script(f"var data = {json.dumps(ITEMS)};\nfor (var i in data) {{ draw(i) }}"),
    "const rows": _script(f"const rows={json.dumps(ITEMS)};"),
    "shop.start": _script(f"shop.start({json.dumps({'items': ITEMS})});"),
    "JSON.parse": _script(f"boot(JSON.parse({JS_STRING}))"),
    "state": _script(f"state = JSON.parse({JS_STRING});"),
    "window.shop": _script(f"window.shop = JSON.parse({JS_STRING});"),
    "astro-island[props]": _attribute("props", {"items": _astro(ITEMS)}, "astro-island"),
}


@pytest.mark.parametrize("place", PLACES)
def test_the_reader_finds_the_records_at_the_place_the_plan_names(place: str) -> None:
    html = PLACES[place]
    assert [r.name for r in rec.embedded(html, place)] == NAMES
    assert rec.embedded(html, place)[3].price == "403"
    # the same words the tool uses for that place
    assert [b.locator for b in embedded.detect(HtmlDoc(html, "https://s.test/")).blobs] == [place]


def test_the_stored_practice_page_with_var_data() -> None:
    folder = ROOT / "checks" / "results" / "009-practice" / "quotes-toscrape-js" / "exchanges"
    html = gzip.decompress((folder / "001.body.gz").read_bytes()).decode("utf-8")
    records = rec.embedded(html, "var data")
    assert len(records) == 10
    # and the key values of the page are read as in its source, not as drawn by a script
    shown = "\n".join(r.name for r in records)
    truth, how = judge.rendering_truth([r.name for r in records], html, "Quotes to Scrape", shown)
    assert truth == "raw", how


def test_only_the_named_place_is_read() -> None:
    other = json.dumps([{"name": f"Follow us {i}", "url": f"/s/{i}"} for i in range(30)])
    html = PLACES["div[data-items]"].replace("</body>", f"<script>var links = {other}</script>")
    assert [r.name for r in rec.embedded(html, "div[data-items]")] == NAMES
    # a second element of the same kind: the longest list of them is the page's
    more = _attribute("data-items", ITEMS[:2])
    assert [r.name for r in rec.embedded(more + html, "div[data-items]")] == NAMES


@pytest.mark.parametrize(
    "place", ["div[data-items]", "var data", "shop.start", "JSON.parse", "astro-island[props]"]
)
def test_a_place_without_records_stays_without_records(place: str) -> None:
    settings = {"theme": "dark", "breakpoints": {"small": 640, "large": 1200}}
    pages = {
        "div[data-items]": _attribute("data-items", settings),
        "var data": _script(f"var data = {json.dumps(settings)}; var dataset = [1, 2"),
        "shop.start": _script(f"shop.start({json.dumps(settings)}); shop.start({{broken"),
        "JSON.parse": _script("x(JSON.parse('{broken')); y(JSON.parse(\"\\u12\"))"),
        "astro-island[props]": _attribute("props", {"a": [0, 1], "b": [1]}, "astro-island"),
    }
    assert rec.embedded(pages[place], place) == []
    assert rec.embedded("<html><body>nothing</body></html>", place) == []


def test_a_script_or_a_window_global_is_read_as_before() -> None:
    body = json.dumps({"jobs": [{"title": f"Role {i}"} for i in range(3)]})
    page = f"<script>window.__appData = {body}</script>"
    assert rec.embedded(page, "window.__appData") == rec.embedded(page)
    tag = f'<script id="state" type="application/json">{body}</script>'
    assert rec.embedded(tag, "script#state") == rec.embedded(tag)
    typed = f'<script type="text/json" data-state>{body}</script>'
    assert [r.name for r in rec.embedded(typed, "script[data-state]")] == [
        "Role 0",
        "Role 1",
        "Role 2",
    ]


@pytest.mark.parametrize("place", ["var tips", "script#tips"])
def test_a_list_elsewhere_says_nothing_for_the_named_place(place: str) -> None:
    """Found in review: a plan that names a widget came out right from the page's real list."""
    tips = json.dumps({"open": True, "delay": 3})
    named = {
        "var tips": f"<script>var tips = {tips};</script>",
        "script#tips": f'<script type="application/json" id="tips">{tips}</script>',
    }[place]
    state = json.dumps({"props": {"products": ITEMS}})
    page = f'{named}<script id="__NEXT_DATA__" type="application/json">{state}</script>'
    assert [r.name for r in rec.embedded(page, "script#__NEXT_DATA__")] == NAMES
    assert rec.embedded(page, place) == []


def test_a_place_that_cannot_be_read_leaves_the_whole_page() -> None:
    page = _script(
        f"window.__NUXT__ = (function(a){{return a}}(1)); window.x = {json.dumps(ITEMS)}"
    )
    assert [r.name for r in rec.embedded(page, "window.__NUXT__")] == NAMES


@pytest.mark.parametrize(("slides", "products"), [(3, 40), (4, 8), (6, 12)])
def test_a_few_slides_beside_the_list_decide_nothing(slides: int, products: int) -> None:
    """Found in review: one of the slides on the screen made the plan right."""
    shown = [rec.Record(name=f"Garden chair {i}") for i in range(products)]
    page = _attribute("data-slides", ITEMS[:slides])
    read = rec.embedded(page, "div[data-slides]")
    assert len(read) == slides
    text = rec.norm("\n".join(r.name for r in read + shown))  # the page shows both
    assert judge.another_list(read, shown, text)
    assert not judge.another_list(shown, shown, text)
    assert not judge.another_list(shown * 5, shown, text)  # the state holds the whole list
    assert not judge.another_list(shown[: (products + 1) // 2], shown, text)
    assert not judge.another_list(read, [], text)  # no list in the browser: the names decide


def test_the_quotes_are_the_list_though_the_reader_took_their_tags() -> None:
    folder = ROOT / "checks" / "results" / "009-practice"
    drawn = gzip.decompress((folder / "quotes-toscrape-js/exchanges/001.body.gz").read_bytes())
    quotes = rec.embedded(drawn.decode("utf-8"), "var data")
    pages = [
        gzip.decompress(f.read_bytes()).decode("utf-8", "replace")
        for f in sorted((folder / "quotes-toscrape" / "exchanges").glob("*.body.gz"))
    ]
    html = next(page for page in pages if 'class="quote"' in page)  # the same page, not drawn
    shown = rec.repeated_items(html, "https://quotes.toscrape.com/")
    assert len(quotes) == len(shown) == 10
    assert not judge.another_list(quotes, shown, rec.norm(rec.visible_text(html)))
    assert judge.another_list(quotes, shown, "another page altogether")


def test_names_that_the_browser_cuts_short_are_the_same_list() -> None:
    long = [rec.Record(name=f"Laptop number {i}, 15.6 inch, 8 GB, black") for i in range(9)]
    cut = [rec.Record(name=f"Laptop number {i}, 15...") for i in range(9)]
    assert not judge.another_list(long, cut, "")


def test_a_script_with_a_semicolon_behind_its_json_is_read() -> None:
    """Found in review: it was not, and a list elsewhere on the page made the plan right."""
    state = json.dumps({"props": {"products": ITEMS}})
    page = (
        '<script type="application/json" id="tips">[{"open": true}, {"open": false}];</script>'
        f'<script id="__NEXT_DATA__" type="application/json">{state}</script>'
    )
    assert rec.embedded(page, "script#tips") == []
