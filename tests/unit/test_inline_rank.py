"""Inline data that is not the page's records, or not the best way to them (FX-1226-01).

In battle-2026-12-26 ten right plans were lost. Two took a settings object for the page's one
record, and stores that refused their feed were told to read an analytics call. Five took
JSON in an attribute, or in a string without a name, although the raw HTML shows the records.
"""

from __future__ import annotations

import html as html_lib
import json
import time

import pytest

from tests.unit.test_plan_truth import RUN, WORDS, cards, method, page, plan, shell

LONG = "Words that a visitor of the page never sees. " * 8
SITE = {  # the keys that VitePress writes
    **{"lang": "en", "dir": "ltr", "title": "The guide", "description": LONG, "base": "/"},
    **{"router": {"prefetchLinks": True}, "themeConfig": {"logo": LONG}, "locales": {}},
}
SHOP = {"App": {"appName": "storefront", "attributes": {"pageType": "home", "note": LONG}}}
STATS = {
    "App": {"appName": "storefront", "attributes": {"shopId": 7, "note": LONG}, "region": "x"},
    "Session": {},
    "Server": {"enabled": True, "source": "storefront", "clientId": 580},
}
"""Three objects side by side are no map of records when only one of them could be one."""
PAY = {"shopId": 77, "merchantName": "The lamp shop", "capabilities": ["3ds"], "note": LONG}


@pytest.mark.parametrize(
    "script",
    [
        f"<script>window.__SITE_DATA__ = {json.dumps(SITE)};</script>",
        f"<script>window.initData = {json.dumps(SITE)};</script>",
        f"<script>stats.load({json.dumps(SHOP)});</script>",
        f"<script>stats.load({json.dumps(STATS)});</script>",
        f'<script type="application/json" id="pay-capabilities">{json.dumps(PAY)}</script>',
        f'<script type="application/json" id="app-data">{json.dumps(PAY)}</script>',
        f"<script>window.themeConfigs = {json.dumps(SITE)};</script>",
    ],
)
def test_an_object_that_nothing_calls_a_record_is_no_record(script: str) -> None:
    drawn = plan(shell(script))
    assert drawn.plan.recommended == "browser"
    written = plan(page(WORDS * 12, script))
    assert written.plan.recommended == "html"


LAMP = {"title": "Tall lamp", "price": "80.00", "description": LONG}


@pytest.mark.parametrize(
    "script",
    [
        f"<script>window.__STATE__ = {json.dumps({'product': LAMP})};</script>",
        f'<script type="application/json" id="product-json">{json.dumps(LAMP)}</script>',
        f'<script type="application/json" data-product-json>{json.dumps(LAMP)}</script>',
        f"<script>var productData = {json.dumps(LAMP)};</script>",
        f"<script>window.article = {json.dumps(LAMP)};</script>",
    ],
)
def test_one_record_under_its_own_name_is_data(script: str) -> None:
    assert plan(shell(script)).plan.recommended == "embedded_json"


@pytest.mark.parametrize(
    "key",
    [
        "movie",
        "hotel",
        "car",
        "course",
        "restaurant",
        "company",
        "game",
        "detail",
        "productDetails",
    ],
)
def test_one_record_is_data_whatever_its_kind(key: str) -> None:
    """Found in review: seventeen words for a record were too few."""
    state = {"props": {"pageProps": {key: LAMP}}}
    tag = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    assert plan(shell(tag)).plan.recommended == "embedded_json"


@pytest.mark.parametrize("name", ["var data", "window.pageData", "window.product_info"])
def test_one_record_in_a_variable_of_any_name_is_data(name: str) -> None:
    script = f"<script>{name} = {json.dumps(LAMP)};</script>"
    assert plan(shell(script)).plan.recommended == "embedded_json"


@pytest.mark.parametrize("key", ["translations", "analytics", "configuration", "_nextI18Next"])
def test_one_record_may_have_one_key_of_a_site(key: str) -> None:
    """Found in the second review: a film with translations was taken for settings."""
    state = {"props": {"pageProps": {"film": {**LAMP, key: {"de": "ja"}}}}}
    tag = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    assert plan(shell(tag)).plan.recommended == "embedded_json"


@pytest.mark.parametrize("name", ["productName", "product_name", "movieTitle"])
def test_one_record_may_name_itself_in_two_words(name: str) -> None:
    state = {"props": {"pageProps": {"detail": {name: "Lamp", "text": LONG, "price": "9.00"}}}}
    tag = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    assert plan(shell(tag)).plan.recommended == "embedded_json"


@pytest.mark.parametrize("name", ["var resort", "window.countryHouse", "var featuredProduct"])
def test_part_of_a_word_is_not_a_word_for_settings(name: str) -> None:
    script = f"<script>{name} = {json.dumps(LAMP)};</script>"
    assert plan(shell(script)).plan.recommended == "embedded_json"


def test_a_name_from_the_page_costs_no_time() -> None:
    """Found in review: 3,000 underscores in a name took 23 seconds."""
    name = "_" * 60_000 + "x"
    start = time.perf_counter()
    plan(shell(f'<script>window.{name} = {{"title": "a", "price": "9"}};</script>'))
    assert time.perf_counter() - start < 5


def test_a_number_of_five_thousand_digits_is_no_crash() -> None:
    said = '{"title": "a", "price": ' + "9" * 5000 + "}"
    for script in (
        f"<script>window.lamp = {said};</script>",
        f'<script type="application/json" id="lamp">{said}</script>',
        f"<script>draw(JSON.parse('{said}'))</script>",
    ):
        assert plan(shell(script)).plan.recommended is not None


ROWS = [{"id": i, "title": f"Lamp number {i}", "price": "19.90"} for i in range(1, 25)]
SAID = html_lib.escape(json.dumps(ROWS))
STRING = json.dumps(json.dumps(ROWS))


@pytest.mark.parametrize(
    ("place", "extra"),
    [
        (f'<div data-items="{SAID}"></div>', ""),
        ("", f"<script>boot(JSON.parse({STRING}))</script>"),
    ],
)
def test_a_list_in_the_html_comes_before_an_attribute_or_a_nameless_string(
    place: str, extra: str
) -> None:
    listed = plan(page(cards() + place, extra))
    assert listed.plan.recommended == "html"
    data = method(listed, "embedded_json")
    assert data.usable
    assert "the page is rendered on the server: its HTML comes first" in data.notes
    # without the list in the HTML the same data is the plan, as before
    drawn = plan(page('<div id="app"></div>' + place, extra + RUN))
    assert drawn.plan.recommended == "embedded_json"


def test_a_state_with_a_name_still_comes_before_the_html() -> None:
    state = {"props": {"pageProps": {"products": ROWS}}}
    tag = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    assert plan(page(cards(), tag)).plan.recommended == "embedded_json"
    named = f"<script>window.catalog = JSON.parse({STRING});</script>"
    assert plan(page(cards(), named)).plan.recommended == "embedded_json"


def attribute(rows: object, name: str = "data-items") -> str:
    return f'<div {name}="{html_lib.escape(json.dumps(rows))}"></div>'


def test_an_attribute_with_more_of_the_same_list_comes_first() -> None:
    """Found in review: 24 cards in the HTML, no next page, and all 500 in the attribute."""
    every = [{"id": i, "title": f"Lamp number {i}", "price": "19.90"} for i in range(1, 501)]
    report = plan(page(cards() + attribute(every)))
    assert report.plan.recommended == "embedded_json"
    assert method(report).est_requests == 2


def test_an_attribute_about_one_of_the_records_is_not_the_list() -> None:
    kinds = [{"id": i, "title": f"Lamp number 3, size {i}", "price": "19.90"} for i in range(35)]
    report = plan(page(cards(4) + attribute(kinds, "data-product")))
    assert report.plan.recommended == "html"
    assert not method(report, "embedded_json").usable


def test_a_slider_beside_the_state_does_not_push_the_state_aside() -> None:
    """Found in review: the ranking looked at another blob than the plan names."""
    state = {"props": {"pageProps": {"products": ROWS}}}
    tag = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    slides = [{"title": f"Lamp number {i}", "text": LONG * 5} for i in range(1, 4)]
    report = plan(page(cards() + attribute(slides, "data-slides"), tag))
    assert report.plan.recommended == "embedded_json"
    assert "script#__NEXT_DATA__" in method(report).summary
