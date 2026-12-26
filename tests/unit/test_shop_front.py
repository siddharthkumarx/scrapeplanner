"""The front page of a shop lists its sections, and the shop's feed holds its products
(FX-1226-01: one right plan of battle-2026-12-26 lost, as no section is a product)."""

from __future__ import annotations

import json

import pytest

from scrapeplanner.models import Report
from tests.sitekit import Route
from tests.unit.test_plan_truth import JSON, WORDS, method, page, plan

SHOP = '<script src="https://cdn.shopify.com/s/files/1/theme.js"></script><script>Shopify.theme={"name":"Dawn"};Shopify.shop="lamps.myshopify.com"</script>'
FEED: dict[str, Route] = {
    f"https://site.test{prefix}/products.json?limit=250": (
        200,
        JSON,
        json.dumps(
            {
                "products": [
                    {
                        "id": i,
                        "title": f"Copper lamp no. {i}",
                        "handle": f"copper-lamp-{i}",
                        "variants": [{"price": "80.00"}],
                    }
                    for i in range(1, 41)
                ]
            }
        ),
    )
    for prefix in ("", "/en-gb")
}


def sections(prefix: str = "/collections/") -> str:
    return "".join(
        f'<section class="tile"><h2>Room {i}</h2>{WORDS}<a href="{prefix}room-{i}">See all</a>'
        "</section>"
        for i in range(1, 7)
    )


def front(url: str, main: str) -> Report:
    return plan(page(main, SHOP, title="The lamp shop"), FEED, url=url)


@pytest.mark.parametrize("url", ["https://site.test/", "https://site.test/en-gb"])
def test_the_front_page_of_a_shop_is_read_from_its_feed(url: str) -> None:
    report = front(url, sections())
    assert report.listing.page == "list"
    assert report.plan.recommended == "feed_api"


@pytest.mark.parametrize("url", ["https://site.test/blogs/news", "https://site.test/collections"])
def test_any_other_page_without_products_is_not(url: str) -> None:
    report = front(url, sections("/blogs/news/"))
    assert report.plan.recommended == "html"
    assert "are not those of this page" in method(report, "feed_api").summary
