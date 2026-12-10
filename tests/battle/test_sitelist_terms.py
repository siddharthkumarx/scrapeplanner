"""The site list rules and the robots.txt / Terms check (offline, MockTransport)."""

from __future__ import annotations

from collections import Counter

import httpx
import pytest

from battle import net, sitelist, terms, termscheck, vault
from battle.sitelist import Site

BAN = (
    "<html><body><main><h1>Terms of Service</h1><p>Welcome to our store. These terms apply"
    " to every visit and every order you place with us, so please read them with care.</p>"
    "<p>You agree not to:</p><ul><li>use any robot, spider, scraper or other automated"
    " means to access the site;</li><li>copy the site.</li></ul></main></body></html>"
)
NO_BAN = (
    "<html><body><main><h1>Terms</h1><p>These terms apply to orders placed on this site."
    " Prices are shown in US dollars and include the taxes that apply where you live, and"
    " shipping is charged at checkout. We may change these terms; the date at the top of"
    " this page says when they last changed.</p></main></body></html>"
)


def _site(**kw: object) -> Site:
    data: dict[str, object] = {
        "id": "shop-x",
        "url": "https://shop.test/",
        "host": "shop.test",
        "tier": 2,
        "category": "store",
        "source": "test",
    }
    data.update(kw)
    return Site.model_validate(data)


def test_the_vault_list_holds_the_rules() -> None:
    if vault.root() is None:
        pytest.skip("the site list is private: set BATTLE_VAULT to check it")
    sites = sitelist.load()
    counts = Counter(s.tier for s in sites)
    assert set(counts) == set(sitelist.TIERS)
    assert all(n >= sitelist.MIN_PER_TIER for n in counts.values()), counts
    assert len(sites) == sitelist.SITE_COUNT
    for site in sites:
        assert not sitelist.denied(site.host), "a host on the never-list"
        if site.tier == 1:
            assert site.host in sitelist.PRACTICE_HOSTS, "tier 1 is practice sites only"


@pytest.mark.parametrize(
    "host", ["www.amazon.com", "shop.youtube.com", "www.reddit.com", "www.ebay.co.uk"]
)
def test_never_list(host: str) -> None:
    with pytest.raises(ValueError, match="never-list"):
        _site(url=f"https://{host}/", host=host)


@pytest.mark.parametrize(
    "path", ["/account/login", "/cart", "/checkout/", "/search?q=shoes", "/my-account/"]
)
def test_private_pages_are_refused(path: str) -> None:
    with pytest.raises(ValueError, match="login, cart"):
        _site(url="https://shop.test" + path)


def test_skip_reasons() -> None:
    assert sitelist.skip_reason(_site()) is None
    ban = {"result": "ban", "checked_on": "2026-12-09", "source": "t"}
    assert sitelist.skip_reason(_site(terms=ban)) == "terms"
    dis = {"result": "disallowed", "checked_on": "2026-12-09", "source": "t"}
    assert sitelist.skip_reason(_site(robots=dis)) == "robots"


def test_registrable_domain() -> None:
    assert sitelist.registrable("www.shop.co.uk") == "shop.co.uk"
    assert sitelist.registrable("a.b.example.org") == "example.org"


def test_terms_classifier_fails_closed() -> None:
    assert terms.classify(BAN).terms == "ban"
    assert terms.classify(NO_BAN).terms == "no_ban"
    assert terms.classify("<p>short</p>").terms == "none_found"


def _transport(pages: dict[str, tuple[int, str]]) -> httpx.MockTransport:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["user-agent"].startswith("scrapeplanner-battle/")
        seen.append(str(request.url))
        status, body = pages.get(str(request.url), (404, "not found"))
        return httpx.Response(status, text=body, headers={"content-type": "text/html"})

    transport = httpx.MockTransport(handler)
    transport.seen = seen  # type: ignore[attr-defined]
    return transport


def _gate() -> net.HostGate:
    return net.HostGate(sleep=lambda _s: None)


def test_check_host_finds_the_terms_link_and_reads_a_ban() -> None:
    pages = {
        "https://shop.test/robots.txt": (200, "User-agent: *\nDisallow: /admin\n"),
        "https://shop.test/": (200, '<a href="/pages/terms-of-service">Terms of Service</a>'),
        "https://shop.test/pages/terms-of-service": (200, BAN),
    }
    t = _transport(pages)
    out = termscheck.check_host("shop.test", [_site()], _gate(), net.HostState(), t)
    assert out["urls"] == {"https://shop.test/": "allowed"}
    assert out["terms"]["result"] == "ban"
    assert out["requests"] == 3


def test_check_host_stops_at_a_block() -> None:
    pages = {
        "https://shop.test/robots.txt": (200, ""),
        "https://shop.test/": (403, "<title>Just a moment...</title>"),
    }
    t = _transport(pages)
    out = termscheck.check_host("shop.test", [_site()], _gate(), net.HostState(), t)
    assert out["terms"]["result"] == "unreadable"
    assert len(t.seen) == 2  # type: ignore[attr-defined]


def test_check_host_respects_robots() -> None:
    pages = {"https://shop.test/robots.txt": (200, "User-agent: *\nDisallow: /\n")}
    t = _transport(pages)
    out = termscheck.check_host("shop.test", [_site()], _gate(), net.HostState(), t)
    assert out["urls"]["https://shop.test/"] == "disallowed"
    assert t.seen == ["https://shop.test/robots.txt"]  # type: ignore[attr-defined]


def test_terms_read_elsewhere_are_kept() -> None:
    pages = {"https://shop.test/robots.txt": (200, "")}
    rec = {"result": "no_ban", "checked_on": "2026-11-28", "source": "another record"}
    out = termscheck.check_host(
        "shop.test", [_site(terms=rec)], _gate(), net.HostState(), _transport(pages)
    )
    assert out["terms"] is None
    payload: dict[str, object] = {"checked_on": "2026-12-09", "hosts": [out]}
    [site] = sitelist.apply_checks([_site(terms=rec)], payload)
    assert site.terms is not None
    assert site.terms.source == "another record"
    assert site.robots is not None
    assert site.robots.result == "allowed"


def test_gate_keeps_two_seconds_per_host() -> None:
    now = [0.0]
    slept: list[float] = []

    def sleep(s: float) -> None:
        slept.append(s)
        now[0] += s

    gate = net.HostGate(clock=lambda: now[0], sleep=sleep)
    gate.wait("a.test")
    gate.wait("b.test")
    gate.wait("a.test")
    assert slept == [2.0]


def test_a_stopped_host_gets_no_request() -> None:
    hosts = net.HostState()
    hosts.stop("api.test", "HTTP 401")
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(str(request.url))
        return httpx.Response(200)

    transport = net.UserAgentTransport(httpx.MockTransport(handler), _gate(), hosts)
    with httpx.Client(transport=transport) as client:
        with pytest.raises(httpx.ConnectError):
            client.get("https://api.test/robots.txt")
        assert client.get("https://page.test/").status_code == 200
    assert sent == ["https://page.test/"]
