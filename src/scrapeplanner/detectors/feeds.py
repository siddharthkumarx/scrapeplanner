"""Public feeds and JSON endpoints: which to probe, and whether a response is valid.

``candidates()`` proposes URLs; the analyzer decides how many to request
within the budget; ``evaluate()`` checks a response's shape.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlsplit

from scrapeplanner.html import HtmlDoc
from scrapeplanner.models import FeedCandidate, ListingReport, PlatformReport

SHOPIFY_PAGE_SIZE = 250
WOO_PAGE_SIZE = 100
WP_PAGE_SIZE = 100
CKAN_PAGE_SIZE = 1000
SOCRATA_PAGE_SIZE = 100
LEVER_PAGE_SIZE = 100
MAX_FIELDS = 15

_FEED_TYPES = {
    "application/rss+xml": "rss",
    "application/atom+xml": "atom",
    "application/feed+json": "json_feed",
    "application/json": "json_link",
}
_SHOPIFY_HANDLE = re.compile(r"/products/([a-z0-9][a-z0-9\-_.%]*)", re.IGNORECASE)


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def shopify_handle(doc: HtmlDoc) -> str | None:
    for path in doc.same_site_paths():
        match = _SHOPIFY_HANDLE.search(path)
        if match and not match.group(1).endswith((".js", ".json")):
            return match.group(1)
    return None


_BOARD_PATH = re.compile(r"^/(?:embed/job_board\?for=)?([A-Za-z0-9][A-Za-z0-9._-]*)")
_EMBED_TOKEN = {
    "greenhouse": re.compile(
        r"boards\.greenhouse\.io/embed/job_board(?:/js)?\?for=([A-Za-z0-9._-]+)"
    ),
    "lever": re.compile(r"jobs\.(?:eu\.)?lever\.co/([A-Za-z0-9._-]+)"),
    "ashby": re.compile(r"jobs\.ashbyhq\.com/([A-Za-z0-9._%-]+)"),
}
BOARD_APIS = {
    "greenhouse": ("greenhouse_api", "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"),
    "lever": ("lever_api", "https://api.lever.co/v0/postings/{token}?mode=json&limit=100"),
    "ashby": ("ashby_api", "https://api.ashbyhq.com/posting-api/job-board/{token}"),
}
"""The documented public job-board APIs of each hosted board."""


def job_board_token(
    name: str, page_url: str, doc: HtmlDoc | None, requested_url: str | None = None
) -> tuple[str, str] | None:
    """(feed kind, API URL) for a Greenhouse, Lever or Ashby board, from its URL (the page's,
    else the requested one, when the board redirects to a careers page) or its embed."""
    if name not in BOARD_APIS:
        return None
    token = None
    hosted = ("greenhouse.io", "lever.co", "ashbyhq.com")
    for url in (page_url, requested_url or ""):
        parts = urlsplit(url)
        if token is None and parts.netloc.endswith(hosted):
            match = _BOARD_PATH.match(parts.path)
            token = match.group(1) if match else None
    if token is None and doc is not None:
        match = _EMBED_TOKEN[name].search(doc.html)
        token = match.group(1) if match else None
    if not token:
        return None
    kind, template = BOARD_APIS[name]
    return kind, template.format(token=token)


def candidates(
    platform: PlatformReport,
    doc: HtmlDoc | None,
    page_url: str,
    requested_url: str | None = None,
) -> list[FeedCandidate]:
    """Feeds worth probing, best first. All start as ``linked`` (not requested)."""
    origin = _origin(page_url)
    found: list[FeedCandidate] = []

    def add(kind: str, url: str, note: str | None = None) -> None:
        if all(existing.url != url for existing in found):
            found.append(FeedCandidate(kind=kind, url=url, status="linked", note=note))  # type: ignore[arg-type]

    is_wordpress = platform.name in ("woocommerce", "wordpress") or (
        "wordpress" in platform.frameworks
    )
    if platform.name == "shopify":
        add("shopify_products_json", f"{origin}/products.json?limit={SHOPIFY_PAGE_SIZE}")
        handle = shopify_handle(doc) if doc else None
        if handle:
            add("shopify_product_js", f"{origin}/products/{handle}.js")
    if platform.name == "woocommerce":
        add("woo_store_api", f"{origin}/wp-json/wc/store/v1/products?per_page=1")
    board = job_board_token(platform.name, page_url, doc, requested_url)
    if board is not None:
        add(*board)
    if platform.name == "ckan":
        add("ckan_api", f"{origin}/api/3/action/package_search?rows=1")
    if platform.name == "socrata":
        # Socrata's documented catalog (Discovery) API, served on every portal's domain
        add("socrata_api", f"{origin}/api/catalog/v1?only=datasets&limit=1")
    if doc is not None:
        for link in doc.links:
            if "alternate" not in link.rel.split():
                continue
            kind = _FEED_TYPES.get(link.type)
            if kind and _origin(link.href) == origin:
                # WordPress links each page's own JSON (/wp-json/wp/v2/pages/<id>) and
                # oEmbed data as "alternate"; neither is a feed of records.
                if any(part in link.href for part in ("/comments/feed", "oembed", "/wp-json/")):
                    continue
                add(kind, link.href, note=link.title or None)
    if is_wordpress and platform.name != "woocommerce":
        add("wp_rest", f"{origin}/wp-json/wp/v2/posts?per_page=1")
    return found


def _records(kind: str, data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        key = {"shopify_products_json": "products"}.get(kind, "jobs")
        data = data.get(key)
    return [row for row in data if isinstance(row, dict)][:250] if isinstance(data, list) else []


def _record_link(row: dict[str, Any]) -> str:
    if isinstance(row.get("handle"), str):
        return f"/products/{row['handle']}"
    for key in ("permalink", "link", "hostedUrl", "absolute_url", "jobUrl", "url"):
        if isinstance(value := row.get(key), str):
            try:
                return str(urlsplit(value).path).rstrip("/")
            except ValueError:
                return ""
    return ""


def _record_title(row: dict[str, Any]) -> str:
    for key in ("title", "name", "text"):
        value = row.get(key)
        if isinstance(value, dict):
            value = value.get("rendered")
        if isinstance(value, str):
            return " ".join(re.sub(r"<[^<>]*>|&#?\w+;", " ", value).lower().split())
    return ""


_WP_POSTS = frozenset(("blog", "single-post", "category", "tag", "date", "author"))
_WP_OTHER = re.compile(
    r"(?:^|\s)(?:single-(?!post\b|format)|post-type-archive-|tax-)", re.IGNORECASE
)
_SHOPIFY_PAGES = re.compile(r"^(?:/[a-z]{2}(?:-[a-z]{2})?)?/(?:blogs|pages|policies)/", re.I)
_FRONT = re.compile(r"^(?:/[a-z]{2}(?:-[a-z]{2})?)?/?$", re.IGNORECASE)
_WOO_CLASS = re.compile(r"(?:^|\s)(?:woocommerce|single-product|tax-product)", re.IGNORECASE)


def fits_page(
    kind: str, text: str, doc: HtmlDoc, listing: ListingReport, page_url: str
) -> bool | None:
    """Does the feed hold what the page shows? A site's posts API answers on every page of a
    WordPress site, also where the page shows flats or events. ``None``: not known."""
    classes = str(doc.tree.body.attributes.get("class") or "") if doc.tree.body else ""
    path = urlsplit(page_url).path.rstrip("/")
    if kind == "wp_rest":
        if _WP_OTHER.search(f" {classes}"):
            return False
        if set(classes.lower().split()) & _WP_POSTS:
            return True
    if listing.page == "list":
        found = same_records(kind, text, listing.links, doc.visible_text)
        if found is False and kind == "shopify_products_json" and _FRONT.match(path):
            return None  # the front page lists the shop's sections, the feed its products
        if found is not None or kind != "wp_rest":
            return found
    if kind == "shopify_products_json":
        return False if _SHOPIFY_PAGES.match(f"{path}/") else None
    if kind not in ("woo_store_api", "wp_rest"):
        return None
    if kind == "woo_store_api" and _WOO_CLASS.search(classes):
        return None
    try:
        newest = next(iter(map(_record_link, _records(kind, json.loads(text)))), "")
    except (json.JSONDecodeError, RecursionError):
        return None
    records = [path] if listing.page == "record" else []
    if listing.page == "list":
        records = [urlsplit(link).path.rstrip("/") for link in listing.links]
    if not newest or not records:
        return None
    if newest in records:
        return True
    alike = [address for address in records if address.count("/") == newest.count("/")]
    if not alike:
        return False  # /property/lake-house beside /my-post
    if newest.count("/") < 2:
        return None  # /lake-house beside /my-post: nothing in the address says what it is
    stem = newest.split("/")[1]
    return any(
        (first := address.split("/")[1]) == stem or (first.isdigit() and stem.isdigit())
        for address in alike
    )


def same_records(kind: str, text: str, page_links: list[str], page_text: str) -> bool | None:
    """Does the feed hold the records of the list on the page? A blog's posts API does not
    hold the products its shop page lists. ``None``: it cannot be told from one answer."""
    if kind not in ("shopify_products_json", "woo_store_api", "wp_rest", *_BOARD_KINDS):
        return None
    try:
        rows = _records(kind, json.loads(text))
    except (json.JSONDecodeError, RecursionError):
        return None
    paths = [path for link in page_links if (path := urlsplit(link).path.rstrip("/"))]
    if len(paths) < 3 or not rows:
        return None
    seen = " ".join(page_text.lower().split())
    links = [link for row in rows if (link := _record_link(row))]
    for row in rows:
        title = _record_title(row)
        if len(title) >= 6 and title in seen:
            return True
    if set(links) & set(paths) or any(p.endswith(link) for link in links for p in paths):
        return True
    stems = {link.split("/")[1] for link in links if link.count("/") >= 2}
    if not stems:
        return None  # /my-post/: nothing in the address says what it is
    if any(stem.isdigit() for stem in stems):  # /2026/12/my-post/
        return any(re.match(r"/\d{4}/", path) for path in paths)
    return any(f"/{stem}/" in f"{path}/" for stem in stems for path in paths)


_BOARD_KINDS = ("greenhouse_api", "lever_api", "ashby_api")


def _fields(item: Any) -> list[str]:
    if isinstance(item, dict):
        return [str(key) for key in list(item)[:MAX_FIELDS]]
    return []


def _xml_count(text: str, tag: str) -> int:
    return len(re.findall(rf"<{tag}[\s>]", text))


def evaluate(
    candidate: FeedCandidate,
    status: int,
    content_type: str,
    text: str,
    headers: dict[str, str],
) -> FeedCandidate:
    """Fill status, items and fields from a probe response."""
    result = candidate.model_copy()
    result.http_status = status
    if status in (404, 410):
        result.status = "not_found"
        return result
    if not 200 <= status < 300:
        result.status = "invalid"
        result.note = f"HTTP {status}"
        return result

    kind = candidate.kind
    if kind in ("rss", "atom"):
        tag = "item" if kind == "rss" else "entry"
        count = _xml_count(text, tag)
        if count or "<rss" in text[:500] or "<feed" in text[:500]:
            result.status = "ok"
            result.items_seen = count
            result.page_size = count or None
        else:
            result.status = "invalid"
            result.note = "not an RSS/Atom document"
        return result

    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        result.status = "invalid"
        result.note = f"not JSON ({content_type or 'no content-type'})"
        return result

    lowered = {key.lower(): value for key, value in headers.items()}
    if kind in ("greenhouse_api", "ashby_api"):
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if isinstance(jobs, list):
            result.status = "ok"
            result.items_seen = len(jobs)
            result.total_items = len(jobs)
            result.fields = _fields(jobs[0]) if jobs else []
            result.note = "every open job in one response"
        else:
            result.status = "invalid"
            result.note = "no 'jobs' list"
        return result
    if kind == "lever_api":
        if isinstance(data, list):
            result.status = "ok"
            result.items_seen = len(data)
            result.page_size = LEVER_PAGE_SIZE
            result.fields = _fields(data[0]) if data else []
            if len(data) < LEVER_PAGE_SIZE:
                result.total_items = len(data)
                result.note = "every open posting in one response"
            else:
                result.note = f"{LEVER_PAGE_SIZE} per page; more with &skip="
        else:
            result.status = "invalid"
            result.note = "expected a JSON list"
        return result
    if kind == "socrata_api":
        found = data.get("results") if isinstance(data, dict) else None
        size = data.get("resultSetSize") if isinstance(data, dict) else None
        if isinstance(found, list) and isinstance(size, int):
            result.status = "ok"
            result.items_seen = len(found)
            result.total_items = size
            result.page_size = SOCRATA_PAGE_SIZE
            first = found[0] if found and isinstance(found[0], dict) else {}
            resource = first.get("resource") if isinstance(first.get("resource"), dict) else {}
            result.fields = _fields(resource)
        else:
            result.status = "invalid"
            result.note = "no Socrata catalog result"
        return result
    if kind == "ckan_api":
        found = data.get("result") if isinstance(data, dict) else None
        if isinstance(found, dict) and isinstance(found.get("count"), int):
            result.status = "ok"
            rows = found.get("results")
            result.items_seen = len(rows) if isinstance(rows, list) else 0
            result.total_items = found["count"]
            result.page_size = CKAN_PAGE_SIZE
            result.fields = _fields(rows[0]) if isinstance(rows, list) and rows else []
        else:
            result.status = "invalid"
            result.note = "no CKAN package_search result"
        return result
    if kind == "shopify_products_json":
        products = data.get("products") if isinstance(data, dict) else None
        if isinstance(products, list):
            result.status = "ok"
            result.items_seen = len(products)
            result.page_size = SHOPIFY_PAGE_SIZE
            result.fields = _fields(products[0]) if products else []
            if len(products) < SHOPIFY_PAGE_SIZE:
                result.note = f"whole catalog fits in one page ({len(products)} products)"
        else:
            result.status = "invalid"
            result.note = "no 'products' list"
    elif kind == "shopify_product_js":
        if isinstance(data, dict) and "variants" in data:
            result.status = "ok"
            result.items_seen = 1
            result.fields = _fields(data)
        else:
            result.status = "invalid"
            result.note = "no 'variants' in product JSON"
    elif kind in ("woo_store_api", "wp_rest"):
        if isinstance(data, list):
            result.status = "ok"
            result.items_seen = len(data)
            result.page_size = WOO_PAGE_SIZE if kind == "woo_store_api" else WP_PAGE_SIZE
            result.fields = _fields(data[0]) if data else []
            total = lowered.get("x-wp-total", "")
            if total.isdigit():
                result.total_items = int(total)
        else:
            result.status = "invalid"
            result.note = "expected a JSON list"
    elif kind == "json_feed":
        items = data.get("items") if isinstance(data, dict) else None
        if isinstance(items, list):
            result.status = "ok"
            result.items_seen = len(items)
            result.page_size = len(items) or None
            result.fields = _fields(items[0]) if items else []
        else:
            result.status = "invalid"
            result.note = "no 'items' list"
    else:  # generic JSON link
        result.status = "ok"
        if isinstance(data, list):
            result.items_seen = len(data)
            result.fields = _fields(data[0]) if data else []
        elif rows := _longest_list(data):
            result.items_seen = len(rows)
            result.fields = _fields(rows[0])
            stated = [data[key] for key in _TOTAL_KEYS if type(data.get(key)) is int]
            result.total_items = max((n for n in stated if n >= len(rows)), default=None)
        else:
            result.fields = _fields(data)
    return result


_TOTAL_KEYS = ("total", "count", "totalCount", "total_count", "totalItems", "total_items")


def _longest_list(data: Any) -> list[dict[str, Any]]:
    """The records of an answer such as ``{"items": [...], "total": 900}``."""
    best: list[dict[str, Any]] = []
    level = [data]
    for _ in range(3):
        deeper: list[Any] = []
        for value in level:
            for inner in value.values() if isinstance(value, dict) else ():
                if isinstance(inner, dict):
                    deeper.append(inner)
                elif isinstance(inner, list):
                    rows = [row for row in inner if isinstance(row, dict)]
                    best = max(best, rows, key=len)
        level = deeper[:200]
    return best
