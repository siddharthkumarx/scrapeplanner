"""Pages on which a reader who wanted a wrong claim got one. Each is the smallest page that
shows the cause; the right plan stands in the name of the test."""

from __future__ import annotations

import json

import pytest

from scrapeplanner.detectors import antibot, platform, sitemaps
from scrapeplanner.html import HtmlDoc
from scrapeplanner.output.terminal import in_short
from tests.sitekit import Route
from tests.unit.test_plan_truth import (
    HTML,
    JSON,
    RUN,
    WORDS,
    XML,
    cards,
    method,
    page,
    plan,
    urls,
)

FIELDS = (
    "<dl><dt>Maker</dt><dd>Unknown</dd><dt>Year</dt><dd>1884</dd>"
    "<dt>Material</dt><dd>Brass</dd><dt>Room</dt><dd>12</dd></dl>"
)
RECORD = f"<p>A sundial from a garden wall.</p>{FIELDS}"


def tiles(count: int, stem: str = "/town/") -> str:
    return (
        '<div class="row">'
        + "".join(
            f'<div class="tile"><a href="{stem}place-{i}"><h3>Place number {i}</h3></a>'
            "<p>A short line of words about it</p></div>"
            for i in range(1, count + 1)
        )
        + "</div>"
    )


def under_heading(line: str, below: str) -> str:
    """The line in one block with the page's heading, as most sites have it."""
    return f"<html><body><div><h1>Our lamps</h1>{line}</div>{below}{RUN}</body></html>"


# -- what makes a page the page of one record ---------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "<p>Updated 18 December 2026</p>",
        "<p>Free delivery on orders over €50.</p>",
        "<p>138 lamps from €12</p>",
    ],
)
def test_a_date_or_a_price_near_the_heading_does_not_hide_an_empty_list(line: str) -> None:
    report = plan(under_heading(line, f'{WORDS}<div class="product-grid"></div>'))
    assert report.rendering.verdict == "browser_likely"
    assert report.plan.recommended == "browser"


@pytest.mark.parametrize("line", ["<p>138 lamps from €12</p>", "<p>Updated 18 December 2026</p>"])
def test_a_line_above_the_cards_leaves_them_a_list(line: str) -> None:
    report = plan(under_heading(line, f'<div class="cards">{cards()}</div>'))
    assert (report.listing.page, report.listing.records) == ("list", 24)


def test_a_block_of_labelled_fields_is_one_record_beside_related_cards() -> None:
    report = plan(page(f"{RECORD}<h2>Related objects</h2>{tiles(12, '/object/')}"))
    assert report.listing.page == "record"
    assert "one detail page per record" in " ".join(method(report, "html").notes)


def test_cards_that_go_with_a_record_do_not_make_it_a_list() -> None:
    report = plan(page(f"<p>A brass lamp.</p><h2>You may also like</h2>{tiles(4, '/p/')}"))
    assert report.listing.page == "record"


def test_a_date_that_stands_by_itself_belongs_to_the_text_below_it() -> None:
    body = f"<div><h1>A lamp returns</h1><p>2026-11-30</p>{WORDS}</div><h2>+</h2>{tiles(6)}"
    report = plan(f"<html><body>{body}</body></html>")
    assert report.listing.page == "record"


def test_a_price_list_of_terms_is_a_list() -> None:
    rows = "".join(f"<dt>Service {i}</dt><dd>{10 + i}.00 €</dd>" for i in range(40))
    report = plan(page(f"<dl>{rows}</dl>"))
    assert (report.listing.page, report.listing.records) == ("list", 40)


# -- tables --------------------------------------------------------------------------------


def rows(first: int, count: int, detail: str = "") -> str:
    return "".join(
        f'<tr><td>{i}</td><td><a href="/n/{i}">Notice {i}</a></td><td>{i} m</td></tr>{detail}'
        for i in range(first, first + count)
    )


HEADS = "<tr><th>No</th><th>Name</th><th>Size</th></tr>"


def test_tables_with_the_same_columns_are_one_list() -> None:
    parts = "".join(
        f"<h2>District {d}</h2><table>{HEADS}{rows(d * 100, 40)}</table>" for d in range(1, 9)
    )
    assert plan(page(parts)).listing.records == 320


def test_a_folded_row_under_each_row_is_not_a_record() -> None:
    fold = '<tr class="more"><td colspan="3">Details of the notice, folded away</td></tr>'
    report = plan(page(f"<table>{HEADS}{rows(1, 25, fold)}</table>"))
    assert report.listing.records == 25


def test_a_table_with_headings_and_no_rows_is_an_empty_list() -> None:
    table = f'<table id="readings"><thead>{HEADS}</thead><tbody></tbody></table>'
    about = {"@type": "Dataset", "@context": "https://schema.org", "name": "Readings"}
    data = f'<script type="application/ld+json">{json.dumps(about)}</script>'
    report = plan(page(WORDS * 3 + table, data + RUN, title="Readings"))
    assert report.plan.recommended == "browser"
    assert report.listing.empty == "table#readings"


# -- the empty place of a list, and what stands beside it ---------------------------------


def test_tiles_under_an_empty_list_are_not_the_list() -> None:
    body = f'<div id="hotel-list"></div><h2>Popular towns</h2>{tiles(12)}'
    report = plan(page(body, RUN, title="Hotels"))
    assert report.plan.recommended == "browser"
    assert report.listing.empty == "div#hotel-list"


def test_few_tiles_under_the_empty_place_of_an_app_are_a_doubt() -> None:
    body = f'<div id="search-app"></div><h2>Popular towns</h2>{tiles(8)}'
    report = plan(page(body, RUN, title="Hotels"))
    assert report.plan.verdict == "caution"
    assert report.plan.check_first
    assert "no browser" not in in_short(report).lower()


def test_an_app_that_describes_itself_is_not_a_record() -> None:
    about = {"@type": "SoftwareApplication", "@context": "https://schema.org", "name": "Board"}
    data = f'<script type="application/ld+json">{json.dumps(about)}</script>'
    report = plan(f'<html><head><title>Board</title>{data}</head><body><div id="root"></div>{RUN}')
    assert report.plan.recommended == "browser"


def test_a_frame_under_a_text_is_named_as_the_next_address() -> None:
    frame = '<iframe src="/works/list" width="900" height="900"></iframe>'
    report = plan(page(WORDS * 10 + frame))
    assert report.plan.verdict == "caution"
    assert "https://site.test/works/list" in (report.plan.check_first or "")


# -- walls ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "header",
    [
        '<header><a href="/login">Log in</a></header>',
        '<header><form action="/login"><input name="u"><input type="password" name="p">'
        "<button>Log in</button></form></header>",
        '<div class="cookie-bar"><p>We use cookies.</p><button>Accept all</button></div>',
        '<div class="lang"><p>Choose your country and language</p><a href="/de">Deutsch</a></div>',
    ],
)
def test_words_in_the_header_are_no_wall(header: str) -> None:
    report = plan(f"<html><body>{header}<h1>Sundial</h1>{RECORD}</body></html>")
    assert report.page.wall is None
    assert (report.plan.verdict, report.plan.recommended) == ("good", "html")


@pytest.mark.parametrize(
    ("title", "line"),
    [
        ("Page not found", "<p>Look at these instead.</p>"),
        ("Search", "<p>No results for “blue lamp”.</p>"),
        ("Welder", "<p>This job is no longer available.</p>"),
    ],
)
def test_suggestions_under_not_found_are_not_the_page_asked_for(title: str, line: str) -> None:
    body = f"{line}<h2>You may also like</h2>{tiles(8, '/p/')}"
    report = plan(page(body, title=title))
    assert report.page.wall == "not_found"
    assert report.plan.verdict == "unknown"


def test_a_hidden_line_for_an_emptied_filter_does_not_hide_the_list() -> None:
    body = f'<p class="no-results">No results.</p><div class="cards">{cards()}</div>'
    assert plan(page(body)).page.wall is None


def test_a_record_called_404_is_a_record() -> None:
    report = plan(page(RECORD, title="Model 404"))
    assert report.page.wall is None
    assert report.plan.verdict == "good"


def test_the_words_of_a_wall_are_quoted_without_their_neighbours() -> None:
    body = "<h1>Not found</h1><p>This page does not exist.</p><p>Opening hours: 9 to 5</p>"
    report = plan(f"<html><body>{body}</body></html>")
    assert report.page.wall == "not_found"
    assert "Opening" not in (report.page.wall_reason or "")


def test_members_behind_a_login_are_named() -> None:
    line = "<p>You are seeing 6 of 1,240 members. Log in to see all of them.</p>"
    body = f'<div class="cards">{cards(6)}</div>{line}'
    report = plan(page(body, title="Members"))
    assert report.plan.verdict == "caution"
    assert method(report).partial
    assert "after a login" in " ".join(report.plan.risks)
    assert "only a part of the list" in in_short(report)


# -- names in the text, scripts of a guard ------------------------------------------------


def test_the_name_of_a_shop_system_in_a_text_is_not_a_sign_of_it() -> None:
    text = "<p>We compare cdn.shopify.com, Shopify.theme and drupalSettings.</p>"
    assert platform.detect({}, [], HtmlDoc(page(text), "https://site.test/")).name == "unknown"


def test_the_script_of_a_guard_on_a_served_page_is_no_challenge() -> None:
    script = (
        '<script src="/_Incapsula_Resource?SWJIYLWA=719d34d31c8e3a6e6fffd425f7e032f3"></script>'
    )
    served = antibot.detect(200, HTML, [], page(f"<div>{cards()}</div>", script))
    alone = antibot.detect(200, HTML, [], f"<html><head>{script}</head><body></body></html>")
    assert [hit.status for hit in served] == ["present"]
    assert [hit.status for hit in alone] == ["challenge"]


# -- data in the page's scripts -----------------------------------------------------------

FLATS = [{"id": i, "title": f"Flat {i}", "price": 900 + i, "rooms": 3} for i in range(1, 25)]


@pytest.mark.parametrize(
    "written",
    [
        f"<script>drawMap({json.dumps(FLATS)});</script>",
        f"<script>var flats = {json.dumps(FLATS)};</script>",
        f"<script>var flats = JSON.parse({json.dumps(json.dumps(FLATS))});</script>",
        f"<flat-map :items='{json.dumps(FLATS)}'></flat-map>",
    ],
)
def test_records_in_a_call_a_string_or_an_attribute_need_no_browser(written: str) -> None:
    report = plan(page(f'<div id="results"></div>{written}', RUN, title="Flats"))
    assert (report.plan.verdict, report.plan.recommended) == ("good", "embedded_json")


def test_a_list_of_addresses_in_the_data_is_not_the_records() -> None:
    entries = [
        {"@type": "ListItem", "position": i, "url": f"https://site.test/p/lamp-{i}"}
        for i in range(1, 25)
    ]
    about = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": entries}
    data = f'<script type="application/ld+json">{json.dumps(about)}</script>'
    report = plan(page(f'<div class="cards">{cards()}</div>', data))
    assert report.structured.items[0].entries_hold == "addresses"
    assert report.plan.recommended == "html"


# -- the posts API of a blog system -------------------------------------------------------

WP = (
    '<link rel="https://api.w.org/" href="https://site.test/wp-json/">'
    '<script src="/wp-content/a.js"></script><script src="/wp-includes/b.js"></script>'
)
POSTS = [
    {
        "id": i,
        "date": "2026-12-01",
        "link": f"https://site.test/post-{i}/",
        "title": {"rendered": f"Post {i}"},
        "content": {"rendered": "Words"},
    }
    for i in range(1, 11)
]
WP_API = "https://site.test/wp-json/wp/v2/posts?per_page=1"


def wordpress(classes: str, main: str) -> str:
    return f'<html><head>{WP}</head><body class="{classes}"><h1>Homes</h1>{main}</body></html>'


def posts() -> dict[str, Route]:
    return {WP_API: (200, JSON | {"x-wp-total": "37"}, json.dumps(POSTS[:1]))}


def test_a_page_of_homes_is_not_read_from_the_posts_api() -> None:
    homes = tiles(12, "/property/")
    for classes in ("page", "post-type-archive-property", "single-property"):
        report = plan(wordpress(classes, homes), posts())
        assert report.plan.recommended == "html", classes


def test_a_page_that_does_not_say_what_it_shows_is_no_proof_for_the_posts_api() -> None:
    report = plan(wordpress("page", '<div id="listings-results"></div>' + RUN), posts())
    assert report.plan.recommended == "browser"
    said = method(report, "feed_api").summary
    assert "posts" in said


def test_a_blog_is_read_from_the_posts_api() -> None:
    report = plan(wordpress("blog", tiles(10, "/")), posts())
    assert report.plan.recommended == "feed_api"


# -- sitemaps ------------------------------------------------------------------------------


def test_a_sitemap_of_other_pages_does_not_count_the_records() -> None:
    other = "".join(
        f"<url><loc>https://site.test/{p}</loc></url>"
        for p in ("about", "contact", "press", "jobs")
    )
    xml = f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{other}</urlset>'
    more: dict[str, Route] = {"https://site.test/sitemap.xml": (200, XML, xml)}
    report = plan(page(RECORD), more, url="https://site.test/object/sundial-7")
    assert report.sitemap.record_urls == 0
    assert (method(report).est_requests or 0) >= 1000
    assert not any("about" in url for url in method(report).urls)


def test_the_child_sitemap_is_chosen_by_the_address_of_the_record() -> None:
    index = "".join(
        f"<sitemap><loc>https://site.test/{n}.xml</loc></sitemap>" for n in ("pages", "objects")
    )
    more: dict[str, Route] = {
        "https://site.test/sitemap.xml": (200, XML, f"<sitemapindex>{index}</sitemapindex>"),
        "https://site.test/pages.xml": (200, XML, urls(29)),
        "https://site.test/objects.xml": (200, XML, urls(2000).replace("/p/", "/object/")),
    }
    report = plan(page(RECORD), more, url="https://site.test/object/sundial-7")
    assert report.sitemap.child is not None
    assert report.sitemap.child.url == "https://site.test/objects.xml"
    assert report.sitemap.child.record_urls == 2000


def test_a_count_of_blog_posts_is_not_a_count_of_flats() -> None:
    index = "".join(
        f"<sitemap><loc>https://site.test/{n}.xml</loc></sitemap>" for n in ("posts", "news")
    )
    more: dict[str, Route] = {
        "https://site.test/sitemap.xml": (200, XML, f"<sitemapindex>{index}</sitemapindex>"),
        "https://site.test/posts.xml": (200, XML, urls(35)),
    }
    holder = '<div class="flat-list"></div>'
    report = plan(page(holder, RUN), more, url="https://site.test/flats")
    assert report.sitemap.child is not None
    assert report.sitemap.child.url_count == 35
    assert report.plan.recommended == "browser"
    assert method(report).est_requests is None


def test_addresses_are_compared_by_their_first_part() -> None:
    assert sitemaps.kind_of("https://s.test/en/objects/18-2") == (2, "objects")
    assert sitemaps.kind_of("https://s.test/") is None
    tally = sitemaps.Tally()
    for i in range(30):
        tally.add(f"https://s.test/recipes/soup-{i}")
    tally.add("https://s.test/about")
    assert tally.like(["https://s.test/recipes/bread"]) == (
        30,
        [f"https://s.test/recipes/soup-{i}" for i in range(5)],
    )
    assert tally.like([]) is None
    assert tally.like(["https://s.test/recipes/a/b/c/d"]) == (0, [])  # not of the same kind


# -- addresses that a plan may not name ---------------------------------------------------


def shop_feed(count: int) -> str:
    return json.dumps(
        {
            "products": [
                {
                    "id": i,
                    "title": f"Mug {i}",
                    "handle": f"mug-{i}",
                    "variants": [{"price": "9.00"}],
                }
                for i in range(count)
            ]
        }
    )


def test_a_plan_never_names_a_forbidden_next_page() -> None:
    signs = '<script src="https://cdn.shopify.com/s/files/1/t.js"></script><script>Shopify.theme={}</script>'
    goods = "".join(
        f'<li class="grid__item"><a href="/products/mug-{i}">Mug number {i}</a><b>9.00 €</b></li>'
        for i in range(24)
    )
    onward = '<a rel="next" href="/collections/all?page=2">Next</a>'
    more: dict[str, Route] = {
        "https://site.test/products.json?limit=250": (200, JSON, shop_feed(250))
    }
    report = plan(
        page(f"<ul>{goods}</ul>{onward}", signs),
        more,
        robots="User-agent: *\nDisallow: /*?page=\nDisallow: /*&page=\n",
        headers={"x-shopid": "1"},
        url="https://site.test/collections/all",
    )
    assert report.platform.name == "shopify"
    named = [url for m in report.plan.methods for url in m.urls]
    assert named
    assert not [url for url in named if "page=" in url]
    assert method(report, "feed_api").partial


def test_the_basket_is_not_named_as_the_data_of_the_page() -> None:
    calls = "<script>fetch('/api/cart').then(show); fetch('/api/session');</script>"
    report = plan(page('<div id="results"></div>', calls))
    assert report.listing.api is None
    calls = "<script>fetch('/api/cart'); fetch('/api/courses?from=0').then(show);</script>"
    report = plan(page('<div id="results"></div>', calls))
    assert report.listing.api == "https://site.test/api/courses?from=0"


# -- the words of the first screen --------------------------------------------------------


def test_a_list_without_a_next_page_may_be_whole() -> None:
    report = plan(page(f'<div class="cards">{cards()}</div>'))
    assert "they may be all of them" in in_short(report)
    assert "these may be all of them" in " ".join(method(report).notes)


def test_a_feed_that_says_how_many_it_holds_is_not_promised_for_more() -> None:
    report = plan(wordpress("blog", tiles(10, "/")), posts())
    assert "all 37 records" in in_short(report)
