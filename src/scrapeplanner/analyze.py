"""Run one analysis: decide which URLs to request, call the detectors, build the plan.

Request order (each step only if the budget, robots.txt and the block state allow):

1. ``/robots.txt``
2. the target page (redirects followed, each hop counted)
3. one sitemap: from robots.txt, else ``/sitemap.xml``; a hosted job board's or a data
   portal's own API (step 4) comes before it
4. the most promising feed probe for the detected platform
5. one child sitemap, if step 3 found a sitemap index
6. the remaining feed probes, best first
"""

from __future__ import annotations

import os
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from scrapeplanner import __version__, config
from scrapeplanner.address import network_problem, normalize_url
from scrapeplanner.detectors import (
    antibot,
    content,
    embedded,
    feeds,
    listing,
    platform,
    rendering,
    robots,
    structured,
    wall,
)
from scrapeplanner.detectors import sitemaps as sitemap_detector
from scrapeplanner.fetch import (
    BlockedError,
    BudgetExceeded,
    FetchedPage,
    FetchError,
    PoliteFetcher,
    RobotsDisallowed,
    host_key,
    non_public_host,
)
from scrapeplanner.html import HtmlDoc
from scrapeplanner.models import (
    EmbeddedStateReport,
    FeedCandidate,
    FeedsReport,
    ListingReport,
    PageInfo,
    PlatformReport,
    RenderingReport,
    Report,
    SitemapReport,
    StopInfo,
    StructuredDataReport,
    ToolInfo,
)
from scrapeplanner.planner import Findings, build_plan
from scrapeplanner.record import Recorder

MAX_LINKED_FEED_PROBES = 2
NOTHING = "nothing"
"""``page.wall`` of a page without anything on it that looks like data."""
WHOLE_SET_FEEDS = frozenset({"greenhouse_api", "lever_api", "ashby_api", "ckan_api", "socrata_api"})
"""Platform APIs that answer with the whole set of records (every open job, the catalog)."""
_CHILD_HINTS = {
    "commerce": ("sitemap_products", "product-sitemap", "products", "product", "catalog"),
    "jobs": ("job", "career", "position"),
    "articles": ("post", "article", "news", "story"),
}


def _catalog_answered(probed: list[FeedCandidate]) -> bool:
    return any(
        c.kind == "shopify_products_json" and c.status == "ok" and (c.items_seen or 0) > 0
        for c in probed
    )


@dataclass
class Options:
    items: int = config.DEFAULT_ITEMS
    max_requests: int = config.MAX_REQUESTS
    delay: float = config.DELAY_SECONDS
    timeout: float = config.TIMEOUT_SECONDS
    record_dir: Path | None = None


PROXY_VARIABLES = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY")


def _proxy_note() -> str:
    """Said only where it can matter: a proxy is set, and this tool does not use one."""
    if not any(os.environ.get(n) or os.environ.get(n.lower()) for n in PROXY_VARIABLES):
        return ""
    return (
        ". A proxy is set on this computer and scrapeplanner connects directly, without it: if"
        " every connection must use the proxy, run it where a direct one works"
    )


def _other_host(report: SitemapReport, base: str) -> str | None:
    """The host of the sitemap's addresses when none of them is on this site."""
    own = (urlsplit(base).hostname or "").removeprefix("www.")
    hosts = [
        (urlsplit(url).hostname or "").removeprefix("www.")
        for url in report.sample_urls
        if host_key(url)
    ]
    for host in hosts:
        if host == own or host.endswith(f".{own}") or own.endswith(f".{host}"):
            return None
    return hosts[0] if hosts else None


def _differs(page: FetchedPage, doc: HtmlDoc) -> list[str]:
    """Who gets another page at the same address, as the answer itself says."""
    vary = {part.strip().lower() for part in page.headers.get("vary", "").split(",")}
    found = []
    if "user-agent" in vary or any(
        link.rel == "alternate" and "max-width" in link.media for link in doc.links
    ):
        found.append("phone")
    if "accept-language" in vary:
        found.append("language")
    return found


def _child_hints(
    platform_report: PlatformReport, key_types: list[str], records: list[str]
) -> tuple[str, ...]:
    """What the name of the sitemap with the records can say: the first part of the records'
    own addresses (/recipes/...), else what the shop or the page's data is about."""
    kinds = Counter(kind for url in records if (kind := sitemap_detector.kind_of(url)))
    common = kinds.most_common(1)[0][0] if kinds else (0, "")
    stem = common[1].rstrip("s") if common[0] > 1 else ""
    if len(stem) > 6:  # /properties/ and property-sitemap.xml
        stem = stem[:-2]
    own = (stem,) if len(stem) >= 3 else ()
    if platform_report.name in ("shopify", "woocommerce", "magento", "bigcommerce"):
        return (*_CHILD_HINTS["commerce"], *own)
    if "JobPosting" in key_types:
        return (*own, *_CHILD_HINTS["jobs"])
    if any("Article" in name or name == "BlogPosting" for name in key_types):
        return (*own, *_CHILD_HINTS["articles"])
    if any("Product" in name for name in key_types):
        return (*own, *_CHILD_HINTS["commerce"])
    return own


class _Run:
    def __init__(self, url: str, options: Options, fetcher: PoliteFetcher) -> None:
        self.url = url
        self.options = options
        self.fetcher = fetcher
        self.page_info = PageInfo(url=url)
        self.page: FetchedPage | None = None
        self.doc: HtmlDoc | None = None
        self.error: StopInfo | None = None
        self.content: content.Content | None = None
        """What a served page is: a web page, data, or a file."""
        self.advice = ""
        """What to do next when nothing could be read."""
        self.listing = ListingReport()

    def get(self, url: str, purpose: str) -> FetchedPage | None:
        """Fetch, translating refusals into ``None`` (they are already logged)."""
        try:
            return self.fetcher.fetch(url, purpose)
        except FetchError:
            return None
        except httpx.HTTPError as exc:
            if purpose == "page":
                what, self.advice = network_problem(exc, url, self.options.timeout)
                self.error = StopInfo(reason="error", url=url, detail=what)
            return None

    # -- steps ------------------------------------------------------------

    def fetch_page(self) -> None:
        try:
            state = self.fetcher.load_robots(self.url)
        except (FetchError, httpx.HTTPError):
            return
        if state.advice:
            self.advice = state.advice
        if state.unreachable:
            # No connection at all: nothing was read, so nothing is disallowed either.
            self.advice += _proxy_note()
            self.error = StopInfo(
                reason="error",
                url=state.url,
                detail=f"{config.CONNECT_FAILED} to {host_key(self.url)}: {state.note}"[:300],
            )
            return
        page = self.get(self.url, "page")
        if page is None:
            hop = next((x for x in reversed(self.fetcher.skipped) if x.purpose == "page"), None)
            if hop is not None and hop.reason == "robots" and hop.url != self.url:
                self.error = StopInfo(
                    reason="robots",
                    url=hop.url,
                    detail="the page sends its reader on to an address that robots.txt disallows",
                )
            return
        if page.bad_redirect is not None or page.too_many_redirects:
            why = "to a malformed address" if page.bad_redirect else "in circles or too many times"
            self.error = StopInfo(reason="error", url=self.url, detail=f"the page redirects {why}")
            return
        self.page = page
        info = self.page_info
        info.fetched = True
        info.final_url = page.final_url
        info.status = page.status
        info.content_type = page.content_type or None
        info.bytes = len(page.body)
        if page.ok:
            self.content = content.classify(page.content_type, page.body, page.text)
        if self.content is not None and self.content.kind == "html":
            self.doc = HtmlDoc(page.text, page.final_url)
            info.title = self.doc.title
            info.lang = self.doc.lang

    @property
    def base(self) -> str:
        return self.page_info.final_url or self.url

    def record_addresses(self) -> list[str]:
        """Addresses of single records, as far as the page shows them: its own, or those its
        list leads to on this site."""
        if self.listing.page == "record":
            return [self.base]
        own = host_key(self.base)
        return [link for link in self.listing.links if host_key(link) == own]

    def fetch_sitemap(self, hints: tuple[str, ...]) -> tuple[SitemapReport, list[str]]:
        origin = host_key(self.base)
        robots_state = self.fetcher.robots.get(origin)
        listed: list[str] = []
        if robots_state is not None and robots_state.parser is not None:
            listed = [str(url) for url in robots_state.parser.sitemaps]
        same_host = [url for url in listed if host_key(url) == origin]
        if same_host or listed:
            url, source = sitemap_detector.pick_listed(same_host or listed, hints), "robots"
        else:
            url, source = f"{origin}/sitemap.xml", "default"
        report = SitemapReport(url=url, source=source)  # type: ignore[arg-type]
        page = self.get(url, "sitemap")
        if page is None:
            report.note = self._why_skipped(url) or "not fetched"
            return report, []
        return self._parse_sitemap(report, page)

    def _parse_sitemap(
        self, report: SitemapReport, page: FetchedPage
    ) -> tuple[SitemapReport, list[str]]:
        report.fetched = True
        report.status = page.status
        if not page.ok:
            report.note = f"HTTP {page.status}"
            return report, []
        tally = sitemap_detector.Tally()
        parsed, children = sitemap_detector.parse(page.body, truncated=page.truncated, tally=tally)
        if parsed.kind == "urlset" and (like := tally.like(self.record_addresses())):
            parsed.record_urls, parsed.record_samples = like
        parsed.other_host = _other_host(parsed, self.base)
        if parsed.other_host:
            parsed.note = f"its addresses are on another host ({parsed.other_host})"
        merged = parsed.model_copy(
            update={
                "url": report.url,
                "source": report.source,
                "fetched": True,
                "status": page.status,
            }
        )
        return merged, children

    def own_feed(self) -> FeedCandidate | None:
        """The address itself answers with data (JSON, RSS, Atom): read what was served."""
        kinds = {"json": "json_link", "rss": "rss", "atom": "atom"}
        if self.page is None or self.content is None or self.content.kind not in kinds:
            return None
        candidate = FeedCandidate(
            kind=kinds[self.content.kind],  # type: ignore[arg-type]
            url=self.page.final_url,
            status="linked",
            note="the address given",
        )
        page = self.page
        return feeds.evaluate(
            candidate, page.status, page.content_type, page.text, dict(page.headers)
        )

    def fetch_child_sitemap(
        self, report: SitemapReport, children: list[str], hints: tuple[str, ...]
    ) -> None:
        picked = sitemap_detector.pick_child(children, hints)
        if picked is None:
            return
        child_url, sure = picked
        child = SitemapReport(url=child_url, source=report.source)
        page = self.get(child_url, "sitemap-child")
        if page is None:
            child.note = self._why_skipped(child_url) or "not fetched"
        else:
            child, _ = self._parse_sitemap(child, page)
        child.guess = not sure
        report.child = child

    def probe(self, candidate: FeedCandidate) -> FeedCandidate:
        try:
            page = self.fetcher.fetch(candidate.url, f"feed:{candidate.kind}")
        except RobotsDisallowed:
            return candidate.model_copy(update={"status": "skipped_robots"})
        except BudgetExceeded:
            return candidate.model_copy(update={"status": "skipped_budget"})
        except BlockedError:
            return candidate.model_copy(update={"status": "blocked"})
        except httpx.HTTPError as exc:
            return candidate.model_copy(
                update={"status": "invalid", "note": f"{type(exc).__name__}"}
            )
        result = feeds.evaluate(
            candidate, page.status, page.content_type, page.text, dict(page.headers)
        )
        if self.fetcher.stopped is not None and self.fetcher.stopped.url == page.final_url:
            result.status = "blocked"
        elif page.truncated and result.status == "invalid":
            result.note = "response larger than the 5 MB cap; not parsed"
        if result.status == "ok" and self.doc is not None:
            result.matches_page = feeds.fits_page(
                result.kind, page.text, self.doc, self.listing, self.base
            )
        return result

    def look_for_wall(self, *, records: bool) -> None:
        """A login form, a refusal or a "not found" in place of the page: name it, and ask
        the site for nothing more."""
        if self.doc is None or self.fetcher.stopped is not None:
            return
        found = wall.detect(self.doc, self.listing, records=records)
        if found is None:
            return
        self.page_info.wall = found.name
        self.page_info.wall_reason = found.reason
        if found.name == "refusal":
            self.fetcher.stopped = StopInfo(
                reason="blocked",
                url=self.base,
                detail=f"the site refused the page, with HTTP 200: {found.reason}",
            )

    def _why_skipped(self, url: str) -> str | None:
        for skipped in reversed(self.fetcher.skipped):
            if skipped.url == url:
                return {
                    "robots": "disallowed by robots.txt",
                    "budget": "request budget used up",
                    "blocked": "run stopped at a block",
                    "crawl_delay": "crawl-delay above the cap",
                    "address": "not a public address",
                    "deadline": "the run's network time was spent",
                }[skipped.reason]
        return None


def analyze(
    raw_url: str,
    options: Options | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    now: datetime | None = None,
    resolve_hosts: bool | None = None,
) -> Report:
    """Analyse ``raw_url``. ``resolve_hosts``: check the addresses every host resolves to
    before a request (default: only when no ``transport`` is given, as a test's mock
    transport has no DNS behind it)."""
    options = options or Options()
    url = normalize_url(raw_url)
    resolve = transport is None if resolve_hosts is None else resolve_hosts
    started = now or datetime.now(UTC)
    t0 = time.perf_counter()
    recorder = Recorder(options.record_dir) if options.record_dir else None
    fetcher = PoliteFetcher(
        max_requests=options.max_requests,
        delay=options.delay,
        timeout=options.timeout,
        transport=transport,
        recorder=recorder,
        sleep=sleep,
        allow_private=non_public_host(url, resolve=resolve) is not None,
        resolve_hosts=resolve,
    )
    with fetcher:
        run = _Run(url, options, fetcher)
        run.fetch_page()

        platform_report = PlatformReport()
        structured_report = StructuredDataReport()
        embedded_report = EmbeddedStateReport()
        rendering_report = RenderingReport()
        if run.page is not None and run.doc is not None:
            redirected = run.page.final_url != url
            platform_report = platform.detect(
                run.page.headers,
                run.page.cookie_names,
                run.doc,
                requested_url=url if redirected else None,
            )
            structured_report = structured.detect(run.doc)
            names = listing.Names(structured_report.names, structured_report.sites)
            run.listing = listing.detect(run.doc, names)
            embedded_report = embedded.detect(run.doc, run.listing.signs)
            rendering_report = rendering.detect(
                run.doc, structured_report, embedded_report, platform_report, run.listing
            )
            has_data = bool(
                rendering.record_types(structured_report, run.listing)
                or rendering.data_blobs(embedded_report)
            )
            run.look_for_wall(records=has_data)
            run.listing.login_for_more = wall.login_for_more(run.doc, run.listing)
            if run.page_info.wall is not None:
                rendering_report.verdict = "unknown"  # the page that was asked for was not seen
            stop = fetcher.stopped
            if stop is not None and stop.url == run.page.final_url:
                # The "page" was a block or challenge page: nothing of the site to look at.
                platform_report.checked = False
        elif run.page is not None:
            # Headers only (blocked or non-HTML page): a name is possible, a full check is not.
            platform_report = platform.detect(
                run.page.headers, run.page.cookie_names, HtmlDoc("", run.base)
            )
            platform_report.checked = False

        sitemap_report = SitemapReport()
        children: list[str] = []
        candidates: list[FeedCandidate] = []
        own_feed = run.own_feed()
        if own_feed is not None:
            candidates = [own_feed]
        elif run.page is not None and run.doc is not None and run.page_info.wall in (None, NOTHING):
            candidates = feeds.candidates(platform_report, run.doc, run.base, requested_url=url)
            probed: list[FeedCandidate] = []
            if candidates and candidates[0].kind in WHOLE_SET_FEEDS:
                # a hosted board's or a catalog's API answers with every record: it comes
                # before the sitemap, so redirects cannot use up the budget first (I-011)
                probed.append(run.probe(candidates.pop(0)))
                if probed[0].status == "ok":  # an almost empty page, and all records in its API
                    run.page_info.wall = run.page_info.wall_reason = None
            hints = _child_hints(
                platform_report, structured_report.key_types, run.record_addresses()
            )
            if run.page_info.wall is None:
                sitemap_report, children = run.fetch_sitemap(hints)
            else:
                candidates = []
            linked_probes = 0
            for index, candidate in enumerate(candidates, start=len(probed)):
                if index == 1 and children:
                    run.fetch_child_sitemap(sitemap_report, children, hints)
                    children = []
                generic = candidate.kind in ("rss", "atom", "json_feed", "json_link")
                if generic and linked_probes >= MAX_LINKED_FEED_PROBES:
                    probed.append(candidate)
                    continue
                if candidate.kind == "shopify_product_js" and _catalog_answered(probed):
                    # products.json already returned the products; the per-product JSON
                    # would add nothing to the plan, so keep the request (I-009).
                    probed.append(
                        candidate.model_copy(
                            update={"note": "not requested: /products.json already answered"}
                        )
                    )
                    continue
                linked_probes += generic
                probed.append(run.probe(candidate))
            if children:
                run.fetch_child_sitemap(sitemap_report, children, hints)
            candidates = probed
            proof = platform.needs_proof(platform_report)
            if proof is not None and not any(
                c.kind == proof and c.status == "ok" for c in candidates
            ):
                # one sign of a platform, and its own feed does not answer: not that platform
                platform_report = platform.detect(
                    run.page.headers,
                    run.page.cookie_names,
                    run.doc,
                    requested_url=url if run.page.final_url != url else None,
                    disproved=platform_report.name,
                )

        origin = host_key(run.base)
        used_urls = [run.base]
        if sitemap_report.url:
            used_urls.append(sitemap_report.url)
        used_urls.extend(candidate.url for candidate in candidates)
        source = sitemap_report.child or sitemap_report
        if source.sample_urls and source.kind == "urlset":
            used_urls.append((source.record_samples or source.sample_urls)[0])
        robots_state = fetcher.robots.get(origin)
        if robots_state is not None and robots_state.unreachable:
            used_urls = []  # nothing was read, so no path is allowed or disallowed
        robots_report = robots.build_report(
            f"{origin}/robots.txt", robots_state, [u for u in used_urls if host_key(u) == origin]
        )

        antibot_report = antibot.merge(
            (
                page.final_url,
                antibot.detect(page.status, page.headers, page.cookie_names, page.text),
            )
            for page in fetcher.pages
        )
        stopped = fetcher.stopped or run.error
        plan = build_plan(
            Findings(
                page=run.page_info,
                robots=robots_report,
                sitemap=sitemap_report,
                platform=platform_report,
                antibot=antibot_report,
                structured=structured_report,
                embedded=embedded_report,
                rendering=rendering_report,
                feeds=FeedsReport(candidates=candidates),
                stopped=stopped,
                items=options.items,
                base_delay=options.delay,
                today=started.date(),
                file=run.content.label if run.content and run.content.kind == "file" else "",
                cut=run.page is not None and run.page.truncated,
                advice=run.advice,
                listing=run.listing,
                allowed=lambda target: fetcher.is_allowed(target) is not False,
                differs=_differs(run.page, run.doc) if run.page and run.doc else [],
            )
        )
        return Report(
            tool=ToolInfo(version=__version__, user_agent=config.USER_AGENT),
            input_url=url,
            site=urlsplit(run.base).netloc,
            started_at=started.isoformat(timespec="seconds"),
            duration_seconds=round(time.perf_counter() - t0, 2),
            max_requests=options.max_requests,
            requests_used=fetcher.requests_used,
            requests=fetcher.log,
            skipped=fetcher.skipped,
            stopped=stopped,
            page=run.page_info,
            robots=robots_report,
            sitemap=sitemap_report,
            platform=platform_report,
            antibot=antibot_report,
            structured=structured_report,
            embedded=embedded_report,
            rendering=rendering_report,
            feeds=FeedsReport(candidates=candidates),
            listing=run.listing,
            plan=plan,
        )
