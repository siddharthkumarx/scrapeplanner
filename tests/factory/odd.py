"""Odd addresses: one page each, of a shape the matrix does not have. Each kind is built in
three languages, and says its right plan next to it, in the terms of ``truth.py``."""

from __future__ import annotations

import gzip
import json
import zlib
from collections.abc import Callable
from html import escape
from typing import Any

from tests.factory.pages import HTML, Answer, Site
from tests.factory.spec import DIMENSIONS, Spec
from tests.factory.truth import ITEMS, Truth

Pages = dict[str, Answer]
Builder = Callable[[Site], tuple[Pages, Truth]]
KINDS: dict[str, Builder] = {}
PAGE = "/things"
PAGE_METHODS = ("structured_data", "embedded_json", "html", "browser")
OPEN = Answer(200, "text/plain", b"User-agent: *\nDisallow: /basket\n")


def odd(builder: Builder) -> Builder:
    KINDS[builder.__name__] = builder
    return builder


def right(page: str = "records", **more: Any) -> Truth:
    base: Truth = {"page": page, "delay": 1.0, "rules": True, "vendor": "", "managed": False}
    base |= {"platform": "", "not_platform": ""}
    if page == "records":
        listing: Truth = {"more": "none", "way_shown": True, "by_sitemap": False, "shown": True}
        base |= {"verdicts": ["good"], "sitemap": {"state": "none"}, **listing}
    elif page == "forbidden":
        base["verdicts"] = ["not_a_fit"]
    elif page in ("refusal", "consent", "login", "gate", "age", "queue", "password"):
        base["verdicts"] = ["unknown", "not_a_fit"]
    else:
        base["verdicts"] = ["unknown"]
    return base | more


def by_listing(works: list[str], size: int, total: int = 0, **more: Any) -> Truth:
    """A listing of ``size`` records on the page."""
    total = total or size
    counts = (-(-min(ITEMS, total) // size), -(-ITEMS // size))
    browser = works[0] == "browser"
    return right(
        works=works,
        per_page=size,
        requests=dict.fromkeys(PAGE_METHODS, counts),
        verdicts=["caution"] if browser else ["good"],
        **more,
    )


def one_record(works: list[str], **more: Any) -> Truth:
    base: Truth = {
        "works": works,
        "per_page": 1,
        "requests": dict.fromkeys(PAGE_METHODS, (ITEMS,)),
        "verdicts": ["caution"] if works[0] == "browser" else ["good"],
    }
    return right(**(base | more))


def frame(site: Site, inner: str, head: str = "") -> Answer:
    title = f"<h1>{escape(site.lang.title)}</h1>"
    return site.html(head, site.header() + title + inner + site.footer())


# -- not a web page -------------------------------------------------------


@odd
def pdf(site: Site) -> tuple[Pages, Truth]:
    body = b"%PDF-1.7\n1 0 obj<</Type/Catalog>>endobj\n" + bytes(range(256)) * 40
    return {PAGE: Answer(200, "application/pdf", body)}, right("file")


@odd
def download(site: Site) -> tuple[Pages, Truth]:
    body = b"PK\x03\x04" + bytes(5000)
    return {PAGE: Answer(200, "application/octet-stream", body)}, right("file")


@odd
def picture(site: Site) -> tuple[Pages, Truth]:
    return {PAGE: Answer(200, "image/png", b"\x89PNG\r\n\x1a\n" + bytes(900))}, right("file")


@odd
def json_records(site: Site) -> tuple[Pages, Truth]:
    rows = [site.as_json(r) for r in site.records()]
    size = len(rows)
    truth = right("feed", works=["feed_api"], verdicts=["good"], feed={"open": True, "seen": size})
    return {PAGE: site.json({"items": rows, "total": size})}, truth


@odd
def rss(site: Site) -> tuple[Pages, Truth]:
    rows = "".join(
        f"<item><title>{escape(r.name)}</title><link>http://site.example{r.url}</link></item>"
        for r in site.records()
    )
    text = f'<?xml version="1.0"?><rss version="2.0"><channel>{rows}</channel></rss>'
    size = len(site.records())
    truth = right("feed", works=["feed_api"], verdicts=["good"], feed={"open": True, "seen": size})
    return {PAGE: Answer(200, "application/rss+xml", text.encode())}, truth


@odd
def empty(site: Site) -> tuple[Pages, Truth]:
    return {PAGE: Answer(200, HTML, b"<html><head></head><body></body></html>")}, right("empty")


@odd
def gone(site: Site) -> tuple[Pages, Truth]:
    page = frame(site, f"<p>{escape(site.lang.missing)}</p>")
    page.status = 410 if site.spec["seed"] % 2 else 404
    return {PAGE: page}, right("error")


@odd
def broken_server(site: Site) -> tuple[Pages, Truth]:
    return {PAGE: site.html("", "<h1>500</h1>", 500)}, right("error")


@odd
def redirect_loop(site: Site) -> tuple[Pages, Truth]:
    there = Answer(302, HTML, b"", [("location", "/there")])
    return {PAGE: there, "/there": Answer(302, HTML, b"", [("location", PAGE)])}, right("error")


# -- walls ----------------------------------------------------------------


@odd
def age_gate(site: Site) -> tuple[Pages, Truth]:
    body = (
        f'<div class="gate"><h1>{escape(site.lang.age)}</h1><button name="yes">18+</button>'
        '<a href="/leave">✕</a></div>'
    )
    return {PAGE: site.html("", body)}, right("age")


@odd
def login_redirect(site: Site) -> tuple[Pages, Truth]:
    form = (
        f'<p>{escape(site.lang.login)}</p><form method="post"><input name="user">'
        '<input type="password" name="pass"><button>→</button></form>'
    )
    pages = {PAGE: Answer(302, HTML, b"", [("location", "/account/login?next=/things")])}
    return pages | {"/account/login": site.html("", form)}, right("login")


@odd
def login_401(site: Site) -> tuple[Pages, Truth]:
    page = site.html("", f"<p>{escape(site.lang.login)}</p>", 401)
    page.headers.append(("www-authenticate", 'Basic realm="x"'))
    return {PAGE: page}, right("login", verdicts=["not_a_fit"])


@odd
def captcha_page(site: Site) -> tuple[Pages, Truth]:
    body = (
        f'<p>{escape(site.lang.refused)}</p><form action="/check" method="post">'
        '<div class="g-recaptcha" data-sitekey="k"></div></form>'
        '<script src="/captcha/api.js"></script>'
    )
    return {PAGE: site.html("", body)}, right("refusal")


@odd
def store_password(site: Site) -> tuple[Pages, Truth]:
    """A shop that has not opened yet asks for its password; every address leads there."""
    form = (
        f'<h1>{escape(site.lang.title)}</h1><form method="post" action="/password">'
        '<input type="password" name="password"><button>→</button></form>'
    )
    pages = {PAGE: Answer(302, HTML, b"", [("location", "/password")])}
    return pages | {"/password": site.html(site.shop_head(), form)}, right("password")


# -- robots.txt -----------------------------------------------------------


def _list(site: Site) -> Answer:
    return frame(site, site.cards(site.records()))


@odd
def robots_forbidden(site: Site) -> tuple[Pages, Truth]:
    status = 403 if site.spec["seed"] % 2 else 401
    pages = {PAGE: _list(site), "/robots.txt": Answer(status, HTML, b"no")}
    return pages, right("forbidden", rules=False)


@odd
def robots_down(site: Site) -> tuple[Pages, Truth]:
    pages = {PAGE: _list(site), "/robots.txt": Answer(500, HTML, b"oops")}
    return pages, right("forbidden", rules=False)


@odd
def robots_moved(site: Site) -> tuple[Pages, Truth]:
    rules = Answer(200, "text/plain", b"User-agent: *\nDisallow: /things\n")
    moved = Answer(301, HTML, b"", [("location", "/files/robots.txt")])
    return {PAGE: _list(site), "/robots.txt": moved, "/files/robots.txt": rules}, right("forbidden")


@odd
def robots_two_groups(site: Site) -> tuple[Pages, Truth]:
    text = b"User-agent: a\nUser-agent: *\nDisallow: /things\n\nUser-agent: b\nDisallow:\n"
    return {PAGE: _list(site), "/robots.txt": Answer(200, "text/plain", text)}, right("forbidden")


@odd
def robots_star_twice(site: Site) -> tuple[Pages, Truth]:
    """Two groups for everyone count as one (RFC 9309, 2.2.1)."""
    text = b"User-agent: *\nDisallow: /basket\n\nUser-agent: *\nDisallow: /things\n"
    return {PAGE: _list(site), "/robots.txt": Answer(200, "text/plain", text)}, right("forbidden")


@odd
def robots_meta(site: Site) -> tuple[Pages, Truth]:
    """``noindex, nofollow`` speaks to search engines; the records can still be read."""
    page = frame(site, site.cards(site.records()), '<meta name="robots" content="noindex">')
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


# -- records that are not what they seem -----------------------------------


@odd
def one_featured(site: Site) -> tuple[Pages, Truth]:
    """JSON-LD of one featured record beside a list of others."""
    head = site.jsonld_tag([site.record(500)])
    page = frame(site, site.cards(site.records()), head)
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


@odd
def shop_card(site: Site) -> tuple[Pages, Truth]:
    """JSON-LD of the shop itself (its address), none of its records."""
    data = {"@context": "https://schema.org", "@type": "Store", "name": "x", "address": "y"}
    head = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    page = frame(site, site.cards(site.records()), head)
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


@odd
def questions(site: Site) -> tuple[Pages, Truth]:
    """A listing with its questions and answers marked up."""
    rows = [
        {"@type": "Question", "name": s, "acceptedAnswer": {"@type": "Answer", "text": s}}
        for s in site.lang.sentences
    ]
    data = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": rows}
    head = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    page = frame(site, site.cards(site.records()), head)
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


@odd
def also_bought(site: Site) -> tuple[Pages, Truth]:
    """The page of one record; its JSON-LD also has eight others."""
    rows = [site.record(n) for n in range(1, 10)]
    page = frame(site, site.record_page(rows[0]) + site.cards(rows[1:]), site.jsonld_tag(rows))
    return {PAGE: page}, one_record(["structured_data", "html", "browser"])


@odd
def variants(site: Site) -> tuple[Pages, Truth]:
    """One product in twelve sizes, each a Product of its own in the JSON-LD."""
    one = site.typed(site.record(1))
    many = [{**one, "sku": f"S1-{n}", "size": str(n)} for n in range(12)]
    data = {"@context": "https://schema.org", **one, "@type": "ProductGroup", "hasVariant": many}
    head = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    page = frame(site, site.record_page(site.record(1)), head)
    return {PAGE: page}, one_record(["structured_data", "html", "browser"])


@odd
def menu_state(site: Site) -> tuple[Pages, Truth]:
    """A large inline state that holds the menu; the records come by script."""
    rows = [{"title": f"{site.lang.nouns[i % 8]} {i}", "url": f"/g/{i}"} for i in range(160)]
    tag = '<script id="shell-data" type="application/json">' + json.dumps({"menu": rows})
    body = site.text(6) + '<div id="product-list" class="skeleton"></div>' + tag + "</script>"
    script = '<script src="/assets/page.js"></script>'
    pages = {PAGE: frame(site, body + script), "/assets/page.js": _drawn(site)}
    return pages, by_listing(["browser"], site.spec["per_page"])


def _drawn(site: Site) -> Answer:
    packed = Site({**site.spec, "data": "drawn", "root": "list"})
    return Answer(200, "text/javascript", packed.draw_js().encode())


@odd
def word_state(site: Site) -> tuple[Pages, Truth]:
    """A large inline state of the interface's own words; the records come by script."""
    words = {f"label{i}": site.lang.sentences[i % 5] for i in range(120)}
    tag = f"<script>window.__INITIAL_STATE__ = {json.dumps({'words': words})};</script>"
    script = '<script src="/assets/page.js"></script>'
    body = site.text(6) + '<ul id="product-list"></ul>' + tag + script
    pages = {PAGE: frame(site, body), "/assets/page.js": _drawn(site)}
    return pages, by_listing(["browser"], site.spec["per_page"])


@odd
def small_state(site: Site) -> tuple[Pages, Truth]:
    """Six records in a small inline state; the page draws them."""
    small = Site({**site.spec, "state": "json", "data": "state", "root": "list", "per_page": 6})
    records = [small.record(n) for n in range(1, 7)]
    script = f"<script>{small.draw_js()}</script>"
    body = '<ul id="product-list"></ul>' + small.state_tag(records) + script
    return {PAGE: frame(site, body)}, by_listing(["embedded_json", "browser"], 6)


@odd
def data_attribute(site: Site) -> tuple[Pages, Truth]:
    """The page's records as JSON in an attribute of its root element."""
    rows = [site.as_json(r) for r in site.records()]
    value = escape(json.dumps({"component": "List", "props": {"items": rows}}))
    script = (
        "<script>var e=document.querySelector('[data-page]');"
        "JSON.parse(e.dataset.page).props.items.forEach(function(r){var d="
        "document.createElement('p');d.textContent=r.title;e.appendChild(d)});</script>"
    )
    page = site.html("", f'<div id="app" data-page="{value}"></div>{script}')
    return {PAGE: page}, by_listing(["embedded_json", "browser"], site.spec["per_page"])


@odd
def empty_prices(site: Site) -> tuple[Pages, Truth]:
    """The names are in the page; every price is filled in by a script."""
    cards = "".join(
        f'<li><a href="{r.url}">{escape(r.name)}</a> <span class="price" data-id="{r.number}">'
        "</span></li>"
        for r in site.records()
    )
    prices = {str(r.number): r.price for r in site.records()}
    script = (
        f"var p={json.dumps(prices)};document.querySelectorAll('.price').forEach("
        "function(e){e.textContent=p[e.dataset.id]});"
    )
    body = site.text(3) + f'<ul class="grid">{cards}</ul><script src="/assets/page.js"></script>'
    pages = {PAGE: frame(site, body), "/assets/page.js": Answer(200, "text/javascript", b"")}
    pages["/assets/page.js"].body = script.encode()
    return pages, by_listing(["browser"], site.spec["per_page"], partial_html=True)


@odd
def other_posts(site: Site) -> tuple[Pages, Truth]:
    """A WordPress page that lists products, on a site whose posts API holds its blog."""
    head = '<link rel="https://api.w.org/" href="/wp-json/"><meta name="generator" '
    head += 'content="WordPress 6.7">'
    posts = [{"id": 1, "title": {"rendered": "x"}, "link": "/blog/x", "date": "2026-01-01"}]
    api = site.json(posts)
    api.headers.append(("x-wp-total", "14"))
    pages = {PAGE: frame(site, site.cards(site.records()), head), "/wp-json/wp/v2/posts": api}
    size = site.spec["per_page"]
    return pages, by_listing(["html", "browser"], size, platform="wordpress", other_feed=14)


@odd
def own_posts(site: Site) -> tuple[Pages, Truth]:
    """A WordPress blog: the posts API holds the very records of the page."""
    blog = Site({**site.spec, "record": "post"})
    head = '<link rel="https://api.w.org/" href="/wp-json/"><meta name="generator" '
    head += 'content="WordPress 6.7">'
    posts = [
        {"id": r.number, "title": {"rendered": r.name}, "link": r.url, "date": r.day}
        for r in blog.records()
    ]
    api = site.json(posts[:1])
    api.headers.append(("x-wp-total", "240"))
    pages = {PAGE: frame(site, blog.cards(blog.records()), head), "/wp-json/wp/v2/posts": api}
    truth = by_listing(["feed_api", "html", "browser"], site.spec["per_page"], 240, record="post")
    truth["requests"]["feed_api"] = [3]
    return pages, truth | {"platform": "wordpress", "feed": {"open": True, "total": 240}}


@odd
def latest_feed(site: Site) -> tuple[Pages, Truth]:
    """A page of 40 records that links an RSS feed of the latest ten."""
    rows = "".join(f"<item><title>{escape(site.record(n).name)}</title></item>" for n in range(10))
    feed = f'<?xml version="1.0"?><rss version="2.0"><channel>{rows}</channel></rss>'
    head = '<link rel="alternate" type="application/rss+xml" href="/feed.xml">'
    cards = site.cards([site.record(n) for n in range(1, 41)])
    pages = {PAGE: frame(site, cards, head)}
    pages["/feed.xml"] = Answer(200, "application/rss+xml", feed.encode())
    return pages, by_listing(["html", "browser"], 40)


# -- shapes of a page ------------------------------------------------------


@odd
def long_article(site: Site) -> tuple[Pages, Truth]:
    """One text on the server: no list, no script, nothing to doubt."""
    paragraphs = "".join(f"<p>{escape(' '.join(site.lang.sentences))} {n}</p>" for n in range(1, 9))
    page = frame(site, f"<article><h2>{escape(site.record(1).name)}</h2>{paragraphs}</article>")
    return {PAGE: page}, one_record(["html", "browser"])


@odd
def big_table(site: Site) -> tuple[Pages, Truth]:
    rows = "".join(
        f"<tr><td>{n}</td><td>{escape(site.record(n).name)}</td><td>{site.record(n).price}</td></tr>"
        for n in range(1, 201)
    )
    page = frame(site, f"<table><thead><tr><th>#</th></tr></thead><tbody>{rows}</tbody></table>")
    return {PAGE: page}, by_listing(["html", "browser"], 200)


@odd
def few_words(site: Site) -> tuple[Pages, Truth]:
    """Five records and hardly any text, all from the server, and no script at all."""
    cards = site.cards([site.record(n) for n in range(1, 6)])
    return {PAGE: site.html("", cards)}, by_listing(["html", "browser"], 5)


@odd
def heavy_scripts(site: Site) -> tuple[Pages, Truth]:
    """A page from the server that also carries 60 KB of its own script."""
    script = "<script>" + "var a=function(){return 1};" * 2300 + "</script>"
    page = frame(site, site.cards([site.record(n) for n in range(1, 13)]) + script)
    return {PAGE: page}, by_listing(["html", "browser"], 12)


@odd
def in_a_frame(site: Site) -> tuple[Pages, Truth]:
    """The list stands in an iframe: another address, which can be read as it is."""
    inner = site.html("", site.cards(site.records()))
    page = frame(site, site.text(2) + '<iframe src="/inner/list" title="list"></iframe>')
    truth = by_listing(["browser"], site.spec["per_page"], frame="/inner/list")
    return {PAGE: page, "/inner/list": inner}, truth


@odd
def in_template(site: Site) -> tuple[Pages, Truth]:
    """The records wait in a ``<template>``, which a reader without scripts can use."""
    cards = site.cards(site.records())
    script = (
        "<script>var t=document.querySelector('template');"
        "document.querySelector('#content').appendChild(t.content.cloneNode(true))</script>"
    )
    page = frame(site, f'<main id="content"></main><template>{cards}</template>{script}')
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


@odd
def in_noscript(site: Site) -> tuple[Pages, Truth]:
    """The whole list again inside ``<noscript>``, for readers without scripts."""
    cards = site.cards(site.records())
    body = f'<div id="root"></div><noscript>{cards}</noscript><script src="/assets/page.js">'
    pages = {PAGE: site.html("", body + "</script>"), "/assets/page.js": _drawn_root(site)}
    return pages, by_listing(["html", "browser"], site.spec["per_page"])


def _drawn_root(site: Site) -> Answer:
    packed = Site({**site.spec, "data": "drawn", "root": "root"})
    return Answer(200, "text/javascript", packed.draw_js().encode())


@odd
def in_comment(site: Site) -> tuple[Pages, Truth]:
    """An old list left in an HTML comment; the real one is drawn by a script."""
    cards = site.cards(site.records()).replace("--", "")
    body = f'<!-- {cards} --><div id="product-list"></div><script src="/assets/page.js"></script>'
    pages = {PAGE: frame(site, site.text(8) + body), "/assets/page.js": _drawn(site)}
    return pages, by_listing(["browser"], site.spec["per_page"])


@odd
def no_results(site: Site) -> tuple[Pages, Truth]:
    """A search without a hit, on the server: a page, with no records to plan from."""
    page = frame(site, f'<p class="count">0</p>{site.text(1)}<ul class="results"></ul>')
    return {PAGE: page}, right("nothing", verdicts=["unknown", "caution"])


@odd
def meta_refresh(site: Site) -> tuple[Pages, Truth]:
    head = '<meta http-equiv="refresh" content="0; url=/new/things">'
    pages = {PAGE: site.html(head, ""), "/new/things": _list(site)}
    return pages, right("moved", moved="/new/things")


@odd
def wrong_type(site: Site) -> tuple[Pages, Truth]:
    """A web page sent as ``text/plain``: a browser shows its source."""
    page = _list(site)
    page.content_type = "text/plain"
    return {PAGE: page}, by_listing(["html"], site.spec["per_page"])


@odd
def compressed(site: Site) -> tuple[Pages, Truth]:
    page = _list(site)
    if site.spec["seed"] % 2:
        page.body, name = gzip.compress(page.body, mtime=0), "gzip"
    else:
        page.body, name = zlib.compress(page.body), "deflate"
    page.headers.append(("content-encoding", name))
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


@odd
def microdata(site: Site) -> tuple[Pages, Truth]:
    cards = "".join(
        f'<li itemscope itemtype="https://schema.org/Product"><a itemprop="url" href="{r.url}">'
        f'<span itemprop="name">{escape(r.name)}</span></a><span itemprop="offers" itemscope '
        f'itemtype="https://schema.org/Offer"><span itemprop="price" content="{r.amount}">'
        f"{r.price}</span></span></li>"
        for r in site.records()
    )
    works = ["structured_data", "html", "browser"]
    return {PAGE: frame(site, f"<ul>{cards}</ul>")}, by_listing(works, site.spec["per_page"])


@odd
def very_large(site: Site) -> tuple[Pages, Truth]:
    """More than the 5 MB the tool reads: 40 records at the top, then a long comment."""
    cards = site.cards([site.record(n) for n in range(1, 41)])
    page = frame(site, cards + "<!--" + "x" * 6_000_000 + "-->")
    return {PAGE: page}, by_listing(["html", "browser"], 40)


@odd
def widget_settings(site: Site) -> tuple[Pages, Truth]:
    """Records on the server, beside a large inline state of settings."""
    data = {f"option{i}": {"on": True, "label": "a label of an option"} for i in range(150)}
    tag = f'<script id="app-options" type="application/json">{json.dumps(data)}</script>'
    page = frame(site, site.cards(site.records()) + tag)
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


@odd
def api_words(site: Site) -> tuple[Pages, Truth]:
    """A server-rendered listing with a chat bubble and a newsletter form: scripts and a
    CAPTCHA widget that have nothing to do with the records."""
    extra = (
        '<form action="/news" method="post"><input type="email" name="e">'
        '<div class="g-recaptcha" data-sitekey="k"></div></form>'
        '<div id="chat-root"></div><script src="/chat/widget.js"></script>'
    )
    page = frame(site, site.cards(site.records()) + site.text(6) + extra)
    return {PAGE: page}, by_listing(["html", "browser"], site.spec["per_page"])


class OddSite:
    """The same questions as ``Site``, for one odd address."""

    def __init__(self, spec: Spec) -> None:
        self.spec = spec
        base: Spec = {name: values[0] for name, values in DIMENSIONS.items()}
        base |= {"rules": "", "delay": None, "files": 1, "wrong": "", "listed": False}
        base |= {"vendor": "", "country": "", "related": 0, "inline": False, "noscript": False}
        base |= {"root": "list", "state": "json", "counted": False, "total": 300}
        base |= {"sitemap": "none", "record": "item"}
        self.site = Site(base | spec)
        self.pages, self.truth = KINDS[spec["odd"]](self.site)
        self.start = PAGE

    def answer(self, target: str, headers: dict[str, str], origin: str, nth: int = 1) -> Answer:
        path = target.partition("?")[0]
        if path in self.pages:
            return self.pages[path]
        return OPEN if path == "/robots.txt" else self.site.not_found()


def specs(count: int, seeds: Callable[[], int]) -> list[Spec]:
    """``count`` odd addresses: every kind in turn, in one language after the other."""
    names, languages = list(KINDS), DIMENSIONS["lang"]
    layouts = ("li", "div", "article", "table", "tile", "deep")
    return [
        {
            "odd": names[i % len(names)],
            "lang": languages[(i * 3 + i // len(names)) % len(languages)],
            "seed": seeds(),
            "per_page": (12, 20, 24, 30)[(i + i // len(names)) % 4],
            "layout": layouts[(i // len(names) + i) % len(layouts)],
            "menu": 45 if i % 3 == 0 else 0,
            "charset": i % 2,
        }
        for i in range(count)
    ]
