"""Inline data that is not the page's records, or not the best way to them (FX-1226-01).

In battle-2026-12-26 ten right plans were lost. Two took a settings object for the page's one
record, and stores that refused their feed were told to read an analytics call. Five took
JSON in an attribute, or in a string without a name, although the raw HTML shows the records.
"""

from __future__ import annotations

import html as html_lib
import json

import pytest

from tests.unit.test_plan_truth import RUN, WORDS, cards, method, page, plan, shell

LONG = "Words that a visitor of the page never sees. " * 8
SITE = {"lang": "en", "title": "The guide", "description": LONG, "footerNote": {"text": LONG}}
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
