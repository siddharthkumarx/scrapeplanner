"""Turn detector findings into a plan: methods cheapest first, rate, estimate, risks.

Every number the planner prints is either measured (counts from the page,
the sitemap or a feed) or derived from a stated rule below. The rules:

* polite delay = max(1 s, the --delay option, robots crawl-delay, robots
  request-rate); 5 s when a bot-management vendor is in front of the site or
  the site answered 429 during the run;
* request estimate = pages needed for N items at the method's page size, plus
  the sitemap files needed to discover detail pages;
* time = requests x delay, one request at a time.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit

from scrapeplanner import config
from scrapeplanner.detectors.rendering import (
    SECONDARY_TYPES,
    data_blobs,
    nothing_seen,
    own_count,
    record_types,
)
from scrapeplanner.models import (
    METHOD_LABELS,
    PLATFORM_LABELS,
    VENDOR_LABELS,
    AntiBotReport,
    EmbeddedBlob,
    EmbeddedStateReport,
    FeedCandidate,
    FeedsReport,
    FitVerdict,
    ListingReport,
    MethodName,
    MethodPlan,
    PageInfo,
    Plan,
    PlatformReport,
    RatePlan,
    RenderingReport,
    RobotsReport,
    SitemapReport,
    StopInfo,
    StructuredDataReport,
    platform_label,
)

BOT_MANAGED_DELAY = 5.0
BOT_MANAGED_DAILY_CAP = 5_000
STALE_SITEMAP_DAYS = 365
_FEED_RANK = {
    "greenhouse_api": 0,
    "lever_api": 0,
    "ashby_api": 0,
    "ckan_api": 0,
    "socrata_api": 0,
    "shopify_products_json": 0,
    "woo_store_api": 1,
    "wp_rest": 2,
    "json_feed": 3,
    "rss": 4,
    "atom": 5,
    "json_link": 6,
    "shopify_product_js": 7,
}


@dataclass
class Findings:
    page: PageInfo
    robots: RobotsReport
    sitemap: SitemapReport
    platform: PlatformReport
    antibot: AntiBotReport
    structured: StructuredDataReport
    embedded: EmbeddedStateReport
    rendering: RenderingReport
    feeds: FeedsReport
    stopped: StopInfo | None
    items: int
    base_delay: float
    today: date
    file: str = ""
    """What the address is when it is no web page and no data: "a PDF document"."""
    cut: bool = False
    """The page is larger than the size cap: only its first part was read."""
    advice: str = ""
    """What to do next when nothing could be read (address.network_problem)."""
    listing: ListingReport = field(default_factory=ListingReport)
    """The records in the raw HTML; not ``checked`` for a run stored before 0.2.2."""
    allowed: Callable[[str], bool] = lambda _url: True
    """robots.txt for any address the plan names."""
    differs: list[str] = field(default_factory=list)
    """Who gets another page at this address: ``phone``, ``language``."""


def bot_managed_vendors(antibot: AntiBotReport) -> list[str]:
    """Vendors whose bot management (not just a CDN) is in front of the site."""
    return [hit.vendor for hit in antibot.vendors if hit.bot_management]


def _rate(f: Findings) -> RatePlan:
    delay = max(1.0, f.base_delay)
    reasons = [f"default {delay:g}s between requests"]
    if f.robots.crawl_delay and f.robots.crawl_delay > delay:
        delay = f.robots.crawl_delay
        reasons = [f"robots.txt crawl-delay {delay:g}s"]
    if f.robots.request_rate:
        requests, _, seconds = f.robots.request_rate.rstrip("s").partition("/")
        if requests.isdigit() and seconds.isdigit() and int(requests) > 0:
            per = int(seconds) / int(requests)
            if per > delay:
                delay = per
                reasons = [f"robots.txt request-rate {f.robots.request_rate}"]
    cap = None
    managed = bot_managed_vendors(f.antibot)
    if managed and delay < BOT_MANAGED_DELAY:
        delay = BOT_MANAGED_DELAY
        cap = BOT_MANAGED_DAILY_CAP
        names = ", ".join(VENDOR_LABELS[name] for name in managed)
        reasons = [f"{names} bot management in front of the site: slow and capped"]
    elif managed:
        cap = BOT_MANAGED_DAILY_CAP
    if f.stopped is not None and f.stopped.reason == "rate_limited" and delay < BOT_MANAGED_DELAY:
        delay = BOT_MANAGED_DELAY
        reasons = [f"the site answered 429 during this run at {max(1.0, f.base_delay):g}s spacing"]
    return RatePlan(
        delay_seconds=delay, concurrency=1, max_requests_per_day=cap, reason="; ".join(reasons)
    )


def _hours(requests: int | None, delay: float) -> float | None:
    if requests is None:
        return None
    return round(requests * delay / 3600, 2)


def _no_use(sitemap: SitemapReport) -> bool:
    guessed = sitemap.guess and not sitemap.record_urls
    return sitemap.broken or sitemap.other_host is not None or guessed


def _detail_pages(f: Findings) -> list[str]:
    """Pages of single records that the sitemap leads to and robots.txt allows."""
    sitemap = f.sitemap
    source = sitemap.child or sitemap
    if _no_use(source) or source.kind != "urlset" or not source.url_count:
        return []
    if source.record_urls == 0:
        return []  # /about, /contact: pages of the site, not its records
    return [url for url in _others(f, source) if f.allowed(url)][:3]


def _others(f: Findings, source: SitemapReport) -> list[str]:
    """The addresses the sitemap was seen to list, without the page itself."""
    found = source.record_samples or source.sample_urls
    return [url for url in found if url not in (f.page.url, f.page.final_url)]


def _covers(reach: int, items: int) -> str | None:
    """For the first screen, when the sitemap lists fewer records than were asked for."""
    return f"the {reach:,} records its sitemap lists" if 1 < reach < items else None


def _discovery(f: Findings, items: int) -> tuple[int, int, str]:
    """(records within reach, requests needed to find their pages, a description)."""
    sitemap = f.sitemap
    source = sitemap.child or sitemap
    per_file = source.url_count if source.kind == "urlset" and not _no_use(source) else None
    if per_file and source.record_urls == 0:
        return items, 0, "URLs from listing pages: its sitemap lists other pages, not the records"
    if per_file and source.record_urls:
        per_file = source.record_urls
    if per_file and (_detail_pages(f) or not f.listing.checked):
        if sitemap.kind == "sitemapindex":
            total = per_file * max(1, sitemap.child_sitemaps or 1)
            files = min(math.ceil(items / per_file), max(1, sitemap.child_sitemaps or 1)) + 1
        else:
            total, files = per_file, 1
        reach = items if source.truncated else min(items, total)
        return reach, files, f"URLs from the sitemap (~{per_file:,} per file)"
    if per_file and _others(f, source):
        return items, 0, "robots.txt disallows the pages its sitemap lists"
    return items, 0, "URLs from listing pages (count not measured)"


_WHOLE_COUNT_FEEDS = frozenset(
    {"greenhouse_api", "lever_api", "ashby_api", "ckan_api", "socrata_api"}
)
"""Feeds whose answer is the whole set: zero records there means zero records exist."""


def _empty(feed: FeedCandidate) -> bool:
    """A feed that answered with no records (an empty products.json, posts API or RSS) is no
    source for the site's data; a job board or catalog that reports zero is the truth."""
    return feed.items_seen == 0 and feed.kind not in _WHOLE_COUNT_FEEDS


def _not_shown(feed: FeedCandidate, listing: ListingReport) -> bool:
    """A WordPress site answers with its blog posts whatever the page shows: without a sign
    that this page shows posts, they are no source for it."""
    return feed.kind == "wp_rest" and feed.matches_page is None and listing.checked


def _best_feed(feeds: FeedsReport, listing: ListingReport) -> FeedCandidate | None:
    ok = [
        c
        for c in feeds.candidates
        if c.status == "ok"
        and not _empty(c)
        and c.matches_page is not False
        and not _not_shown(c, listing)
    ]
    ok.sort(key=lambda c: _FEED_RANK.get(c.kind, 99))
    return ok[0] if ok else None


_WHOLE_SHOP = re.compile(
    r"^(?:/[a-z]{2}(?:-[a-z]{2})?)?/?(?:shop|store|products|collections/all)?/?$"
)


def _is_part(f: Findings) -> bool:
    """The page is one category of a shop."""
    path = urlsplit(f.page.final_url or f.page.url).path.lower()
    return f.listing.page == "list" and not _WHOLE_SHOP.match(path)


def _second(url: str) -> str:
    """An address of the plan as it will be asked for: ``?page={page}`` -> ``?page=2``."""
    return re.sub(r"\{\w+\}", "2", url)


def _feed_method(f: Findings, items: int, delay: float) -> MethodPlan:
    feed = _best_feed(f.feeds, f.listing)
    if feed is None:
        tried = [c for c in f.feeds.candidates if c.status != "linked"]
        summary = "no public feed answered" if tried else "no public feed found"
        if any(c.status == "ok" and _empty(c) for c in f.feeds.candidates):
            summary = "a public feed answered, with no records"
        for other in f.feeds.candidates:
            if other.status == "ok" and other.matches_page is False:
                held = f"{other.total_items or other.items_seen or 0:,}"
                summary = f"a public feed answered: its {held} records are not those of this page"
            elif other.status == "ok" and not _empty(other) and _not_shown(other, f.listing):
                held = f"{other.total_items or other.items_seen or 0:,}"
                summary = f"the site's posts API answered ({held} posts): the page shows no posts"
        if any(c.status == "skipped_robots" for c in f.feeds.candidates):
            summary += " (some disallowed by robots.txt)"
        return MethodPlan(name="feed_api", usable=False, summary=summary)
    notes: list[str] = []
    partial = False
    urls = [feed.url]
    if feed.kind in ("shopify_products_json", "woo_store_api") and _is_part(f):
        notes.append("the feed holds the whole shop, not only what this page lists")
    if feed.kind == "shopify_products_json":
        seen = feed.items_seen or 0
        if seen < (feed.page_size or 250):
            est = 1
            notes.append(f"the store lists {seen} products: one request returns all of them")
        else:
            est = math.ceil(items / (feed.page_size or 250))
        urls = [feed.url.split("?")[0] + "?limit=250&page={page}"]
        summary = "Shopify /products.json: products, variants, prices, images"
    elif feed.kind in ("woo_store_api", "wp_rest"):
        size = feed.page_size or 100
        wanted = min(items, feed.total_items) if feed.total_items is not None else items
        est = max(1, math.ceil(wanted / size))
        if feed.total_items is not None:
            notes.append(f"endpoint reports {feed.total_items} records in total")
        base = feed.url.split("?")[0]
        urls = [f"{base}?per_page={size}&page={{page}}"]
        summary = (
            "WooCommerce Store API: products with prices and stock"
            if feed.kind == "woo_store_api"
            else "WordPress REST API: posts"
        )
    elif feed.kind in ("greenhouse_api", "lever_api", "ashby_api") and feed.total_items is None:
        size = feed.page_size or 100
        est = max(1, math.ceil(items / size))
        urls = [feed.url.split("&limit=")[0] + f"&limit={size}&skip={{offset}}"]
        notes.append(f"{size} postings per request; page with &skip=")
        summary = "Lever postings API: open jobs with their fields"
    elif feed.kind in ("greenhouse_api", "lever_api", "ashby_api"):
        est = 1
        total = feed.total_items or 0
        notes.append(f"one request returns all {total} open jobs; the board lists no more")
        name = {"greenhouse_api": "Greenhouse", "lever_api": "Lever", "ashby_api": "Ashby"}
        summary = f"{name[feed.kind]} job-board API: every open job with its fields"
    elif feed.kind == "socrata_api":
        size = feed.page_size or 100
        wanted = min(items, feed.total_items) if feed.total_items is not None else items
        est = max(1, math.ceil(wanted / size))
        if feed.total_items is not None:
            notes.append(f"the catalog reports {feed.total_items:,} datasets in total")
        base = feed.url.split("?")[0]
        urls = [f"{base}?only=datasets&limit={size}&offset={{offset}}"]
        summary = "Socrata catalog API: dataset metadata and links"
    elif feed.kind == "ckan_api":
        size = feed.page_size or 1000
        wanted = min(items, feed.total_items) if feed.total_items is not None else items
        est = max(1, math.ceil(wanted / size))
        if feed.total_items is not None:
            notes.append(f"the catalog reports {feed.total_items:,} datasets in total")
        base = feed.url.split("?")[0]
        urls = [f"{base}?rows={size}&start={{offset}}"]
        summary = "CKAN API (package_search): dataset metadata and resource links"
    elif feed.kind == "shopify_product_js":
        reach, discovery, how = _discovery(f, items)
        est = reach + discovery
        notes.append(f"one request per product; {how}")
        summary = "Shopify /products/<handle>.js per product"
    elif feed.kind == "json_link" and feed.items_seen:
        total = feed.total_items or feed.items_seen
        est = math.ceil(min(items, total) / feed.items_seen)
        notes.append(f"one request returned {feed.items_seen:,} of {total:,} records")
        if est > 1:
            notes.append("how to ask for the next ones is not in the answer: see the site's docs")
        summary = "JSON with the records in it"
    elif feed.kind == "json_link":
        est = 1
        partial = True
        notes.append("no list of records was recognised in this answer: open it and look")
        summary = "a JSON address"
    else:
        est = 1
        partial = (feed.items_seen or 0) < items
        notes.append(
            f"a feed returns only its latest {feed.items_seen or 0} entries; poll it for new ones"
        )
        summary = f"{feed.kind.replace('_', ' ')} feed"
    if any(not f.allowed(_second(url)) for url in urls):
        # what a page of the feed holds is allowed, its next pages are not
        size = feed.page_size or feed.items_seen or 1
        partial, urls = est > 1, [feed.url]
        if est > 1:
            est = 1
            notes.append(
                f"robots.txt disallows the addresses of its next pages: the first {size:,} only"
            )
    whole = feed.total_items
    if whole is None and (feed.items_seen or 0) < (feed.page_size or 0):
        whole = feed.items_seen  # one answer, and not a full one
    covers = None
    if whole is not None and whole < items and not partial:
        covers = f"all {whole:,} records" if whole != 1 else "the one record"
    return MethodPlan(
        partial=partial,
        covers=covers,
        name="feed_api",
        usable=True,
        summary=summary,
        urls=urls,
        fields=feed.fields,
        est_requests=est,
        est_hours=_hours(est, delay),
        notes=notes,
    )


def _per_page_method(
    name: MethodName,
    f: Findings,
    items: int,
    delay: float,
    per_page: int,
    summary: str,
    fields: list[str],
    notes: list[str],
) -> MethodPlan:
    page = f.page.final_url or f.page.url
    partial = False
    covers = None
    if per_page > 1:
        est, urls, partial, how = _list_pages(f, items, per_page)
        notes = [*notes, *how]
        if f.listing.pages == est and len(urls) == 2:
            covers = f"all {est:,} pages of the list"
    else:
        reach, discovery, words = _discovery(f, items)
        est = reach + discovery
        notes = [*notes, f"one detail page per record; {words}"]
        covers = _covers(reach, items)
        urls = _detail_pages(f) if f.listing.checked else _first_urls(f)
        urls = urls or [page]
    return MethodPlan(
        name=name,
        usable=True,
        summary=summary,
        urls=urls,
        fields=fields,
        est_requests=est,
        est_hours=_hours(est, delay),
        partial=partial,
        covers=covers,
        notes=notes,
    )


def _first_urls(f: Findings) -> list[str]:
    return f.sitemap.child.sample_urls[:3] if f.sitemap.child else f.sitemap.sample_urls[:3]


def _list_pages(f: Findings, items: int, per_page: int) -> tuple[int, list[str], bool, list[str]]:
    """(requests, addresses, only a part, notes) for a list with ``per_page`` records on the
    analysed page: by its links, else record by record from the sitemap, else this page."""
    page = f.page.final_url or f.page.url
    est = math.ceil(items / per_page)
    counted = f"{per_page} records on the analysed page"
    onward = f.listing.next_url
    why = ""
    if f.listing.login_for_more:
        why = f'the page says "{f.listing.login_for_more}"'
        return 1, [page], per_page < items, [f"{counted}, and no more: {why}"]
    if onward and not f.allowed(onward):
        why = "robots.txt disallows the next page of the list"
    elif not onward and f.listing.more:
        why = f"the list loads more by script ({f.listing.more})"
    if not why:
        pages = f"{counted}: about {est} listing {'page' if est == 1 else 'pages'}"
        ends = f.listing.pages is not None and f.listing.pages < est
        if ends:
            est = f.listing.pages or est
            pages = f"{counted}; its pager ends at page {est}: {est} listing pages in all"
        if onward:
            return est, [page, onward], False, [pages]
        if f.listing.checked and not ends:
            pages = f"{counted}, and no link to a next page: these may be all of them"
            if est > 1:
                pages += f"; if not, {items:,} would take about {est:,} such pages"
        return est, [page], False, [pages]
    details = _detail_pages(f)
    if details:
        reach, discovery, words = _discovery(f, items)
        note = f"{counted}; {why}: one request per record instead, {words}"
        return reach + discovery, details, False, [note]
    notes = [f"{counted}, and no more: {why}"]
    if f.listing.api and f.allowed(f.listing.api):
        notes.append(f"the page's own script asks {f.listing.api} for data: look there for more")
    return 1, [page], per_page < items, notes


def _structured_method(f: Findings, items: int, delay: float) -> MethodPlan:
    s = f.structured
    if not s.items:
        others = f" (only {', '.join(sorted(s.types))})" if s.types else ""
        return MethodPlan(
            name="structured_data",
            usable=False,
            summary=f"no schema.org records on this page{others}",
        )
    good = record_types(s, f.listing)
    if not good:
        held = ", ".join(f"{own_count(item)} {item.type}" for item in s.items[:3])
        whose = f"the {f.listing.records} records" if f.listing.records else "the list"
        return MethodPlan(
            name="structured_data",
            usable=False,
            summary=f"it holds {held}: not {whose} of this page",
        )
    listed = [item for item in s.items if item.type in good]
    top = listed[0]
    records = [item for item in listed if item.type not in ("ItemList", "OfferCatalog")]
    # The page's own records first: a product page carries one Product and several Review
    # items; the Product is the record, the reviews belong to it.
    primary = [item for item in records if item.type not in SECONDARY_TYPES]
    records = primary or records
    groups = [item for item in records if item.type == "ProductGroup" and own_count(item)]
    records = groups or records  # a group's variants are one product
    per_page = max((own_count(item) for item in records), default=1)
    if records and (top.type in ("ItemList", "OfferCatalog") or primary):
        top = max(records, key=own_count)
    elif top.entries:
        per_page = max(per_page, top.entries)
    if f.listing.page == "record":
        per_page = 1
    count = top.entries if top.entries and not records else own_count(top) or top.count
    summary = f"{top.type} in {top.source} ({count} on the page)"
    return _per_page_method(
        "structured_data", f, items, delay, max(1, per_page), summary, top.fields, []
    )


def _inline(f: Findings) -> list[EmbeddedBlob]:
    """The inline state a plan can use, the best first: beside a list, a state with a few of
    its records is a teaser or a slider."""
    blobs = data_blobs(f.embedded)
    if f.listing.page == "list" and blobs and blobs[0].records is not None:
        blobs = [b for b in blobs if (b.records or 0) >= f.listing.records / 2]
    return blobs


def _embedded_method(f: Findings, items: int, delay: float) -> MethodPlan:
    blobs = _inline(f)
    if not blobs:
        summary = "no data in the page's scripts"
        if any(b.bytes >= 5_000 for b in f.embedded.blobs):
            summary = "the page's scripts hold settings or a widget, not the records"
        return MethodPlan(name="embedded_json", usable=False, summary=summary)
    blob = blobs[0]
    notes = []
    if blob.kind == "next_data":
        notes.append("buildId changes on every deploy; read it from the page, never hard-code it")
    if blob.kind == "next_flight":
        notes.append("React Server Components payload: a custom parser is needed")
    if blob.kind in ("nuxt_data",):
        notes.append("Nuxt 3 devalue format: decode the array references before use")
    summary = f"{blob.locator} ({blob.bytes:,} bytes)"
    per_page = blob.records or 1
    if f.listing.page == "record":
        per_page = 1
    return _per_page_method("embedded_json", f, items, delay, per_page, summary, blob.keys, notes)


def _html_before_inline(f: Findings, methods: list[MethodPlan]) -> bool:
    """A React Server Components payload is React's own wire format, not a data contract:
    on a page rendered on the server, its HTML carries the same records and its selectors
    come first (the battle of 9 Dec 2026 read the HTML of every such page). So it is with
    JSON in an attribute, or in a string that no name holds, where the raw HTML shows as many
    records: it is one element's own input, and on 26 Dec 2026 it had pushed aside HTML plans
    that the battle had found right. With more records than the HTML it stays first."""
    blobs = _inline(f)
    if not blobs:
        return False
    own_input = blobs[0].kind == "json_attribute" or blobs[0].locator == "JSON.parse"
    shown = f.listing.page == "record" or (
        f.listing.page == "list" and (blobs[0].records or 0) <= f.listing.records
    )
    html = next((m for m in methods if m.name == "html"), None)
    return (
        (blobs[0].kind == "next_flight" or (own_input and shown))
        and f.rendering.verdict == "raw_html"
        and html is not None
        and html.usable
    )


def _html_method(f: Findings, items: int, delay: float) -> MethodPlan:
    unsure = f.rendering.verdict == "unknown" and nothing_seen(f.listing)
    if not f.page.fetched or (f.rendering.verdict in ("unknown", "browser_likely") and not unsure):
        reason = "little content without JavaScript"
        if f.listing.blank_field:
            reason = f"every record in the raw HTML has an empty {f.listing.blank_field}"
        elif f.listing.empty or f.listing.frame:
            reason = "the records are not in the raw HTML"
        return MethodPlan(name="html", usable=False, summary=reason)
    if f.listing.blank_field or (f.listing.empty and not f.listing.records):
        return MethodPlan(name="html", usable=False, summary="the records are not in the raw HTML")
    per_page = f.listing.records if f.listing.page == "list" else 1
    summary = f"CSS selectors on server-rendered HTML ({f.rendering.text_chars:,} chars of text)"
    if per_page > 1:
        summary = f"CSS selectors on server-rendered HTML ({f.listing.selector})"
    plan = _per_page_method("html", f, items, delay, per_page, summary, [], [])
    plan.notes.append("breaks when the site changes its layout")
    return plan


def _browser_method(f: Findings, items: int, delay: float, needed: bool) -> MethodPlan:
    if not needed:
        served = f.page.fetched and (f.page.status or 0) < 400
        summary = (
            "not known: look for the records in the page's source first"
            if served
            and f.page.wall is None
            and nothing_seen(f.listing)
            and f.rendering.verdict == "unknown"
            else "not needed: data is available without JavaScript"
            if served and f.page.wall is None
            else "the page was not read"
            if not f.page.fetched
            else f"page not served (HTTP {f.page.status})"
            if not served
            else "the records are not on this page"
        )
        return MethodPlan(name="browser", usable=False, summary=summary)
    est: int | None = None
    how = "how many records one load shows is not known from the raw page"
    if f.listing.next_url and f.listing.pages and f.allowed(f.listing.next_url):
        est = min(items, f.listing.pages)
        how = f"the pager ends at page {f.listing.pages:,}"
    elif _detail_pages(f) or not f.listing.checked:
        reach, discovery, words = _discovery(f, items)
        est, how = reach + discovery, words
        if f.listing.checked:
            how = f"one page per record; {words}"
    notes = [f"page loads only; each load also fetches scripts and API calls; {how}"]
    api = f.listing.api
    if api and f.allowed(api):
        notes.append(
            f"the page's own script asks {api} for data: open it first; if the records are "
            "there, no browser is needed"
        )
    elif api:
        notes.append(f"the page's own script asks {api} for data; robots.txt disallows it")
    else:
        notes.append("check the browser's network tab first: the page may call a JSON API")
    if f.listing.frame:
        notes.append(f"the page shows {f.listing.frame} in a frame: run scrapeplanner on that")
    return MethodPlan(
        name="browser",
        usable=True,
        summary="render pages in a headless browser (highest cost)",
        urls=[f.page.final_url or f.page.url],
        est_requests=est,
        est_hours=_hours(est, delay),
        notes=notes,
    )


DIFFERS = {
    "phone": "the site can send phones another page: this plan is for the one a computer gets",
    "language": "the page can differ by the reader's language or country: compare it with the "
    "one your browser shows",
}


CHECK_THE_ADDRESS = "Check the address in your browser, then give scrapeplanner the one that works"
ASK_THE_OWNER = "Ask the site owner for permission, an API key or a data export"


WALLS: dict[str, tuple[str, str]] = {
    "not_found": (
        "the site has nothing at this address, although it answered 200",
        CHECK_THE_ADDRESS,
    ),
    "refusal": ("the site refused the page, although it answered 200", ""),
    "login": (
        "the page asks for a login, and scrapeplanner plans public pages only",
        "If the data is yours, ask the site for an export or an API key",
    ),
    "consent": (
        "a consent page stands in front of the records",
        "Open the address in your browser and choose there; if the list then has an address of "
        "its own, give scrapeplanner that one",
    ),
    "country": (
        "the page only asks for a country or a language",
        "Choose yours in your browser, then give scrapeplanner the address you land on",
    ),
    "age": (
        "the page asks for the visitor's age before it shows anything",
        "The records stand behind a question only a person can answer: ask the site for a feed",
    ),
    "queue": (
        "a waiting room stands in front of the page: the site is busy",
        "Come back later; do not ask again and again",
    ),
    "moved": (
        "the page only sends its reader on to another address",
        "Give scrapeplanner that address",
    ),
    "nothing": (
        "nothing that looks like data was found on the page",
        "Open the address in your browser; if you see the records there, give the address of "
        "the page that lists them",
    ),
}
"""What stands where the records should be -> (what it means, what to do next)."""


def _check_first(f: Findings, recommended: MethodName | None) -> str | None:
    """What the raw page could not show, when the plan rests on it."""
    if recommended != "html" or not f.listing.checked:
        return None
    if f.listing.records and f.listing.empty:
        return (
            f"only {f.listing.records} records are in the raw page, and it also has an empty "
            f"{f.listing.empty}. If your browser shows a longer list there, a script draws it and "
            "plain requests will not get it"
        )
    if not nothing_seen(f.listing):
        return None
    if f.listing.frame:
        return (
            f"no list was found in this page, and it shows another one in a frame: run "
            f"scrapeplanner on {f.listing.frame}"
        )
    return (
        "no list and no single record was found in the raw page. If your browser shows records "
        "at this address, a script draws them and plain requests will not get them: search the "
        "page's source (Ctrl+U) for one name you see"
    )


def build_plan(f: Findings) -> Plan:
    items = max(1, f.items)
    rate = _rate(f)
    delay = rate.delay_seconds
    risks: list[str] = []
    steps: list[str] = []
    managed = bot_managed_vendors(f.antibot)

    verdict: FitVerdict = "unknown"
    stop = f.stopped
    page_url = f.page.final_url or f.page.url
    # A challenge anywhere, or a block of the page itself, rules the site out. A plain
    # 403/429 on one optional probe stops the run but the page we already have still counts.
    fatal = stop is not None and (
        stop.reason == "challenge"
        or (
            stop.reason in ("blocked", "rate_limited")
            and (stop.url == page_url or not f.page.fetched or not (f.page.status or 0) < 300)
        )
    )
    unreachable = (
        stop is not None
        and stop.reason == "error"
        and stop.detail.startswith(config.CONNECT_FAILED)
    )
    if unreachable and stop is not None:
        # Nothing was read: not a robots.txt refusal, and no verdict on the site.
        risks.append(f"{stop.detail}; nothing was read, so nothing is known about the site")
    elif f.robots.disallow_all:
        verdict = "not_a_fit"
        risks.append(
            "robots.txt could not be read, so nothing else was asked for "
            f"({f.robots.note or 'error'})"
        )
        steps.append("Try again later: a site whose robots.txt fails is not read at all")
    if not unreachable and f.robots.paths and not f.robots.paths.get(_path(f.page.url), True):
        verdict = "not_a_fit"
        risks.append("robots.txt does not allow this page, so it was not read")
        steps.append(ASK_THE_OWNER)
    if stop is not None and stop.reason == "robots":
        verdict = "not_a_fit"
        risks.append(f"{stop.detail} ({stop.url})")
        steps.append(ASK_THE_OWNER)
    if fatal and stop is not None:
        verdict = "not_a_fit"
        said = stop.detail if "refused" in stop.detail else f"the site refused: {stop.detail}"
        risks.append(f"{said}; the run stopped there ({stop.url})")
        steps.append(
            "Ask the site owner for access, an API key or a data export; "
            "do not try to get past the block"
        )
    elif stop is not None and stop.reason in ("blocked", "rate_limited"):
        risks.append(
            f"the site refused {stop.url} ({stop.detail}); the run stopped there, and a "
            "collector must stop at any 403 or 429 too"
        )
    if f.stopped is not None and f.stopped.reason == "crawl_delay":
        verdict = "not_a_fit"
        risks.append(f.stopped.detail)
        steps.append(ASK_THE_OWNER)

    methods = [
        _feed_method(f, items, delay),
        _structured_method(f, items, delay),
        _embedded_method(f, items, delay),
        _html_method(f, items, delay),
    ]
    if f.page.wall is not None or not f.page.fetched:
        why = "the page was not read" if f.page.wall is None else "the records are not on this page"
        for method in methods:
            method.usable, method.summary = False, why
            method.urls, method.notes = [], []
            method.est_requests = method.est_hours = None
    # the first page of a list is still the page's records; a feed's latest entries are not
    found_any = any(m.usable and (not m.partial or m.name != "feed_api") for m in methods)
    # A page that answered 4xx or 5xx without a block (a 404, a 410) has nothing to render.
    page_served = f.page.fetched and (f.page.status or 0) < 400
    # An empty page, a PDF or an image does not change in a browser either.
    renderable = not f.file and f.rendering.verdict != "unknown"
    browser_needed = page_served and not found_any and renderable and f.page.wall is None
    methods.append(_browser_method(f, items, delay, browser_needed))
    if verdict == "not_a_fit":
        for method in methods:
            method.usable = False
            method.est_requests = None
            method.est_hours = None
    # Cheapest method that reaches all N items; a partial one only if nothing else works.
    for method in methods:  # whatever was said above: the plan names no forbidden address
        method.urls = [url for url in method.urls if f.allowed(_second(url))]
    ranked = methods
    if _html_before_inline(f, methods):
        embedded_plan = next(m for m in methods if m.name == "embedded_json")
        embedded_plan.notes.append("the page is rendered on the server: its HTML comes first")
        ranked = [m for m in methods if m.name != "embedded_json"] + [embedded_plan]
    recommended = next((m.name for m in ranked if m.usable and not m.partial), None)
    if recommended is None:
        partial = sorted(ranked, key=lambda m: m.name == "feed_api")
        recommended = next((m.name for m in partial if m.usable), None)

    doubt = _check_first(f, recommended)
    if verdict != "not_a_fit":
        if not f.page.fetched:
            verdict = "unknown"
            if not unreachable:
                why = f": {stop.detail}" if stop is not None else ""
                risks.append(f"the page could not be fetched{why}; nothing to plan from")
        elif not page_served:
            verdict = "unknown"
            risks.append(f"the page answered HTTP {f.page.status}: there is nothing to plan from")
        elif f.file:
            verdict = "unknown"
            recommended = None
            risks.append(f"this address is {f.file}, not a web page: there is no page to plan")
            steps.append(
                "Give scrapeplanner the page that lists or links such files; a single file is "
                "one download"
            )
        elif f.page.wall is not None:
            what, next_step = WALLS[f.page.wall]
            verdict = "not_a_fit" if f.page.wall == "login" else "unknown"
            recommended = None
            risks.append(f"{what} ({f.page.wall_reason})")
            steps.append(
                f"{next_step}: {f.page.wall_reason}" if f.page.wall == "moved" else next_step
            )
        elif recommended is None:
            verdict = "unknown"
            risks.append("the page is empty: no text, no script, no link; nothing to plan from")
            steps.append("Open the address in a browser: if it is empty there too, try another")
        elif (
            managed
            or recommended == "browser"
            or stop is not None
            or doubt is not None
            or f.listing.login_for_more
        ):
            verdict = "caution"
        else:
            verdict = "good"

    for name in managed:
        hit = next(h for h in f.antibot.vendors if h.vendor == name)
        if hit.status == "present":
            risks.append(
                f"{VENDOR_LABELS[name]} bot management is in front of the site: keep to the "
                "polite rate and stop at the first challenge"
            )
    disallowed = [path for path, ok in f.robots.paths.items() if not ok]
    if disallowed and verdict != "not_a_fit":
        risks.append("robots.txt disallows: " + ", ".join(disallowed[:5]))
    if f.listing.login_for_more and verdict == "caution":
        risks.append(
            "the rest of the list is shown after a login: this plan is for the public part"
        )
    if f.robots.crawl_delay:
        risks.append(f"robots.txt asks for {f.robots.crawl_delay:g}s between requests")
    if f.cut and not f.file:
        size = config.MAX_BODY_BYTES // 1_000_000
        risks.append(f"the page is larger than {size} MB: only its first {size} MB was read")
    stale = _stale(f.sitemap, f.today)
    if stale:
        risks.append(stale)
    if f.platform.trace and verdict in ("good", "caution"):
        risks.append(f"one sign of a platform is not enough to name it ({f.platform.trace})")
    elif f.page.fetched and f.platform.checked and f.platform.name == "unknown":
        risks.append(
            "no known shop or blog system was recognised, so none of their feeds was tried"
        )
    if verdict in ("good", "caution"):
        for who in f.differs:
            risks.append(DIFFERS[who])
    if recommended in ("html", "browser", "embedded_json"):
        risks.append(
            "this method breaks when the site changes its pages: check on every run that no "
            "field comes back empty"
        )
    if f.structured.key_types and any(
        t in ("Review", "JobPosting") for t in f.structured.key_types
    ):
        risks.append("reviews and job posts can name people: collect only the fields you need")
    if any(c.status == "skipped_budget" for c in f.feeds.candidates):
        risks.append("request budget ran out before every feed was probed (see --max-requests)")

    if verdict == "unknown" and f.advice:
        steps.append(f.advice)
    elif verdict == "unknown" and not steps:
        steps.append(CHECK_THE_ADDRESS)
    if verdict in ("good", "caution"):
        if doubt is not None:
            steps.append(f"Check first: {doubt}")
        if recommended == "browser":
            api = f.listing.api
            steps.append(
                f"Try {api} first: the page's own script asks it for data; if the records are "
                "there, no browser is needed"
                if api and f.allowed(api)
                else "Look for a JSON API in the browser's network tab before using a browser"
            )
        steps.append("Check the site's terms of service for data collection and reuse")
        steps.append("Write a starter profile with --profile profile.yaml and review it")
        if recommended == "browser":
            steps.append(
                "This plan needs a browser on your computer, such as Playwright with Chromium; "
                "scrapeplanner itself never opens one"
            )
    if verdict == "caution" and managed:
        steps.append("If you need volume, ask the owner for an API or a feed")

    return Plan(
        verdict=verdict,
        recommended=recommended,
        items=items,
        rate=rate,
        methods=methods,
        check_first=doubt if verdict == "caution" else None,
        risks=risks,
        next_steps=list(dict.fromkeys(steps)),
    )


def _path(url: str) -> str:
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def _stale(sitemap: SitemapReport, today: date) -> str | None:
    newest = sitemap.child.newest_lastmod if sitemap.child else sitemap.newest_lastmod
    if not newest:
        return None
    try:
        age = (today - date.fromisoformat(newest)).days
    except ValueError:
        return None
    if age > STALE_SITEMAP_DAYS:
        return f"sitemap looks stale: newest lastmod is {newest}"
    return None


def describe(platform: PlatformReport) -> str:
    """'Shopify (+ Next.js)', 'unknown', or 'not checked' when no page was analysed."""
    if not platform.checked and platform.name == "unknown":
        return "not checked (no page to analyse)"
    label = PLATFORM_LABELS[platform.name]
    if platform.frameworks:
        return f"{label} (+ {', '.join(platform_label(n) for n in platform.frameworks)})"
    return label


__all__ = ["METHOD_LABELS", "Findings", "bot_managed_vendors", "build_plan", "describe"]
