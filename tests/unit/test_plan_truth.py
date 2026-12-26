"""One small page for each kind of wrong claim that the factory found (tests/factory): what
stands in the raw page decides the plan, not how much of it there is."""

from __future__ import annotations

import json

import pytest

from scrapeplanner.analyze import Options, analyze
from scrapeplanner.models import MethodPlan, Report
from tests.sitekit import Route, transport

HTML = {"content-type": "text/html; charset=utf-8"}
JSON = {"content-type": "application/json"}
XML = {"content-type": "application/xml"}
TXT = {"content-type": "text/plain"}
MENU = "<header><nav><ul>" + "".join(
    f'<li><a href="/m/{i}">Department {i}</a></li>' for i in range(40)
)
MENU += "</ul></nav></header>"
FOOT = "<footer><p>All rights reserved, opening hours, contact</p></footer>"
WORDS = "<p>Our workshop opens at eight in the morning and closes late in the evening.</p>"
RUN = '<script src="/app.js"></script>'


def cards(count: int = 24) -> str:
    return "".join(
        f'<div class="card"><a href="/p/lamp-{i}">Lamp number {i}</a>'
        '<b class="price">19.90 €</b></div>'
        for i in range(1, count + 1)
    )


def page(main: str, extra: str = "", title: str = "Lamps") -> str:
    return (
        f"<html><head><title>{title}</title></head><body>{MENU}<h1>{title}</h1>{main}{FOOT}"
        f"{extra}</body></html>"
    )


def plan(
    body: str,
    more: dict[str, Route] | None = None,
    robots: str | bytes = "User-agent: *\nDisallow: /basket\n",
    headers: dict[str, str] | None = None,
    url: str = "https://site.test/lamps",
) -> Report:
    routes: dict[str, Route] = {
        "https://site.test/robots.txt": (200, TXT, robots),
        url: (200, HTML | (headers or {}), body),
        **(more or {}),
    }
    return analyze(url, Options(), transport=transport(routes), sleep=lambda _: None)


def method(report: Report, name: str | None = None) -> MethodPlan:
    wanted = name or report.plan.recommended
    return next(m for m in report.plan.methods if m.name == wanted)


def urls(count: int, host: str = "site.test") -> str:
    locs = "".join(f"<url><loc>https://{host}/p/lamp-{i}</loc></url>" for i in range(1, count + 1))
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{locs}</urlset>'


# -- half and half: the menu and the words come from the server, the list does not ---------


@pytest.mark.parametrize(
    "holder",
    [
        '<div class="product-grid"></div>',
        '<ul id="results"></ul>',
        '<table><tbody id="table-body"></tbody></table>',
        '<main id="content"></main>',
        '<div class="x1"><div class="skeleton"></div></div>',
        '<div id="q7">Loading…</div>',
        '<div id="q7">Wird geladen…</div>',
        "<product-list></product-list>",
    ],
)
def test_an_empty_list_on_a_page_with_text_needs_a_browser(holder: str) -> None:
    report = plan(page(WORDS * 4 + holder, RUN))
    assert report.rendering.verdict == "browser_likely"
    assert (report.plan.verdict, report.plan.recommended) == ("caution", "browser")
    assert report.listing.empty
    assert report.listing.empty in " ".join(report.rendering.reasons)


def test_an_article_with_a_loading_part_is_a_doubt_not_a_promise() -> None:
    report = plan(page(WORDS * 14 + '<div id="q7">Loading…</div>', RUN))
    assert report.rendering.verdict == "unknown"
    assert report.plan.verdict == "caution"
    assert report.plan.check_first
    assert "Ctrl+U" in report.plan.check_first


def test_an_article_stays_a_good_fit() -> None:
    body = page(f"<article><time>1 May 2026</time>{WORDS * 14}</article><div id='x'></div>", RUN)
    report = plan(body)
    assert (report.plan.verdict, report.plan.recommended) == ("good", "html")
    assert report.plan.check_first is None


def test_a_page_with_no_record_in_sight_is_a_doubt() -> None:
    report = plan(page(WORDS * 5, RUN))
    assert report.rendering.verdict == "unknown"
    assert (report.plan.verdict, report.plan.recommended) == ("caution", "html")
    assert report.plan.check_first
    assert method(report, "browser").summary.startswith("not known")


def test_records_with_an_empty_price_need_a_browser() -> None:
    items = "".join(
        f'<li><a href="/p/{i}">Lamp number {i}</a> <span class="price"></span></li>'
        for i in range(12)
    )
    report = plan(page(f"<ul>{items}</ul>", RUN))
    assert report.listing.blank_field == "price"
    assert report.plan.recommended == "browser"
    assert "empty price" in method(report, "html").summary


def test_a_few_teasers_above_an_empty_list_are_a_doubt() -> None:
    report = plan(page(cards(4) + '<div id="product-list"></div>', RUN))
    assert report.plan.verdict == "caution"
    assert report.plan.check_first
    assert "only 4 records" in report.plan.check_first


def test_a_list_from_the_server_stays_a_good_fit() -> None:
    """A cookie notice, a CAPTCHA and an empty chat box have nothing to do with the records."""
    extra = '<div id="chat-root"></div><div class="cookie-banner">We use cookies</div>' + RUN
    report = plan(page(cards(), extra))
    assert (report.plan.verdict, report.plan.recommended) == ("good", "html")
    assert report.listing.records == 24
    assert report.rendering.reasons[0].startswith("24 records in the raw HTML")


def test_a_frame_with_the_list_is_named() -> None:
    report = plan(page('<iframe src="/lamps-list.html" width="100%"></iframe>', RUN))
    assert report.plan.recommended == "browser"
    assert "https://site.test/lamps-list.html" in " ".join(method(report).notes)


def test_records_only_a_template_holds_are_in_the_raw_html() -> None:
    report = plan(page(f'<div id="app"></div><template id="t">{cards()}</template>', RUN))
    assert report.rendering.verdict == "raw_html"
    assert report.listing.inside == "<template>"


# -- one record or a list ------------------------------------------------------------------


def test_a_product_with_others_beside_it_is_one_record() -> None:
    main = f'<div class="one"><h1>Tall lamp</h1><p class="price">80 €</p></div>{cards(8)}'
    report = plan(page(main))
    assert report.listing.page == "record"
    assert method(report).est_requests == 1000


def test_a_table_about_one_thing_is_no_list() -> None:
    rows = "".join(f"<tr><th>Field {i}</th><td>value {i}</td></tr>" for i in range(9))
    assert plan(page(f"<table>{rows}</table>{WORDS}")).listing.records == 0


def test_rows_of_a_table_are_records() -> None:
    rows = "".join(f"<tr><td>Town {i}</td><td>{i}00</td><td>west</td></tr>" for i in range(9))
    report = plan(page(f"<table><tr><th>Town</th><th>People</th></tr>{rows}</table>"))
    assert report.listing.records == 9


# -- how many requests ---------------------------------------------------------------------


def test_a_list_with_a_next_page_is_read_by_the_page() -> None:
    pager = '<div class="pager"><a href="/lamps?page=2">2</a> <a rel="next" href="/lamps?page=2">'
    report = plan(page(f"{cards()}{pager}Next</a></div>"))
    assert method(report).est_requests == 42  # 1,000 records, 24 on a page
    assert method(report).urls == ["https://site.test/lamps", "https://site.test/lamps?page=2"]


def test_a_pager_that_ends_says_how_long_the_list_is() -> None:
    links = "".join(f'<a href="/lamps?page={n}">{n}</a>' for n in (1, 2, 3, 9))
    report = plan(
        page(f'{cards()}<div class="pager">{links}<a href="/lamps?page=2">Next</a></div>')
    )
    assert report.listing.pages == 9
    assert method(report).est_requests == 9


def test_a_pager_in_full_view_may_go_on() -> None:
    links = "".join(f'<a href="/lamps?page={n}">{n}</a>' for n in range(1, 6))
    report = plan(
        page(f'{cards()}<div class="pager">{links}<a href="/lamps?page=2">Next</a></div>')
    )
    assert report.listing.pages is None
    assert method(report).est_requests == 42


def pager(numbers: tuple[int, ...], *, now: int = 1, onward: bool = True, said: str = "") -> str:
    links = "".join(
        f"<b>{n}</b>" if n == now else f'<a href="/lamps?page={n}">{n}</a>' for n in numbers
    )
    more = f'<a href="/lamps?page={now + 1}">Next</a>' if onward else ""
    return f'<div class="pager">{links}{more}<p>{said}</p></div>'


@pytest.mark.parametrize(
    "said",
    [
        "Page 1 of 4",
        "Seite 1 von 4",
        "Page 1 sur 4",
        "Página 1 de 4",
        "Pagina 1 di 4",
        "Page 1 / 4",
    ],
)
def test_a_page_that_writes_its_page_count_is_believed(said: str) -> None:
    """FX-1226-01: "Page 1 of 4" stood on the page, and the plan said 42 requests."""
    report = plan(page(cards() + pager((), said=said)))
    assert report.listing.pages == 4
    assert method(report).est_requests == 4
    assert "ends at page 4" in " ".join(method(report).notes)


@pytest.mark.parametrize(
    "said",
    [
        "Page 2 of 4",
        "Page 1 of 4,000 reviews",
        "Page 1 of",
        "Room 1 of 4",
        "Page 1 of 0",
        "Page 1 of the list, last changed in 2026",
        "1 of 4",
    ],
)
def test_other_words_with_two_numbers_are_no_page_count(said: str) -> None:
    assert plan(page(cards() + pager((), said=said))).listing.pages is None


REVIEWS = '<section class="reviews"><h2>Reviews</h2><p>{}</p></section>'


@pytest.mark.parametrize(
    ("main", "count"),
    [
        (pager((1, 2, 3, 42)) + REVIEWS.format("Page 1 of 3"), 42),
        (pager(()) + REVIEWS.format("Page 1 of 1"), None),
        (pager(()) + REVIEWS.format("Page 1 of 3"), None),
        (pager((), said='<a class="last" href="/lamps?page=42">End</a> Page 1 of 1'), 42),
        (pager(()) + "<footer><p>Catalogue as PDF</p><p>Page 1 of 2</p></footer>", None),
        (pager((), said="Page 1 of 1"), None),
        (pager((2, 3, 4), said="Page 1 of 3"), None),
    ],
)
def test_a_page_count_outside_the_pager_is_not_the_lists(main: str, count: int | None) -> None:
    """Found in review: any "Page 1 of 3" was believed, also that of a reviews widget."""
    assert plan(page(cards() + main)).listing.pages == count


def test_the_last_page_stands_behind_the_gap_of_the_pager() -> None:
    assert plan(page(cards() + pager((1, 2, 3, 19, 20)))).listing.pages == 20
    # on page 9 its own number is no link: "1 ... 7 8 [9] 10" has no gap behind the page
    late = plan(
        page(cards() + pager((1, 7, 8, 9, 10), now=9)), url="https://site.test/lamps?page=9"
    )
    assert late.listing.pages is None
    more = plan(
        page(cards() + pager((1, 8, 9, 10, 31), now=9)), url="https://site.test/lamps?page=9"
    )
    assert more.listing.pages == 31


def test_the_last_page_of_a_list_knows_its_count_too() -> None:
    end = pager((1, 2, 3, 4), now=4, onward=False, said="Page 4 of 4")
    report = plan(page(cards() + end), url="https://site.test/lamps?page=4")
    assert report.listing.next_url is None
    assert method(report).est_requests == 4


@pytest.mark.parametrize(
    "button", ["Load more", "Mehr anzeigen", "Voir plus", "もっと見る", "عرض المزيد"]
)
def test_a_list_that_goes_on_by_script_is_not_promised_whole(button: str) -> None:
    report = plan(page(f"{cards()}<button>{button}</button>", RUN))
    assert report.plan.recommended == "html"
    assert (method(report).partial, method(report).est_requests) == (True, 1)
    assert "loads more by script" in " ".join(method(report).notes)


def test_a_list_that_goes_on_by_script_is_read_from_the_sitemap() -> None:
    more: dict[str, Route] = {"https://site.test/sitemap.xml": (200, XML, urls(300))}
    report = plan(page(f"{cards()}<button>Load more</button>", RUN), more)
    assert method(report).est_requests == 301
    assert method(report).urls[0] == "https://site.test/p/lamp-1"


def test_a_forbidden_next_page_is_not_in_the_plan() -> None:
    pager = '<a rel="next" href="/lamps?page=2">Next</a>'
    report = plan(page(cards() + pager), robots="User-agent: *\nDisallow: /*?page=\n")
    assert not any("page=2" in url for m in report.plan.methods for url in m.urls)
    assert "robots.txt disallows the next page" in " ".join(method(report).notes)


@pytest.mark.parametrize(
    ("body", "says"),
    [
        (urls(300, "other.test"), "another host"),
        (urls(300)[:4000], "breaks off"),
    ],
)
def test_a_sitemap_of_no_use_is_not_counted_on(body: str, says: str) -> None:
    more: dict[str, Route] = {"https://site.test/sitemap.xml": (200, XML, body)}
    report = plan(page(f"{cards()}<button>Load more</button>", RUN), more)
    assert says in (report.sitemap.note or "")
    assert method(report).est_requests == 1


# -- data in the page ----------------------------------------------------------------------


def shell(script: str) -> str:
    return page('<div id="app"></div>', script + RUN)


@pytest.mark.parametrize(
    "script",
    [
        '<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":%s}}</script>',
        '<script type="application/json" id="state">%s</script>',
        "<script>window.__PRELOADED_STATE__ = %s;</script>",
        "<script>window.catalog = %s;</script>",
        "<script>var data = %s;</script>",
        "<script>window.__NUXT__ = %s;</script>",
    ],
)
def test_a_small_state_with_the_records_needs_no_browser(script: str) -> None:
    rows = [{"id": i, "title": f"Lamp {i}", "price": "9.90"} for i in range(12)]
    report = plan(shell(script % json.dumps({"items": rows})))
    assert report.embedded.blobs[0].records == 12
    assert (report.plan.verdict, report.plan.recommended) == ("good", "embedded_json")


def test_json_packed_into_a_string_is_read() -> None:
    rows = [{"title": f"Lamp {i}", "price": "9.90"} for i in range(12)]
    state = {"props": {"pageProps": {"payload": json.dumps({"products": rows})}}}
    tag = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    assert plan(shell(tag)).plan.recommended == "embedded_json"


def test_records_in_an_attribute_are_data() -> None:
    rows = json.dumps([{"title": f"Lamp {i}", "price": "9.90"} for i in range(12)])
    report = plan(page(f"<div id='app' data-items='{rows}'></div>", RUN))
    assert report.embedded.blobs[0].locator == "div#app[data-items]"
    assert report.plan.recommended == "embedded_json"


@pytest.mark.parametrize(
    "state",
    [
        {"messages": {f"word.{i}": "a label in the reader's language" for i in range(300)}},
        {"menu": [{"title": f"Department {i}", "url": f"/m/{i}", "id": i} for i in range(200)]},
        {"settings": {f"option{i}": {"on": True, "label": "a label"} for i in range(200)}},
        {"title": "Chat with us", "description": "We answer soon"},
    ],
)
def test_words_menus_and_settings_are_no_records(state: dict[str, object]) -> None:
    tag = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    report = plan(shell(tag))
    assert report.plan.recommended == "browser"


def test_a_state_without_the_records_of_the_page_is_not_offered() -> None:
    rows = [{"name": f"Widget {i}", "body": "of another kind"} for i in range(100)]
    tag = f'<script type="application/json" id="widgets">{json.dumps(rows)}</script>'
    report = plan(page(cards(), tag))
    assert report.embedded.blobs[0].matches_page is False
    assert report.plan.recommended == "html"


@pytest.mark.parametrize(
    "extra",
    [
        {"@type": "Product", "name": "Lamp of the month", "offers": {"price": "5"}},
        {"@type": "LocalBusiness", "name": "The shop", "address": "1 High Street"},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": "Do you ship?"}]},
    ],
)
def test_structured_data_about_something_else_is_not_the_list(extra: dict[str, object]) -> None:
    tag = f'<script type="application/ld+json">{json.dumps(extra)}</script>'
    listed = plan(page(cards(), tag))
    assert listed.plan.recommended == "html"
    drawn = plan(page('<div id="product-list"></div>', tag + RUN))
    if extra["@type"] != "Product":
        assert drawn.plan.recommended == "browser"


def test_variants_are_one_product() -> None:
    group = {
        "@type": "ProductGroup",
        "name": "Tall lamp",
        "hasVariant": [{"@type": "Product", "name": f"Tall lamp {i}"} for i in range(30)],
    }
    tag = f'<script type="application/ld+json">{json.dumps(group)}</script>'
    report = plan(page("<p>80 €</p>", tag, title="Tall lamp"))
    assert method(report).est_requests == 1000


# -- a page that is something else, with status 200 ----------------------------------------

WALLS = [
    ("not_found", "<h1>Page not found</h1>", ""),
    ("not_found", "<h1>Seite nicht gefunden</h1>", ""),
    ("not_found", "<h1>页面不存在</h1>", ""),
    ("refusal", "<h1>Access denied</h1><p>Your request was blocked.</p>", ""),
    ("refusal", "<h1>アクセスが拒否されました</h1>", ""),
    ("login", '<form><input name="u"><input type="password"><button>Go</button></form>', ""),
    ("consent", "<h1>本网站使用Cookie</h1><form><button>全部接受</button></form>", ""),
    ("country", "<h1>Choose your country</h1>", ""),
    (
        "country",
        '<h1>Hello</h1><a href="/de/">A</a><a href="/fr/">B</a><a href="/en-gb/">C</a>',
        "",
    ),
    ("age", "<h1>Are you over 18?</h1><button>Yes</button>", ""),
    ("queue", "<h1>You are now in line</h1>", ""),
    ("moved", "<p>One moment</p>", '<meta http-equiv="refresh" content="0; url=/lamps/all">'),
    ("nothing", "<p>Soon.</p>", ""),
]


@pytest.mark.parametrize(("name", "main", "head"), WALLS)
def test_a_wall_with_status_200_is_no_page_to_plan(name: str, main: str, head: str) -> None:
    more: dict[str, Route] = {"https://site.test/sitemap.xml": (200, XML, urls(9))}
    report = plan(f"<html><head>{head}</head><body>{main}</body></html>", more)
    assert report.page.wall == name
    assert report.plan.recommended is None
    assert report.plan.verdict in ("unknown", "not_a_fit")
    assert not any(m.usable for m in report.plan.methods)
    assert report.plan.next_steps
    # nothing more is asked of the site once it has said no
    if name == "refusal":
        assert [entry.purpose for entry in report.requests] == ["robots", "page"]
        assert report.stopped is not None
        assert report.stopped.reason == "blocked"


def test_a_consent_notice_above_the_records_is_no_wall() -> None:
    notice = '<div class="notice"><p>We use cookies.</p><button>Accept</button></div>'
    report = plan(page(notice + cards()))
    assert report.page.wall is None
    assert report.plan.verdict == "good"


def test_an_article_about_a_refusal_is_no_wall() -> None:
    words = "<p>Why does a server answer with access denied, and what can its owner do?</p>"
    report = plan(page(f"<article><time>1 May 2026</time>{words * 14}</article>"))
    assert report.page.wall is None
    assert report.plan.verdict == "good"


# -- the platform and its feed -------------------------------------------------------------


def test_one_image_from_a_shop_platform_is_not_that_platform() -> None:
    image = '<img src="https://cdn.shopify.com/s/files/1/badge.png">'
    report = plan(page(cards() + image))
    assert report.platform.name == "unknown"
    assert report.platform.trace
    assert "Shopify" in report.platform.trace
    assert report.plan.recommended == "html"


def test_a_blog_feed_is_not_the_shop_page() -> None:
    posts = [
        {
            "id": i,
            "link": f"https://site.test/2026/05/post-{i}/",
            "title": {"rendered": f"Post {i}"},
        }
        for i in range(10)
    ]
    link = '<link rel="https://api.w.org/" href="https://site.test/wp-json/">'
    body = page(cards(), link).replace(
        "<title>", f"{link}<meta name=generator content='WordPress 6'><title>"
    )
    more: dict[str, Route] = {
        "https://site.test/wp-json/wp/v2/posts?per_page=100": (200, JSON, json.dumps(posts)),
        "https://site.test/wp-json/wp/v2/posts?per_page=10": (200, JSON, json.dumps(posts)),
    }
    report = plan(body, more)
    assert all(c.matches_page is False for c in report.feeds.candidates if c.status == "ok")
    assert report.plan.recommended == "html"


# -- robots.txt ----------------------------------------------------------------------------


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_a_byte_order_mark_does_not_hide_the_rules(encoding: str) -> None:
    rules = "User-agent: *\nDisallow: /\n".encode(encoding)
    report = plan(page(cards()), robots=rules)
    assert report.plan.verdict == "not_a_fit"
    assert [entry.purpose for entry in report.requests] == ["robots"]


def test_a_web_page_sent_as_text_is_no_robots_txt() -> None:
    report = plan(page(cards()), robots="<!DOCTYPE html><html><body>Not here</body></html>")
    assert not report.robots.found
    assert report.plan.verdict == "good"


def test_a_request_rate_is_kept_like_a_crawl_delay() -> None:
    waits: list[float] = []
    routes: dict[str, Route] = {
        "https://site.test/robots.txt": (200, TXT, "User-agent: *\nRequest-rate: 1/7s\n"),
        "https://site.test/lamps": (200, HTML, page(cards())),
    }
    report = analyze(
        "https://site.test/lamps", Options(), transport=transport(routes), sleep=waits.append
    )
    assert report.plan.rate.delay_seconds == 7
    assert waits
    assert max(waits) == pytest.approx(7, abs=0.2)


def test_a_request_rate_of_a_minute_stops_the_run() -> None:
    report = plan(page(cards()), robots="User-agent: *\nRequest-rate: 1/60s\n")
    assert report.stopped is not None
    assert report.stopped.reason == "crawl_delay"
    assert "request-rate 1/60s" in report.stopped.detail


# -- who gets another page -----------------------------------------------------------------


def test_another_page_for_phones_or_countries_is_said() -> None:
    risks = " ".join(
        plan(page(cards()), headers={"vary": "User-Agent, Accept-Language"}).plan.risks
    )
    assert "phones" in risks
    assert "country" in risks


# -- the page's own API --------------------------------------------------------------------


def test_the_api_a_script_asks_is_named_and_not_requested() -> None:
    script = '<script>fetch("/api/lamps?page=1").then(draw)</script>'
    report = plan(page('<div id="product-list"></div>', script))
    assert report.listing.api == "https://site.test/api/lamps?page=1"
    assert "https://site.test/api/lamps?page=1" in " ".join(method(report).notes)
    assert not any("/api/" in entry.url for entry in report.requests)


def test_a_json_address_says_how_much_it_holds() -> None:
    rows = [{"title": f"Lamp {i}", "price": i} for i in range(20)]
    routes: dict[str, Route] = {
        "https://site.test/robots.txt": (200, TXT, "User-agent: *\n"),
        "https://site.test/lamps": (200, JSON, json.dumps({"items": rows, "total": 90})),
    }
    report = analyze(
        "https://site.test/lamps", Options(), transport=transport(routes), sleep=lambda _: None
    )
    assert "20 of 90 records" in " ".join(method(report).notes)
    assert method(report).est_requests == 5
