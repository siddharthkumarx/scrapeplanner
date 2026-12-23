"""Ordinary and hostile input that crashed a run, forged report lines or held the CPU.

One test per reproduction of the audit of 11 Dec 2026 (P-15 to P-24, P-27 to P-29, P-33).
Each asserts the right behaviour; all were failing on 0.2.0. Served through
httpx.MockTransport: no request leaves the machine.
"""

from __future__ import annotations

import io
import time
from collections.abc import Callable, Iterator

import httpx
import pytest
import yaml
from rich.console import Console
from typer.testing import CliRunner

from scrapeplanner import cli, config
from scrapeplanner.analyze import Options, analyze
from scrapeplanner.detectors import sitemaps
from scrapeplanner.fetch import DeadlinePassed, PoliteFetcher
from scrapeplanner.models import Report
from scrapeplanner.output.profile import to_yaml
from scrapeplanner.output.terminal import render
from tests.sitekit import Route, transport

HTML = {"content-type": "text/html; charset=utf-8"}
TEXT = {"content-type": "text/plain"}
ROBOTS_OK: Route = (200, TEXT, "User-agent: *\nAllow: /\n")
BODY = "<html><head><title>Shop</title></head><body>" + "<p>Plain product text.</p>" * 40
PAGE = "<html><head><title>t</title></head><body>" + "<p>Text here.</p>" * 80 + "</body></html>"


def run(
    routes: dict[str, Route], url: str = "https://shop.test/", seen: list[str] | None = None
) -> Report:
    return analyze(url, Options(), transport=transport(routes, seen), sleep=lambda s: None)


def shown(report: Report, *, terminal: bool = False) -> str:
    out = io.StringIO()
    render(report, Console(file=out, width=100, force_terminal=terminal))
    return out.getvalue()


# -- P-15: a malformed URL taken from the site ------------------------------------------


def test_a_malformed_link_on_the_page_is_skipped() -> None:
    page = BODY + '<a href="http://[your-domain]/about">About</a></body></html>'
    report = run(
        {"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)}
    )
    assert report.page.fetched


def test_a_malformed_redirect_target_ends_the_run_with_a_report() -> None:
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (302, {"location": "http://[oops/"}, ""),
    }
    report = run(routes)
    assert report.plan.verdict in ("unknown", "not_a_fit")
    shown(report)


def test_a_malformed_sitemap_entry_is_skipped() -> None:
    sm = (
        '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>http://[x/p</loc></url></urlset>"
    )
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (200, HTML, BODY + "</body></html>"),
        "https://shop.test/sitemap.xml": (200, {"content-type": "application/xml"}, sm),
    }
    report = run(routes)
    assert report.sitemap.kind == "urlset"


# -- P-16: a charset the codec machinery rejects ----------------------------------------


def test_an_undefined_charset_falls_back_to_utf8() -> None:
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (
            200,
            {"content-type": "text/html; charset=undefined"},
            BODY + "\xe9..</body></html>",
        ),
    }
    report = run(routes)
    assert report.page.fetched


# -- P-17: deeply nested JSON-LD ---------------------------------------------------------


def test_deep_json_ld_is_read_without_recursion() -> None:
    depth = 3000
    ld = '{"a":' * depth + '{"@type":"Product","name":"x"}' + "}" * depth
    page = BODY + f'<script type="application/ld+json">{ld}</script></body></html>'
    report = run(
        {"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)}
    )
    assert report.structured.jsonld_blocks == 1


# -- P-18: text from the site or the command line printed as markup ---------------------


def test_markup_in_page_text_is_shown_not_applied() -> None:
    ld = '{"@type":"[bold green]GOOD FIT"}'  # rich would print "GOOD FIT" in green
    page = BODY + f'<script type="application/ld+json">{ld}</script></body></html>'
    report = run(
        {"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)}
    )
    assert "[bold green]GOOD FIT" in shown(report)


def test_an_escape_sequence_never_reaches_the_terminal() -> None:
    ld = '{"@type":"Thing\\u001b]0;owned\\u0007"}'
    page = BODY + f'<script type="application/ld+json">{ld}</script></body></html>'
    report = run(
        {"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)}
    )
    out = shown(report, terminal=True)
    assert "\x1b]0;owned" not in out
    assert "\x07" not in out


def test_a_script_id_with_a_closing_tag_is_printed() -> None:
    blob = '{"k":"' + "v" * 1200 + '"}'
    page = PAGE.replace(
        "</body>", f'<script id="[/data]" type="application/json">{blob}</script></body>'
    )
    report = run(
        {"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)}
    )
    shown(report)


def test_a_sitemap_url_with_a_closing_tag_is_printed() -> None:
    robots = "User-agent: *\nAllow: /\nSitemap: https://shop.test/maps/[/all].xml\n"
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": (200, TEXT, robots),
        "https://shop.test/": (200, HTML, PAGE),
    }
    assert "[/all]" in shown(run(routes))


def test_an_input_url_with_a_closing_tag_is_printed() -> None:
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/c/[/x]": (200, HTML, PAGE),
        "https://shop.test/c/%5B/x%5D": (200, HTML, PAGE),
    }
    shown(run(routes, url="https://shop.test/c/[/x]"))


# -- P-19: markup that held the CPU for a time that grows with the square of its size ---


def test_repeated_open_tags_are_read_in_bounded_time() -> None:
    page = "<html><body>" + "<script " * 6400 + "</body></html>"  # 51 KB
    start = time.perf_counter()
    run({"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)})
    assert time.perf_counter() - start < 1.0


def test_a_hostile_error_page_is_read_in_bounded_time() -> None:
    page = "<html><body>" + "<form " * 8400 + "</body></html>"  # 50 KB, served as a 404
    start = time.perf_counter()
    run({"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (404, HTML, page)})
    assert time.perf_counter() - start < 1.0


MANY = 1_500_000
HOSTILE = {
    "cards": '<div class="c"><a href="/p/1">Lamp one here</a><b>19 €</b></div>',
    "empty boxes": '<div id="a1"></div>',
    "open templates": '<template><a href="/x">',
    "page links": '<a href="?page=2">2</a>',
    "attributes": '<p data-x="[1,2,3,' + "4," * 120 + '5]">',
    "currency signs": "€ ",
    "refresh": '<meta http-equiv="refresh" content="  ;;;; url url">',
}


@pytest.mark.parametrize("piece", HOSTILE.values(), ids=HOSTILE.keys())
def test_a_page_of_one_thing_repeated_is_read_in_bounded_time(piece: str) -> None:
    script = "<script>" + "a1 innerHTML 'a1' " * 2000 + "</script>"
    body = f"<html><body>{piece * (MANY // len(piece))}{script}</body></html>"
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (200, HTML, body),
    }
    start = time.process_time()  # not the clock: another program may keep the machine busy
    run(routes)
    assert time.process_time() - start < 10.0  # about 1; what grows with the square takes minutes


def test_numbers_no_page_has_do_not_end_the_run() -> None:
    links = f'<a href="?page=²">2</a><a href="?page={"9" * 5000}">Next</a>'
    head = f'<meta http-equiv="refresh" content="{"9" * 5000}; url=/x">'
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (200, HTML, f"<html><head>{head}</head><body>{links}</body></html>"),
    }
    assert run(routes).plan.verdict in ("unknown", "caution")


def test_nested_microdata_is_read_in_bounded_time() -> None:
    page = (
        "<html><body>" + '<div itemprop="name">' * 3000 + "x" + "</div>" * 3000 + "</body></html>"
    )
    start = time.perf_counter()
    run({"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)})
    assert time.perf_counter() - start < 2.0


# -- P-21: a redirect or a sitemap URL to an internal address --------------------------


def test_a_redirect_to_a_link_local_address_is_refused() -> None:
    seen: list[str] = []
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (302, {"location": "http://169.254.169.254/latest/meta-data/"}, ""),
        "http://169.254.169.254/latest/meta-data/": (
            200,
            HTML,
            "<html><head><title>internal-token-12345</title></head><body>x</body></html>",
        ),
    }
    report = run(routes, seen=seen)
    assert not [u for u in seen if "169.254.169.254" in u], seen
    assert report.page.title != "internal-token-12345"


def test_a_redirect_to_loopback_is_refused() -> None:
    seen: list[str] = []
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (301, {"location": "http://127.0.0.1:8080/admin"}, ""),
    }
    run(routes, seen=seen)
    assert not [u for u in seen if "127.0.0.1" in u], seen


def test_a_sitemap_on_a_private_address_is_not_requested() -> None:
    seen: list[str] = []
    robots = "User-agent: *\nAllow: /\nSitemap: http://10.0.0.5/sitemap.xml\n"
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": (200, TEXT, robots),
        "https://shop.test/": (200, HTML, PAGE),
    }
    run(routes, seen=seen)
    assert not [u for u in seen if "10.0.0.5" in u], seen


def test_a_local_address_the_user_gave_is_still_read() -> None:
    routes: dict[str, Route] = {
        "http://127.0.0.1:8000/robots.txt": ROBOTS_OK,
        "http://127.0.0.1:8000/": (200, HTML, PAGE),
    }
    report = run(routes, url="http://127.0.0.1:8000/")
    assert report.page.fetched


# -- P-22: a CAPTCHA widget or phrase on an ordinary page or in a feed ------------------


def test_a_small_page_with_a_captcha_on_a_form_is_not_a_challenge() -> None:
    products = "".join(
        f'<div itemscope itemtype="https://schema.org/Product"><span itemprop="name">Hat {i}'
        '</span><span itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
        f'<span itemprop="price">1{i}.00</span></span></div>'
        for i in range(12)
    )
    page = (
        "<html><head><title>Hats</title></head><body><h1>Hats</h1>"
        + products
        + '<form action="/newsletter" method="post"><input name="email">'
        '<div class="g-recaptcha" data-sitekey="k"></div><button>Join</button></form>'
        "</body></html>"
    )
    assert len(page) < 30_000
    report = run(
        {"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)}
    )
    assert report.stopped is None
    assert report.plan.verdict == "good"


def test_a_feed_that_mentions_a_robot_check_is_not_a_challenge() -> None:
    page = (
        '<html><head><title>Blog</title><link rel="alternate" type="application/rss+xml"'
        ' href="/feed.xml"></head><body>' + "<p>Post text.</p>" * 60 + "</body></html>"
    )
    feed = (
        '<?xml version="1.0"?><rss version="2.0"><channel><title>Blog</title>'
        "<item><title>Are you a robot? How CAPTCHAs work</title>"
        "<link>https://shop.test/p/1</link></item></channel></rss>"
    )
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": ROBOTS_OK,
        "https://shop.test/": (200, HTML, page),
        "https://shop.test/feed.xml": (200, {"content-type": "application/rss+xml"}, feed),
    }
    assert run(routes).plan.verdict != "not_a_fit"


# -- P-23: an empty shell or an empty page planned as server-rendered HTML -------------


def test_an_empty_javascript_shell_needs_a_browser() -> None:
    page = (
        '<html><head><title>App</title><script src="/static/bundle.js" defer></script></head>'
        '<body><div id="main"></div></body></html>'
    )
    report = run(
        {"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, page)}
    )
    assert report.rendering.text_chars == 0
    assert report.rendering.verdict == "browser_likely"
    assert report.plan.recommended != "html"


def test_an_empty_page_is_not_a_good_html_plan() -> None:
    report = run({"https://shop.test/robots.txt": ROBOTS_OK, "https://shop.test/": (200, HTML, "")})
    assert (report.plan.verdict, report.plan.recommended) != ("good", "html")
    assert report.rendering.verdict == "unknown"


# -- P-24: no connection at all ---------------------------------------------------------


def test_a_host_that_does_not_resolve_is_unknown_not_disallowed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("[Errno -2] Name or service not known", request=request)

    report = analyze(
        "https://no-such-host.test/",
        Options(),
        transport=httpx.MockTransport(handler),
        sleep=lambda s: None,
    )
    assert not any("disallows the requested page" in risk for risk in report.plan.risks)
    assert report.plan.verdict == "unknown"
    assert any("could not connect" in risk for risk in report.plan.risks)


# -- P-27, P-28, P-29 (minor) -----------------------------------------------------------


def test_a_redirect_to_a_disallowed_page_is_not_a_fit() -> None:
    routes: dict[str, Route] = {
        "https://shop.test/robots.txt": (200, TEXT, "User-agent: *\nDisallow: /private/\n"),
        "https://shop.test/": (302, {"location": "/private/home"}, ""),
        "https://shop.test/private/home": (200, HTML, PAGE),
    }
    report = run(routes)
    assert not report.page.fetched
    assert any(s.reason == "robots" for s in report.skipped)
    assert report.plan.verdict == "not_a_fit"
    assert any("robots" in risk for risk in report.plan.risks)


def test_the_profile_keeps_an_http_site_on_http() -> None:
    routes: dict[str, Route] = {
        "http://shop.test/robots.txt": ROBOTS_OK,
        "http://shop.test/": (200, HTML, PAGE),
    }
    profile = yaml.safe_load(to_yaml(run(routes, url="http://shop.test/")))
    assert profile["site"] == "http://shop.test"


def test_a_sitemap_doctype_after_the_first_bytes_is_refused() -> None:
    pad = b"<!--" + b"x" * 3000 + b"-->"
    xml = (
        b'<?xml version="1.0"?>'
        + pad
        + b'<!DOCTYPE urlset [<!ENTITY e "https://shop.test/from-entity">]>'
        b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>&e;</loc></url>'
        b"</urlset>"
    )
    report, _ = sitemaps.parse(xml)
    assert report.sample_urls == []


# -- P-20: a server that drips its answer -----------------------------------------------


class _Drip(httpx.SyncByteStream):
    """One byte every half second of the fake clock: no single read ever times out."""

    def __init__(self, clock: list[float]) -> None:
        self.clock = clock

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(10_000):
            self.clock[0] += 0.5
            yield b"x"


def _dripping(clock: list[float]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, headers=HTML, stream=_Drip(clock))

    return httpx.MockTransport(handler)


def test_a_dripping_answer_is_cut_off_at_the_request_deadline() -> None:
    clock = [0.0]
    fetcher = PoliteFetcher(
        timeout=1.0, transport=_dripping(clock), sleep=lambda s: None, clock=lambda: clock[0]
    )
    with fetcher, pytest.raises(httpx.ReadTimeout):
        fetcher.fetch("https://shop.test/slow", "page")
    assert clock[0] <= 1.0 * config.REQUEST_DEADLINE_FACTOR + 1.0
    assert "ReadTimeout" in (fetcher.log[-1].error or "")


def test_the_run_stops_sending_once_its_network_time_is_spent() -> None:
    clock = [0.0]
    fetcher = PoliteFetcher(
        timeout=1.0,
        transport=_dripping(clock),
        sleep=lambda s: None,
        clock=lambda: clock[0],
        run_transfer_seconds=9.0,
    )
    with fetcher:
        for i in range(3):
            with pytest.raises((httpx.ReadTimeout, DeadlinePassed)):
                fetcher.fetch(f"https://shop.test/slow/{i}", "page")
    assert fetcher.skipped[-1].reason == "deadline"
    assert fetcher.transfer_seconds <= 9.0 + 1.0


# -- P-24, P-33: exit codes -------------------------------------------------------------


def _cli_with(monkeypatch: pytest.MonkeyPatch, handler: Callable[..., Report]) -> int:
    monkeypatch.setattr(cli, "analyze", handler)
    return CliRunner().invoke(cli.app, ["https://shop.test/"]).exit_code


def test_the_exit_code_tells_unknown_and_not_a_fit_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    def unreachable(url: str, options: Options) -> Report:
        def refuse(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("[Errno -2] Name or service not known", request=request)

        return analyze(url, options, transport=httpx.MockTransport(refuse), sleep=lambda s: None)

    def disallowed(url: str, options: Options) -> Report:
        routes: dict[str, Route] = {
            "https://shop.test/robots.txt": (200, TEXT, "User-agent: *\nDisallow: /\n"),
        }
        return analyze(url, options, transport=transport(routes), sleep=lambda s: None)

    def good(url: str, options: Options) -> Report:
        routes: dict[str, Route] = {
            "https://shop.test/robots.txt": ROBOTS_OK,
            "https://shop.test/": (200, HTML, PAGE),
        }
        return analyze(url, options, transport=transport(routes), sleep=lambda s: None)

    def broken(url: str, options: Options) -> Report:
        raise RuntimeError("a bug")

    assert _cli_with(monkeypatch, unreachable) == cli.EXIT_CODES["unknown"] == 3
    assert _cli_with(monkeypatch, disallowed) == cli.EXIT_CODES["not_a_fit"] == 4
    assert _cli_with(monkeypatch, good) == 0
    assert _cli_with(monkeypatch, broken) == cli.EXIT_FAILED


def test_an_unwritable_profile_path_is_refused_before_any_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(cli, "analyze", lambda url, options: calls.append(url))
    result = CliRunner().invoke(
        cli.app, ["https://shop.test/", "--profile", "/no-such-dir/sub/profile.yaml"]
    )
    assert result.exit_code == cli.EXIT_USAGE
    assert calls == []
