"""Rules learned from the battle (docs/battle.md, "First runs"). Each case is rebuilt from
the features a battle run recorded (status codes, header names, counts, which signals
fired), never from a third-party page body: the pages here are written for the test."""

from __future__ import annotations

import json

from tests.sitekit import Route
from tests.unit.test_analyze_plan import BODY_TEXT, HTML, JSON, TXT, run


def _robots(host: str) -> dict[str, Route]:
    return {f"https://{host}/robots.txt": (200, TXT, "User-agent: *\nDisallow:\n")}


def test_a_board_url_that_redirects_to_a_careers_page_keeps_its_board_api() -> None:
    """Feature pattern: page request 302 from job-boards.greenhouse.io/<token> to the
    company's own careers page (a site builder's page); the jobs are drawn by script."""
    jobs = {
        "jobs": [{"title": f"Engineer {i}", "absolute_url": f"https://x/{i}"} for i in range(7)]
    }
    routes: dict[str, Route] = {
        **_robots("job-boards.greenhouse.io"),
        **_robots("careers.acme.test"),
        **_robots("boards-api.greenhouse.io"),
        "https://job-boards.greenhouse.io/acme": (
            302,
            {"location": "https://careers.acme.test/jobs"},
            "",
        ),
        "https://careers.acme.test/jobs": (
            200,
            HTML,
            f'<html data-wf-site="1"><body>{BODY_TEXT}</body></html>',
        ),
        "https://boards-api.greenhouse.io/v1/boards/acme/jobs": (200, JSON, json.dumps(jobs)),
    }
    report = run(routes, "https://job-boards.greenhouse.io/acme")
    assert report.platform.name == "greenhouse"
    assert "page on boards.greenhouse.io (the requested URL)" in report.platform.evidence
    assert "webflow" in report.platform.frameworks
    assert report.plan.recommended == "feed_api"
    feed = next(m for m in report.plan.methods if m.name == "feed_api")
    assert feed.est_requests == 1


def test_a_feed_that_answers_with_no_records_is_not_the_plan() -> None:
    """Feature pattern: a WordPress posts API (or products.json) that answered 200 with an
    empty list, on a page whose records are in its HTML."""
    page = (
        '<html><head><link rel="https://api.w.org/" href="/wp-json/"></head><body>'
        f"{BODY_TEXT}</body></html>"
    )
    routes: dict[str, Route] = {
        **_robots("shop.test"),
        "https://shop.test/": (200, HTML, page),
        "https://shop.test/wp-json/wp/v2/posts?per_page=1": (200, JSON, "[]"),
    }
    report = run(routes)
    feed = next(m for m in report.plan.methods if m.name == "feed_api")
    assert not feed.usable
    assert feed.summary == "a public feed answered, with no records"
    assert report.plan.recommended == "html"


def test_an_empty_job_board_is_still_the_whole_truth() -> None:
    routes: dict[str, Route] = {
        **_robots("jobs.lever.co"),
        **_robots("api.lever.co"),
        "https://jobs.lever.co/acme": (200, HTML, f"<html><body>{BODY_TEXT}</body></html>"),
        "https://api.lever.co/v0/postings/acme?mode=json&limit=100": (200, JSON, "[]"),
    }
    report = run(routes, "https://jobs.lever.co/acme")
    assert report.plan.recommended == "feed_api"


def test_a_product_page_records_the_product_not_its_reviews() -> None:
    """Feature pattern: structured items Review x5 and Product x1 (json-ld) on one page."""
    reviews = [{"@type": "Review", "reviewBody": "ok"} for _ in range(5)]
    product = {"@type": "Product", "name": "Kettle", "offers": {"price": "30.00"}}
    ld = json.dumps({"@graph": [product, *reviews]})
    page = (
        f'<html><head><script type="application/ld+json">{ld}</script></head>'
        f"<body>{BODY_TEXT}</body></html>"
    )
    routes: dict[str, Route] = {**_robots("shop.test"), "https://shop.test/p/1": (200, HTML, page)}
    report = run(routes, "https://shop.test/p/1")
    method = next(m for m in report.plan.methods if m.name == "structured_data")
    assert method.summary.startswith("Product in json-ld")
    assert "offers.price" in method.fields


def test_a_page_that_answered_404_gets_no_plan() -> None:
    """Feature pattern: page status 404 with a small HTML body, no vendor signal."""
    routes: dict[str, Route] = {
        **_robots("shop.test"),
        "https://shop.test/gone": (404, HTML, "<html><body>Not found</body></html>"),
    }
    report = run(routes, "https://shop.test/gone")
    assert report.plan.verdict == "unknown"
    assert report.plan.recommended is None
    browser = next(m for m in report.plan.methods if m.name == "browser")
    assert browser.summary == "page not served (HTTP 404)"
    assert any("HTTP 404" in risk for risk in report.plan.risks)


def test_state_in_a_window_global_needs_no_browser() -> None:
    """Feature pattern: an app page with no visible text, a <noscript> asking for JavaScript,
    and every record in a JSON literal assigned to a window global."""
    jobs = [
        {"title": f"Engineer {i}", "id": f"job-{i}", "team": "Platform" * 20} for i in range(40)
    ]
    state = json.dumps({"organization": {"name": "Acme"}, "jobBoard": {"jobPostings": jobs}})
    page = (
        "<html><body><noscript>You need to enable JavaScript to run this app.</noscript>"
        f'<div id="root"></div><script>window.__appData = {state};</script></body></html>'
    )
    routes: dict[str, Route] = {
        **_robots("board.test"),
        "https://board.test/acme": (200, HTML, page),
    }
    report = run(routes, "https://board.test/acme")
    assert report.embedded.blobs[0].locator == "window.__appData"
    assert report.rendering.verdict == "embedded_json"
    assert report.plan.recommended == "embedded_json"


def test_a_socrata_portal_gets_its_catalog_api() -> None:
    """Feature pattern: platform socrata from the x-socrata-requestid header; the catalog
    page's list drawn by script (little text in the raw HTML)."""
    catalog = {
        "results": [{"resource": {"name": "Permits", "id": "abcd-1234"}, "permalink": "x"}],
        "resultSetSize": 2450,
    }
    routes: dict[str, Route] = {
        **_robots("data.city.test"),
        "https://data.city.test/browse": (
            200,
            {**HTML, "x-socrata-requestid": "1"},
            f"<html><body>{BODY_TEXT}</body></html>",
        ),
        "https://data.city.test/api/catalog/v1?only=datasets&limit=1": (
            200,
            JSON,
            json.dumps(catalog),
        ),
    }
    report = run(routes, "https://data.city.test/browse")
    assert report.platform.name == "socrata"
    assert report.plan.recommended == "feed_api"
    feed = next(m for m in report.plan.methods if m.name == "feed_api")
    assert feed.summary == "Socrata catalog API: dataset metadata and links"
    assert feed.est_requests == 10  # 1,000 of 2,450 datasets at 100 a page


def test_vendor_signals_learned_from_the_battle() -> None:
    from scrapeplanner.detectors import antibot

    netstorage = antibot.detect(200, {"server": "AkamaiNetStorage"}, [], "<html></html>")
    assert [(h.vendor, h.bot_management) for h in netstorage] == [("akamai", False)]
    cache = antibot.detect(200, {"akamai-cache-status": "Hit from child"}, [], "")
    assert cache[0].vendor == "akamai"
    assert not cache[0].bot_management
    human = antibot.detect(200, {}, [], 'x<script>var _pxAppId = "PXabc";</script>' * 2000)
    assert human[0].vendor == "human"
    assert human[0].status == "present"
    sdk = '<script src="https://abc.edge.sdk.awswaf.com/abc/challenge.js"></script>'
    waf = antibot.detect(200, {}, [], sdk + "<p>words</p>" * 4000)
    assert [(h.vendor, h.status, h.bot_management) for h in waf] == [("aws_waf", "present", True)]


def test_react_router_framework_mode_is_remix() -> None:
    from scrapeplanner.detectors import platform
    from scrapeplanner.html import HtmlDoc

    page = "<script>window.__reactRouterContext = {};</script>"
    report = platform.detect({}, [], HtmlDoc(page, "https://app.test/"))
    assert report.name == "remix"
