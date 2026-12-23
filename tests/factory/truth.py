"""The right plan of a made-up site, worked out from its spec alone.

Nothing here imports ``scrapeplanner``: the truth must not learn from the code it judges.
The robots.txt matcher follows RFC 9309 (longest match, ``Allow`` wins a tie).

The keys:

* ``page``: ``records``, or what stands in their place: ``forbidden`` by robots.txt, ``slow``
  (a crawl-delay of a minute or more), or a wall (``soft404``, ``consent``, ``refusal``,
  ``login``, ``gate``...), ``file``, ``empty``, ``error``, ``feed``;
* ``verdicts``: the verdicts that are right;
* ``works``: the methods that deliver every record of the page, cheapest first;
* ``shown``: the raw page shows that its records come by script (else unsure is honest);
* ``more``: how the listing goes on: ``none``, ``links``, ``script``, ``forbidden``;
* ``way_shown``: the raw page shows how it goes on (its links, its button);
* ``by_sitemap``: the sitemap leads to a readable page per record;
* ``requests``: the right number of requests per method, each value right;
* ``delay``, ``platform``, ``not_platform``, ``feed``, ``api``, ``sitemap``, ``vendor``,
  ``managed``, ``rules`` (robots.txt has rules), ``differs`` (who gets another page).
"""

from __future__ import annotations

import re
from typing import Any

from tests.factory.pages import Site
from tests.factory.spec import Spec

Truth = dict[str, Any]
ITEMS = 1000
"""The report's default: requests for 1,000 records."""
FEED_PAGE = {"shopify": 250, "woocommerce": 100}
FRAMEWORK = {"next": "nextjs", "nuxt": "nuxt"}


def _files(total: int, size: int) -> int:
    return -(-total // size)


def matches(rule: str, path: str) -> bool:
    end = rule.endswith("$")
    pattern = "".join(".*" if c == "*" else re.escape(c) for c in rule.removesuffix("$"))
    return re.match(pattern + ("$" if end else ""), path) is not None


def group(rows: list[tuple[str, str]], agent: str = "scrapeplanner") -> list[tuple[str, str]]:
    """The rules that hold for ``agent``: its own group, else the one for ``*``."""
    groups: dict[str, list[tuple[str, str]]] = {}
    name = ""
    for field, value in rows:
        if field == "User-agent":
            name = value.lower()
            groups.setdefault(name, [])
        else:
            groups[name].append((field, value))
    return groups.get(agent, groups.get("*", []))


def allowed(rules: list[tuple[str, str]], path: str) -> bool:
    best = (-1, True)
    for field, value in rules:
        if field in ("Allow", "Disallow") and value and matches(value, path):
            best = max(best, (len(value), field == "Allow"))
    return best[1]


def rules_of(site: Site) -> list[tuple[str, str]]:
    spec = site.spec
    if spec["robots"] in ("missing", "html"):
        return []
    if spec["rules"] in ("no_group", "garbage", "empty", "utf16"):
        return []
    return group(site.rules())


def _delay(rules: list[tuple[str, str]], managed: bool) -> float:
    delay = 5.0 if managed else 1.0
    for field, value in rules:
        if field == "Crawl-delay":
            delay = max(delay, float(value))
        elif field == "Request-rate":
            requests, _, seconds = value.partition("/")
            delay = max(delay, float(seconds) / float(requests))
    return delay


def _wall(spec: Spec) -> str:
    named = {"soft404_page": "soft404", "consent": "consent", "refusal": "refusal"}
    if spec["trap"] in named:
        return named[spec["trap"]]
    if spec["trap"] == "login":
        return "login"
    return "gate" if spec["country"] == "gate" else ""


def _sitemap(site: Site, rules: list[tuple[str, str]]) -> Truth:
    spec = site.spec
    path, kind = site.sitemap_path, spec["sitemap"]
    if not allowed(rules, path):
        return {"state": "forbidden"}
    if kind == "none":
        return {"state": "none"}
    if kind == "wrong":
        return {"state": {"cut": "cut", "foreign": "foreign"}.get(spec["wrong"], "wrong")}
    state = "index" if kind == "nested" else "urls"
    return {"state": state, "urls": spec["total"], "files": spec["files"]}


def _shown(spec: Spec) -> bool:
    """The raw page itself says that its records come by script."""
    return (
        spec["render"] == "script"
        or spec["inline"]
        or spec["noscript"]
        or spec["seed"] % 3 == 0  # "Loading" stands in the container
        or spec["root"] in ("root", "app", "main", "list")
    )


def _requests(spec: Spec, more: str, by_sitemap: bool, feed: str) -> dict[str, list[int]]:
    total, size = spec["total"], spec["per_page"]
    wanted = min(ITEMS, total)
    listing = [_files(wanted, size), _files(ITEMS, size)]
    single = [wanted, ITEMS]
    if spec["kind"] == "detail":
        pages = single
    elif more in ("script", "forbidden"):
        pages = single if by_sitemap else [1]
        if spec["render"] != "server":  # nothing in the raw page says how the list goes on
            pages = [*pages, *listing]
    else:
        pages = listing
    found = dict.fromkeys(("structured_data", "embedded_json", "html"), pages)
    # without the raw records nobody can count a page's: one load per record is a fair bound
    found["browser"] = sorted({*pages, *listing, *(single if by_sitemap else ())})
    if feed:
        found["feed_api"] = [_files(wanted, FEED_PAGE[feed])]
    return found


def of_matrix(spec: Spec) -> Truth:
    site = Site(spec)
    rules = rules_of(site)
    shop = spec["shop"]
    managed = spec["guard"] == "managed"
    truth: Truth = {
        "page": "records",
        "delay": _delay(rules, managed),
        "rules": bool(rules) or spec["rules"] in ("no_group", "garbage", "utf16"),
        "vendor": spec["vendor"],
        "managed": managed,
        "platform": "" if shop.startswith("like_") or shop == "none" else shop,
        "not_platform": shop.removeprefix("like_") if shop.startswith("like_") else "",
    }
    if spec["reader"] != "same":
        truth["differs"] = spec["reader"]
    if not allowed(rules, site.start) or not allowed(rules, site.page_path):
        return truth | {"page": "forbidden", "verdicts": ["not_a_fit"]}
    if spec["pace"] == "delay_long":
        return truth | {"page": "slow", "verdicts": ["not_a_fit", "unknown", "caution"]}
    if wall := _wall(spec):
        verdicts = ["unknown"] if wall == "soft404" else ["unknown", "not_a_fit"]
        return truth | {"page": wall, "verdicts": verdicts}

    works: list[str] = []
    feed = ""
    if shop in FEED_PAGE:
        path = "/products.json" if shop == "shopify" else "/wp-json/wc/store/v1/products"
        is_open = allowed(rules, path)
        feed = shop if is_open else ""
        truth["feed"] = {"open": is_open, "total": spec["total"]}
        works += ["feed_api"] if is_open else []
    works += ["structured_data"] if spec["data"] == "jsonld" else []
    works += ["embedded_json"] if spec["data"] == "state" else []
    works += ["html"] if spec["render"] == "server" else []
    works.append("browser")
    if spec["data"] == "api":
        truth["api"] = {
            "path": site.api,
            "open": allowed(rules, site.api),
            "shown": spec["inline"] and spec["render"] != "server",
        }

    truth["sitemap"] = _sitemap(site, rules)
    # a detail page of a drawn site is drawn too: the sitemap helps a browser only
    readable = truth["sitemap"]["state"] in ("urls", "index")
    by_sitemap = readable and allowed(rules, site.detail_path(2))
    more = "none"
    if spec["paging"] == "pages":
        next_page = f"{site.list_path}?page=2"
        more = "links" if allowed(rules, next_page) else "forbidden"
    elif spec["paging"] in ("scroll", "cursor"):
        more = "script"
    careful = works[0] == "browser" or managed
    truth |= {
        "verdicts": ["caution"] if careful else ["good"],
        "works": works,
        "shown": _shown(spec),
        "more": more,
        "way_shown": spec["render"] == "server",
        "by_sitemap": by_sitemap,
        "per_page": 1 if spec["kind"] == "detail" else min(spec["per_page"], spec["total"]),
        "requests": _requests(spec, more, by_sitemap, feed),
    }
    if spec["trap"] in ("limit3", "limit10"):
        truth["limit"] = int(spec["trap"].removeprefix("limit"))
    if spec["data"] == "state" and spec["state"] in FRAMEWORK and not truth["platform"]:
        truth["framework"] = FRAMEWORK[spec["state"]]
    return truth
