"""Build a made-up site from its spec: ``Site(spec).answer(path, headers, nth)``.

A pure function of the spec: the server (``server.py``) and the fast tests, which have no
sockets, serve the same bytes.
"""

from __future__ import annotations

import base64
import gzip
import json
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cached_property, lru_cache
from html import escape
from typing import Any
from urllib.parse import parse_qs, urlsplit

from tests.factory.spec import Spec
from tests.factory.words import BY_CODE, LANGS, Lang

NEWEST = date(2026, 12, 1)
HTML = "text/html"


@dataclass
class Answer:
    status: int
    content_type: str
    body: bytes
    headers: list[tuple[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class Record:
    number: int
    name: str
    price: str
    amount: str
    url: str
    day: str


def _dump(value: Any) -> str:
    """JSON that can stand inside a script element."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


@lru_cache(maxsize=16)
def _urlset(stem: str, numbers: range) -> str:
    rows = "".join(
        f"<url><loc>HOST{stem}{n}</loc><lastmod>"
        f"{(NEWEST - timedelta(days=n % 300)).isoformat()}</lastmod></url>\n"
        for n in numbers
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}</urlset>\n'
    )


class Site:
    def __init__(self, spec: Spec) -> None:
        self.spec = spec
        self.lang: Lang = BY_CODE[spec["lang"]]
        self.rng = random.Random(spec["seed"])
        self.shop: str = spec["shop"]
        self.api = self._api_path()

    # -- addresses --------------------------------------------------------

    @cached_property
    def prefix(self) -> str:
        return "/en" if self.spec["country"] == "redirect" else ""

    @cached_property
    def list_path(self) -> str:
        if self.shop == "shopify":
            return f"{self.prefix}/collections/things"
        return f"{self.prefix}/" + ("things", "c/things", "catalog")[self.spec["seed"] % 3]

    def detail_path(self, number: int) -> str:
        if self.shop in ("shopify", "woocommerce"):
            stem = "/products/" if self.shop == "shopify" else "/product/"
        else:
            stem = "/thing/"
        return f"{self.prefix}{stem}item-{number}"

    @cached_property
    def page_path(self) -> str:
        """The page of the records, after any redirect."""
        return self.list_path if self.spec["kind"] == "listing" else self.detail_path(1)

    @cached_property
    def start(self) -> str:
        """The address the user gives."""
        return self.page_path.removeprefix(self.prefix) if self.prefix else self.page_path

    def _api_path(self) -> str:
        return ("/api/items", "/api/v2/catalog", "/data/list.json")[self.spec["seed"] % 3]

    @cached_property
    def sitemap_path(self) -> str:
        zipped = self.spec["sitemap"] == "gz"
        if self.spec["listed"]:
            return "/maps/all.xml.gz" if zipped else "/maps/all.xml"
        return "/sitemap.xml"

    # -- records ----------------------------------------------------------

    @lru_cache(maxsize=512)  # noqa: B019 - a site lives as long as its run
    def record(self, number: int) -> Record:
        rng = random.Random(self.spec["seed"] * 100_003 + number)
        name = f"{rng.choice(self.lang.adjectives)} {rng.choice(self.lang.nouns)} {number + 100}"
        if self.spec["record"] == "post":
            name = f"{rng.choice(self.lang.sentences)[:60]} ({number + 100})"
        whole, cents = rng.randrange(4, 900), rng.randrange(100)
        return Record(
            number=number,
            name=name,
            price=self.lang.price.format(whole, cents),
            amount=f"{whole}.{cents:02d}",
            url=self.detail_path(number),
            day=(NEWEST - timedelta(days=number % 300)).isoformat(),
        )

    def records(self, page: int = 1) -> list[Record]:
        size = self.spec["per_page"]
        first = (page - 1) * size + 1
        last = min(first + size, self.spec["total"] + 1)
        return [self.record(number) for number in range(first, last)]

    @cached_property
    def pages(self) -> int:
        return -(-int(self.spec["total"]) // int(self.spec["per_page"]))

    def as_json(self, record: Record) -> dict[str, Any]:
        row: dict[str, Any] = {"id": record.number, "title": record.name, "url": record.url}
        if self.spec["record"] == "item":
            row |= {"price": record.amount, "stock": record.number % 9}
        else:
            row |= {"date": record.day}
        return row

    def typed(self, record: Record) -> dict[str, Any]:
        """The record as schema.org data."""
        kind = self.spec["record"]
        if kind == "post":
            return {
                "@type": "Article",
                "headline": record.name,
                "datePublished": record.day,
                "url": record.url,
            }
        if kind == "job":
            return {
                "@type": "JobPosting",
                "title": record.name,
                "datePosted": record.day,
                "url": record.url,
            }
        return {
            "@type": "Product",
            "name": record.name,
            "sku": f"S{record.number}",
            "url": record.url,
            "offers": {"@type": "Offer", "price": record.amount, "priceCurrency": "EUR"},
        }

    # -- the parts of a page ----------------------------------------------

    def card(self, record: Record) -> str:
        lang = self.lang
        second = record.price if self.spec["record"] == "item" else record.day
        name, url = escape(record.name), record.url
        layout = self.spec["layout"]
        if layout == "li":
            return f'<li class="it"><a href="{url}">{name}</a> <b>{second}</b></li>'
        if layout == "div":
            return (
                f'<div class="card c{record.number}"><a href="{url}"><img src="/i/{record.number}'
                f'.jpg" alt=""></a><h3><a href="{url}">{name}</a></h3>'
                f'<span class="price">{second}</span></div>'
            )
        if layout == "article":
            return (
                f'<article><h2><a href="{url}">{name}</a></h2><p>{second}</p>'
                f"<button>{escape(lang.add)}</button></article>"
            )
        if layout == "table":
            return f'<tr><td><a href="{url}">{name}</a></td><td>{second}</td></tr>'
        if layout == "tile":
            return f'<a class="tile" href="{url}"><span>{name}</span><em>{second}</em></a>'
        return (
            f'<div class="col"><div class="box"><div class="in"><div><a href="{url}">{name}</a>'
            f"</div><div><div><span>{second}</span></div></div></div></div></div>"
        )

    def cards(self, records: list[Record]) -> str:
        inner = "".join(self.card(record) for record in records)
        layout = self.spec["layout"]
        if layout == "li":
            return f'<ul class="grid">{inner}</ul>'
        if layout == "table":
            return f"<table><tbody>{inner}</tbody></table>"
        return f'<div class="grid">{inner}</div>'

    def record_page(self, record: Record) -> str:
        """One record, large."""
        second = record.price if self.spec["record"] == "item" else record.day
        words = " ".join(self.lang.sentences[(record.number + i) % 5] for i in range(3))
        return (
            f'<div class="one"><h1>{escape(record.name)}</h1><p class="price">{second}</p>'
            f"<p>{escape(words)}</p></div>"
        )

    def text(self, count: int) -> str:
        sentences = self.lang.sentences
        parts = [sentences[(self.spec["seed"] + i) % len(sentences)] for i in range(count)]
        return "".join(f"<p>{escape(part)}</p>" for part in parts)

    def header(self) -> str:
        links = "".join(
            f'<li><a href="/m/{i}">{escape(word)}</a></li>' for i, word in enumerate(self.lang.menu)
        )
        big = "".join(
            f'<li><a href="/g/{i}">{escape(self.lang.nouns[i % 8])} {i}</a></li>'
            for i in range(self.spec["menu"])
        )
        return (
            f"<header><nav><ul>{links}</ul>"
            + (f"<ul>{big}</ul>" if big else "")
            + ("</nav></header>")
        )

    def footer(self) -> str:
        links = "".join(
            f'<li><a href="/f/{i}">{escape(word)}</a></li>'
            for i, word in enumerate(self.lang.menu[3:])
        )
        return f"<footer><ul>{links}</ul><p>© 2026</p></footer>"

    def pager(self, page: int) -> str:
        """How the reader gets to the next records, as the server's markup shows it."""
        spec, lang = self.spec, self.lang
        parts = []
        if spec["counted"]:
            text = lang.count.format(min(spec["per_page"], spec["total"]), spec["total"])
            parts.append(f'<p class="count">{escape(text)}</p>')
        if spec["paging"] == "pages" and page < self.pages:
            numbers = "".join(
                f'<a href="{self.list_path}?page={n}">{n}</a>'
                for n in (1, 2, 3, self.pages)
                if n <= self.pages
            )
            parts.append(
                f'<div class="pager">{numbers}<a rel="next" href="{self.list_path}'
                f'?page={page + 1}">{escape(lang.next)}</a></div>'
            )
        elif spec["paging"] == "scroll":
            parts.append('<div class="sentinel" data-offset="' + str(spec["per_page"]) + '"></div>')
        elif spec["paging"] == "cursor":
            parts.append(f'<button class="more">{escape(lang.more)}</button>')
        return "".join(parts)

    # -- scripts ----------------------------------------------------------

    def draw_js(self) -> str:
        """The page's own script: gets the records and draws them, as its data says."""
        spec = self.spec
        second = "r.price" if spec["record"] == "item" else "r.date"
        detail = spec["kind"] == "detail"
        rows = f"items.slice(0,1)" if detail else "items"  # noqa: F541
        draw = (
            "function draw(items){var box=document.querySelector('[data-r]')||"
            "document.querySelector('#" + self.root_id + "');if(!box)return;box.textContent='';"
            f"{rows}.forEach(function(r){{var d=document.createElement('div');"
            "var a=document.createElement('a');a.href=r.url;a.textContent=r.title;"
            "var s=document.createElement('span');s.textContent=" + second + ";"
            "d.appendChild(a);d.appendChild(s);box.appendChild(d);});}"
        )
        first = f"{self.api}?page=1"
        if spec["paging"] == "cursor":
            first = f"{self.api}?cursor=c0"
        elif spec["paging"] == "scroll":
            first = f"{self.api}?offset=0"
        data = spec["data"]
        if data == "api":
            start = (
                f'fetch("{first}").then(function(r){{return r.json()}})'
                ".then(function(d){draw(d.items)});"
            )
        elif data == "state":
            start = "draw(" + self.state_read() + ");"
        elif data == "jsonld":
            name = {"item": "name", "post": "headline", "job": "title"}[spec["record"]]
            value = {"item": "x.offers.price", "post": "x.datePublished", "job": "x.datePosted"}
            start = (
                "var g=JSON.parse(document.querySelector('script[type=\"application/ld+json\"]')"
                ".textContent)['@graph'];draw(g.filter(function(x){return x.url})"
                ".map(function(x){return {url:x.url,title:x." + name + ",price:"
                f"{value[spec['record']]},date:{value[spec['record']]}}}}}));"
            )
        else:  # drawn: the records are packed inside the script's own code
            rows_json = json.dumps([self.as_json(r) for r in self.first()])
            packed = base64.b64encode(rows_json.encode()).decode()[::-1]
            start = f"var p='{packed}'.split('').reverse().join('');draw(JSON.parse(atob(p)));"
        return draw + start

    def more_js(self) -> str:
        """Endless scroll, or a button with a cursor: the next records come from the API."""
        spec = self.spec
        if spec["paging"] == "scroll":
            address = f'"{self.api}?offset="+n'
            return (
                f"var n={spec['per_page']};window.addEventListener('scroll',function(){{"
                f"fetch({address}).then(function(r){{return r.json()}}).then(function(d){{"
                "n+=d.items.length;});});"
            )
        if spec["paging"] == "cursor":
            return (
                "var c='c1';var b=document.querySelector('.more');b&&b.addEventListener('click',"
                f'function(){{fetch("{self.api}?cursor="+c).then(function(r){{return r.json()}})'
                ".then(function(d){c=d.next;});});"
            )
        return ""

    def first(self) -> list[Record]:
        if self.spec["kind"] == "detail":
            return [self.record(1)]
        return self.records()

    @cached_property
    def root_id(self) -> str:
        roots = {"root": "root", "app": "app", "main": "content", "list": "product-list"}
        return roots.get(self.spec["root"], "x7f2")

    def state_read(self) -> str:
        return {
            "next": "JSON.parse(document.getElementById('__NEXT_DATA__').textContent)"
            ".props.pageProps.items",
            "nuxt": "window.__NUXT__.data[0].items",
            "json": "JSON.parse(document.getElementById('page-data').textContent).items",
            "window": "window.catalog.items",
            "preloaded": "window.__PRELOADED_STATE__.list.items",
        }[self.spec["state"]]

    def state_tag(self, records: list[Record], number: int = 1) -> str:
        items = [self.as_json(record) for record in records]
        page: dict[str, Any] = {"items": items, "total": self.spec["total"], "page": number}
        kind = self.spec["state"]
        if kind == "next":
            data = {"props": {"pageProps": page}, "page": "/c/[slug]", "buildId": "b1"}
            tag = '<script id="__NEXT_DATA__" type="application/json">'
            return f"{tag}{_dump(data)}</script>"
        if kind == "nuxt":
            return f"<script>window.__NUXT__={_dump({'data': [page]})}</script>"
        if kind == "json":
            return f'<script id="page-data" type="application/json">{_dump(page)}</script>'
        if kind == "window":
            return f"<script>window.catalog = {_dump(page)};</script>"
        return f"<script>window.__PRELOADED_STATE__ = {_dump({'list': page})};</script>"

    def jsonld_tag(self, records: list[Record]) -> str:
        graph: list[dict[str, Any]] = [{"@type": "WebSite", "name": self.lang.title}]
        graph += [self.typed(record) for record in records]
        data = {"@context": "https://schema.org", "@graph": graph}
        return f'<script type="application/ld+json">{_dump(data)}</script>'

    # -- shops ------------------------------------------------------------

    def shop_head(self) -> str:
        """What the platform leaves in the page; for a look-alike, one trace of it."""
        rng = random.Random(self.spec["seed"])
        return {
            "shopify": '<link rel="stylesheet" href="//cdn.shopify.com/s/files/1/01/t/1/base.css">'
            '<script>Shopify.theme = {"name":"Plain","id":1};window.Shopify=window.Shopify||{};'
            "</script>",
            "woocommerce": '<meta name="generator" content="WooCommerce 9.4.1">'
            '<link rel="stylesheet" href="/wp-content/plugins/woocommerce/assets/w.css">',
            "magento": '<link rel="stylesheet" href="/static/version1712/frontend/A/b/en/s.css">'
            '<script type="text/x-magento-init">{"*":{"Magento_Ui/js/core/app":{}}}</script>',
            "bigcommerce": '<link rel="stylesheet" href="https://cdn11.bigcommerce.com/s-1/a.css">'
            '<script>var BCData = {"csrf_token":"1"};</script>',
            "like_shopify": rng.choice(
                (
                    '<link rel="preload" as="image" href="https://cdn.shopify.com/s/files/1/b.png">',
                    '<script async src="https://cdn.shopify.com/shopifycloud/buy-button.js">'
                    "</script>",
                )
            ),
            "like_woocommerce": '<style>.woocommerce{color:#222}</style><body class="woocommerce">',
            "like_magento": rng.choice(
                ("", '<link rel="stylesheet" href="/static/version3/frontend/s.css">')
            ),
            "like_bigcommerce": '<script src="/js/stencil-utils-copy.js"></script>',
        }.get(self.shop, "")

    def shop_headers(self) -> list[tuple[str, str]]:
        if self.shop == "shopify":
            return [("powered-by", "Shopify"), ("set-cookie", "_shopify_y=1; path=/")]
        if self.shop == "magento":
            return [("x-magento-tags", "FPC"), ("set-cookie", "form_key=1; path=/")]
        if self.shop == "like_magento" and not self.shop_head():
            return [("set-cookie", "form_key=1; path=/")]
        if self.shop == "bigcommerce":
            return [("set-cookie", "SHOP_SESSION_TOKEN=1; path=/")]
        return []

    def shop_feed(self, path: str, query: dict[str, list[str]]) -> Answer | None:
        page = int(query.get("page", ["1"])[0] or 1)
        if self.shop == "shopify" and path == "/products.json":
            size = min(int(query.get("limit", ["30"])[0]), 250)
            rows = [
                {
                    "id": r.number,
                    "title": r.name,
                    "handle": f"item-{r.number}",
                    "variants": [{"id": r.number, "price": r.amount, "available": True}],
                    "images": [],
                }
                for r in self._slice((page - 1) * size, size)
            ]
            return self.json({"products": rows})
        if self.shop == "shopify" and path.startswith("/products/") and path.endswith(".js"):
            r = self.record(int(path.rsplit("-", 1)[1][:-3]))
            return self.json({"id": r.number, "title": r.name, "variants": [{"price": 1}]})
        if self.shop == "woocommerce" and path == "/wp-json/wc/store/v1/products":
            size = int(query.get("per_page", ["10"])[0])
            data = [
                {"id": r.number, "name": r.name, "permalink": r.url, "prices": {"price": r.amount}}
                for r in self._slice((page - 1) * size, size)
            ]
            answer = self.json(data)
            answer.headers.append(("x-wp-total", str(self.spec["total"])))
            return answer
        return None

    def _slice(self, offset: int, size: int) -> list[Record]:
        last = min(offset + size, self.spec["total"])
        return [self.record(number) for number in range(offset + 1, last + 1)]

    # -- answers ----------------------------------------------------------

    def json(self, value: Any) -> Answer:
        return Answer(200, "application/json", json.dumps(value, ensure_ascii=False).encode())

    def html(self, head: str, body: str, status: int = 200) -> Answer:
        lang = self.lang
        charset = lang.charsets[self.spec["charset"] % len(lang.charsets)]
        direction = ' dir="rtl"' if lang.code == "ar" else ""
        text = (
            f'<!doctype html><html lang="{lang.code}"{direction}><head>'
            f'<meta charset="{charset}"><title>{escape(lang.title)}</title>{head}</head>'
            f"<body>{body}</body></html>"
        )
        in_header = self.spec["seed"] % 2 == 0
        kind = f"{HTML}; charset={charset}" if in_header else HTML
        return Answer(status, kind, text.encode(charset, errors="xmlcharrefreplace"))

    def normal_page(self, page: int, *, phone: bool = False, own: int = 0) -> Answer:
        """The listing's page ``page``, or the page of record ``own``."""
        spec = self.spec
        detail = spec["kind"] == "detail" or own > 0
        records = [self.record(own or 1)] if detail else self.records(page)
        head = self.shop_head()
        if spec["reader"] == "phone":
            head += (
                '<link rel="alternate" media="only screen and (max-width: 640px)" '
                f'href="/mobile{self.page_path}">'
            )
        related = ""
        if spec["related"]:
            others = [self.record(number) for number in range(2, 2 + spec["related"])]
            related = f"<h2>+</h2>{self.cards(others)}"
        if spec["data"] == "jsonld":
            head += self.jsonld_tag(records)
        body = "" if spec["render"] == "script" else self.header()
        if spec["render"] != "script":
            body += f"<h1>{escape(self.lang.title)}</h1>" if not detail else ""
            body += self.text(spec["text"])
        if phone:
            records = records[:4]
        if spec["render"] == "server":
            body += self.record_page(records[0]) if detail else self.cards(records)
            body += related
            body += self.pager(page) if not detail else ""
        else:
            body += self.container()
            if spec["noscript"]:
                body += f"<noscript>{escape(self.lang.noscript)}</noscript>"
        if spec["render"] != "script":
            body += self.footer()
        if spec["trap"] == "banner":
            body += (
                f'<div class="cookie-banner" role="dialog"><p>{escape(self.lang.cookies)}</p>'
                f"<button>{escape(self.lang.accept)}</button></div>"
            )
        if spec["data"] == "state":
            body += self.state_tag(records, page)
        body += self.script_tag()
        return self.html(head, body)

    def container(self) -> str:
        """Where the script draws: empty, or with the usual waiting sign."""
        spec = self.spec
        waiting = escape(self.lang.loading) if spec["seed"] % 3 == 0 else ""
        kind = {
            "root": f'<div id="root">{waiting}</div>',
            "app": f'<div id="app">{waiting}</div>',
            "main": f'<main id="content" class="catalog" aria-busy="true">{waiting}</main>',
            "list": f'<ul id="product-list" class="skeleton">{waiting}</ul>',
            "plain": f'<div id="x7f2">{waiting}</div>',
        }
        return kind[spec["root"]]

    def page_js(self) -> str:
        if self.spec["render"] == "server":
            return self.more_js() or "document.documentElement.className+=' js';"
        return self.draw_js()

    def script_tag(self) -> str:
        if self.spec["inline"]:
            return f"<script>{self.page_js()}</script>"
        return '<script src="/assets/page.js"></script>'

    def wall(self) -> Answer | None:
        """The page that stands where the records should be, if the site has one."""
        spec, lang = self.spec, self.lang
        trap = spec["trap"]
        if trap == "soft404_page":
            return self.html(
                "", self.header() + f"<main><h1>{escape(lang.missing)}</h1></main>" + self.footer()
            )
        if trap == "consent":
            return self.html(
                "",
                f'<div class="wall"><h1>{escape(lang.title)}</h1><p>{escape(lang.cookies)}</p>'
                f'<form method="post" action="/consent"><button>{escape(lang.accept)}</button>'
                f'<a href="/privacy">{escape(lang.menu[6])}</a></form>'
                + self.text(spec["text"])
                + "</div>",
            )
        if trap == "refusal":
            return self.html("", f"<h1>{escape(lang.refused)}</h1><p>ID 7f3-{spec['seed']}</p>")
        if trap == "login":
            return self.html(
                "",
                self.header() + f"<main><p>{escape(lang.login)}</p>"
                '<form method="post" action="/session"><input type="email" name="mail">'
                '<input type="password" name="word"><button>→</button></form></main>'
                + self.footer(),
            )
        if spec["country"] == "gate":
            options = "".join(
                f'<li><a href="/{other.code}/">{escape(other.title)}</a></li>' for other in LANGS
            )
            return self.html("", f"<h1>{escape(lang.country)}</h1><ul>{options}</ul>")
        return None

    def not_found(self) -> Answer:
        body = self.header() + f"<main><h1>{escape(self.lang.missing)}</h1></main>" + self.footer()
        return self.html("", body, 200 if self.spec["trap"] == "soft404_site" else 404)

    # -- robots.txt and sitemaps ------------------------------------------

    def rules(self) -> list[tuple[str, str]]:
        """(field, value) lines of the group that applies to a reader without its own."""
        spec = self.spec
        rows: list[tuple[str, str]] = [("User-agent", "*")]
        path = self.page_path
        match (spec["robots"], spec["rules"]):
            case ("allow", _):
                rows.append(("Disallow", ""))
            case ("feed", _):
                rows += [("Disallow", self.api), ("Disallow", "/products.json")]
                rows += [("Disallow", "/products/*.js$"), ("Disallow", "/wp-json/")]
            case ("page", _):
                rows.append(("Disallow", path))
            case ("all", _) | ("broken", "bom_all"):
                rows.append(("Disallow", "/"))
            case ("part", "wildcard"):
                rows += [("Disallow", "/*?sort="), ("Disallow", "/*.pdf$")]
            case ("part", "paged"):
                rows.append(("Disallow", "/*?page="))
            case ("part", "details"):
                rows.append(("Disallow", self.detail_path(1).removesuffix("item-1")))
                if spec["kind"] == "detail":
                    rows.append(("Allow", path + "$"))
            case ("part", "own_group"):
                rows = [("User-agent", "*"), ("Disallow", "/")]
                rows += [("User-agent", "scrapeplanner"), ("Disallow", "/basket")]
            case ("part", "allow_over"):
                rows += [("Disallow", path[: path.rindex("/") + 1]), ("Allow", path)]
            case _:
                rows += [("Disallow", "/basket"), ("Disallow", "/account")]
        if spec["pace"] in ("delay", "delay_long"):
            rows.append(("Crawl-delay", f"{spec['delay']:g}"))
        if spec["pace"] == "rate":
            rows.append(("Request-rate", spec["delay"]))
        if spec["pace"] == "other_agent":
            rows += [("User-agent", "OtherBot"), ("Crawl-delay", "25"), ("Disallow", "/")]
        return rows

    def robots(self, origin: str) -> Answer:
        spec = self.spec
        plain = "text/plain"
        if spec["robots"] == "missing":
            return Answer(spec["rules"], HTML, b"<h1>404</h1>")
        if spec["robots"] == "html":
            page = self.html("", f"<h1>{escape(self.lang.title)}</h1>" + self.text(3))
            if spec["rules"] == "plain":
                page.content_type = plain
            return page
        text = "\n".join(f"{name}: {value}" for name, value in self.rules()) + "\n"
        if spec["listed"]:
            text += f"\nSitemap: {origin}{self.sitemap_path}\n"
        match spec["rules"]:
            case "bom" | "bom_all":
                return Answer(200, plain, b"\xef\xbb\xbf" + text.encode())
            case "no_group":
                return Answer(200, plain, b"# our rules\nDisallow /basket\nplease be nice\n")
            case "garbage":
                return Answer(200, plain, bytes(self.rng.randrange(256) for _ in range(400)))
            case "cr":
                return Answer(200, plain, text.replace("\n", "\r").encode())
            case "utf16":
                return Answer(200, plain, text.encode("utf-16"))
            case "empty":
                return Answer(200, plain, b"")
            case "lowercase":
                return Answer(200, plain, text.lower().replace(": ", " :  ").encode())
        return Answer(200, plain, text.encode())

    def _urlset(self, origin: str, numbers: range) -> str:
        host = "http://other.example" if self.spec["wrong"] == "foreign" else origin
        return _urlset(self.detail_path(1).removesuffix("1"), numbers).replace("HOST", host)

    def sitemap(self, path: str, origin: str) -> Answer | None:
        spec = self.spec
        kind, xml = spec["sitemap"], "application/xml"
        everything = range(1, spec["total"] + 1)
        if kind == "nested" and path.startswith("/maps/part-"):
            part = int(path.removeprefix("/maps/part-").removesuffix(".xml"))
            size = -(-spec["total"] // spec["files"])
            numbers = range((part - 1) * size + 1, min(part * size, spec["total"]) + 1)
            return Answer(200, xml, self._urlset(origin, numbers).encode())
        if path != self.sitemap_path or kind == "none":
            return None
        if kind == "nested":
            rows = "".join(
                f"<sitemap><loc>{origin}/maps/part-{n}.xml</loc></sitemap>\n"
                for n in range(1, spec["files"] + 1)
            )
            text = (
                '<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex '
                f'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}</sitemapindex>\n'
            )
            return Answer(200, xml, text.encode())
        if kind == "gz":
            packed = gzip.compress(self._urlset(origin, everything).encode(), mtime=0)
            return Answer(200, "application/x-gzip", packed)
        if kind == "wrong":
            match spec["wrong"]:
                case "html":
                    return self.html("", f"<h1>{escape(self.lang.title)}</h1>")
                case "empty":
                    return Answer(200, xml, b"")
                case "text":
                    return Answer(200, "text/plain", b"sitemap coming soon\n")
                case "cut":
                    text = self._urlset(origin, everything)
                    return Answer(200, xml, text[: int(len(text) * 0.6)].encode())
        return Answer(200, xml, self._urlset(origin, everything).encode())

    def api_answer(self, query: dict[str, list[str]]) -> Answer:
        size, total = self.spec["per_page"], self.spec["total"]
        offset = (int(query.get("page", ["1"])[0]) - 1) * size
        if "offset" in query:
            offset = int(query["offset"][0])
        if "cursor" in query:
            offset = int(query["cursor"][0].lstrip("c")) * size
        rows = self._slice(offset, size)
        value: dict[str, Any] = {"items": [self.as_json(r) for r in rows], "total": total}
        if "cursor" in query and offset + size < total:
            value["next"] = f"c{offset // size + 1}"
        return self.json(value)

    # -- the whole site ---------------------------------------------------

    def answer(self, target: str, headers: dict[str, str], origin: str, nth: int = 1) -> Answer:
        """The answer to a GET of ``target`` (path and query), the ``nth`` of this client."""
        answer = self._answer(target, headers, origin, nth)
        spec = self.spec
        if spec["guard"] == "cdn":
            answer.headers += [("server", "cloudflare"), ("cf-ray", "8f1c2d3e4a5b6c7d-FRA")]
        elif spec["guard"] == "managed":
            cookie = {"datadome": "datadome", "akamai": "_abck", "human": "_px3"}[spec["vendor"]]
            answer.headers.append(("set-cookie", f"{cookie}=1; path=/"))
        answer.headers += self.shop_headers()
        return answer

    def _answer(self, target: str, headers: dict[str, str], origin: str, nth: int) -> Answer:
        spec = self.spec
        parts = urlsplit(target)
        path, query = parts.path, parse_qs(parts.query)
        limit = {"limit10": 10, "limit3": 3}.get(spec["trap"])
        if limit is not None and nth > limit:
            late = self.html("", "<h1>429</h1>", 429)
            late.headers.append(("retry-after", "120"))
            return late
        if path == "/robots.txt":
            return self.robots(origin)
        found = self.sitemap(path, origin) or self.shop_feed(path, query)
        if found is not None:
            return found
        if path == self.api and (spec["data"] == "api" or spec["paging"] in ("scroll", "cursor")):
            return self.api_answer(query)
        if path == "/assets/page.js":
            return Answer(200, "text/javascript", self.page_js().encode())
        agent = headers.get("user-agent", "")
        phone = spec["reader"] == "phone" and "Mobile" in agent
        vary = {"phone": [("vary", "User-Agent")], "country": [("vary", "Accept-Language")]}
        if self.prefix and path == self.start:
            return Answer(302, HTML, b"", [("location", self.page_path), *vary["country"]])
        if path == self.page_path:
            page = self.wall() or self.normal_page(int(query.get("page", ["1"])[0]), phone=phone)
            page.headers += vary.get(spec["reader"], [])
            return page
        stem = self.detail_path(1).removesuffix("1")
        if path.startswith(stem) and path.removeprefix(stem).isdigit():
            number = int(path.removeprefix(stem))
            if 1 <= number <= spec["total"]:
                if spec["render"] == "server":
                    record = self.record(number)
                    head = self.jsonld_tag([record]) if spec["data"] == "jsonld" else ""
                    state = self.state_tag([record]) if spec["data"] == "state" else ""
                    return self.html(head, self.header() + self.record_page(record) + state)
                return self.normal_page(1, own=number)
        return self.not_found()
