"""Report models. ``Report`` is the schema of ``--json`` output.

Bump ``SCHEMA_VERSION`` on any breaking change to field names or meanings.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema

SCHEMA_VERSION: Literal["1"] = "1"

Confidence = Literal["high", "medium", "low"]
PlatformName = Literal[
    "shopify",
    "woocommerce",
    "magento",
    "bigcommerce",
    "sfcc",
    "greenhouse",
    "lever",
    "ashby",
    "ckan",
    "socrata",
    "wix",
    "squarespace",
    "webflow",
    "wordpress",
    "drupal",
    "hugo",
    "sphinx",
    "docusaurus",
    "nextjs",
    "nuxt",
    "gatsby",
    "remix",
    "sveltekit",
    "astro",
    "angular",
    "react",
    "vue",
    "lit",
    "unknown",
]
VendorName = Literal[
    "cloudflare", "akamai", "datadome", "human", "imperva", "kasada", "aws_waf", "own_check"
]
MethodName = Literal["feed_api", "structured_data", "embedded_json", "html", "browser"]
RenderVerdict = Literal["raw_html", "embedded_json", "browser_likely", "unknown"]
WallName = Literal[
    "not_found", "refusal", "login", "consent", "country", "age", "queue", "moved", "nothing"
]
FitVerdict = Literal["good", "caution", "not_a_fit", "unknown"]

PLATFORM_LABELS: dict[str, str] = {
    "shopify": "Shopify",
    "woocommerce": "WooCommerce",
    "magento": "Magento 2",
    "bigcommerce": "BigCommerce",
    "sfcc": "Salesforce Commerce Cloud",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "ckan": "CKAN",
    "socrata": "Socrata",
    "wix": "Wix",
    "squarespace": "Squarespace",
    "webflow": "Webflow",
    "wordpress": "WordPress",
    "drupal": "Drupal",
    "hugo": "Hugo",
    "sphinx": "Sphinx",
    "docusaurus": "Docusaurus",
    "nextjs": "Next.js",
    "nuxt": "Nuxt",
    "gatsby": "Gatsby",
    "remix": "Remix",
    "sveltekit": "SvelteKit",
    "astro": "Astro",
    "angular": "Angular",
    "react": "React",
    "vue": "Vue",
    "lit": "Lit",
    "unknown": "unknown",
}
"""Display names; also used for entries in ``PlatformReport.frameworks``."""


def platform_label(name: str) -> str:
    return PLATFORM_LABELS.get(name, name)


NOT_CHECKED = "not checked"
"""Platform cell when no page of the site was served to analyse."""


VENDOR_LABELS: dict[str, str] = {
    "cloudflare": "Cloudflare",
    "akamai": "Akamai",
    "datadome": "DataDome",
    "human": "HUMAN/PerimeterX",
    "imperva": "Imperva",
    "kasada": "Kasada",
    "aws_waf": "AWS WAF",
    "own_check": "Site's own bot check",
}
METHOD_LABELS: dict[str, str] = {
    "feed_api": "Public feed / JSON API",
    "structured_data": "Structured data (JSON-LD / microdata)",
    "embedded_json": "Embedded JSON state",
    "html": "HTML parsing",
    "browser": "Headless browser",
}

METHOD_SHORT: dict[str, str] = {
    "feed_api": "Feed / API",
    "structured_data": "Structured data",
    "embedded_json": "Embedded JSON",
    "html": "HTML",
    "browser": "Browser",
}


def vendor_label(vendor: str, status: str, bot_management: bool) -> str:
    """'Cloudflare (CDN only)', 'DataDome (challenge)', 'Akamai (present)'."""
    if status == "challenge":
        return f"{VENDOR_LABELS[vendor]} (challenge)"
    return f"{VENDOR_LABELS[vendor]} ({'present' if bot_management else 'CDN only'})"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolInfo(_Model):
    name: str = "scrapeplanner"
    version: str
    user_agent: str


class RequestLogEntry(_Model):
    """One HTTP request the tool actually sent."""

    method: str = "GET"
    url: str
    purpose: str
    status: int | None = None
    elapsed_ms: int = 0
    bytes: int = 0
    error: str | None = None


class SkippedRequest(_Model):
    """A request the tool wanted to send but did not."""

    url: str
    purpose: str
    reason: Literal["robots", "budget", "blocked", "crawl_delay", "address", "deadline"]
    """``address``: the host is, or resolves to, a non-public address (loopback, private,
    link-local, reserved); ``deadline``: the run's network time was spent."""


class StopInfo(_Model):
    reason: Literal["blocked", "challenge", "rate_limited", "robots", "crawl_delay", "error"]
    url: str
    detail: str


class PageInfo(_Model):
    url: str
    final_url: str | None = None
    fetched: bool = False
    status: int | None = None
    content_type: str | None = None
    bytes: int = 0
    title: str | None = None
    lang: str | None = None
    wall: WallName | None = None
    """What stands where the records should be, although the site answered 200."""
    wall_reason: str | None = None


class RobotsReport(_Model):
    url: str
    fetched: bool = False
    status: int | None = None
    found: bool = False
    """A robots.txt with content was served (2xx)."""
    disallow_all: bool = False
    """Access is treated as fully disallowed (e.g. 401/403/5xx on robots.txt)."""
    paths: dict[str, bool] = Field(default_factory=dict)
    """Paths the tool would use -> allowed for our user agent."""
    crawl_delay: float | None = None
    request_rate: str | None = None
    sitemaps: list[str] = Field(default_factory=list)
    note: str | None = None


class SitemapReport(_Model):
    url: str | None = None
    source: Literal["robots", "default", "none"] = "none"
    fetched: bool = False
    status: int | None = None
    kind: Literal["urlset", "sitemapindex", "invalid"] | None = None
    url_count: int | None = None
    child_sitemaps: int | None = None
    newest_lastmod: str | None = None
    oldest_lastmod: str | None = None
    with_lastmod: int = 0
    sample_urls: list[str] = Field(default_factory=list, title="First URLs")
    record_urls: int | None = None
    """How many of its addresses look like those of the page's records; null: not known."""
    record_samples: SkipJsonSchema[list[str]] = Field(default_factory=list, exclude=True)
    """The first of them; used by the plan, not part of the output."""
    guess: SkipJsonSchema[bool] = Field(default=False, exclude=True)
    """Nothing says that this file of several holds the page's records."""
    truncated: bool = False
    broken: bool = False
    """The file breaks off in the middle or is not well formed: an XML parser refuses it."""
    other_host: str | None = None
    """The host its addresses are on, when that is another site's."""
    note: str | None = None
    child: SitemapReport | None = None
    """For a sitemap index: the one child sitemap that was read."""


class PlatformReport(_Model):
    name: PlatformName = "unknown"
    confidence: Confidence | None = None
    evidence: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    """Other stacks seen (e.g. ``nextjs`` under a headless Shopify)."""
    trace: str | None = None
    """One sign of a platform that is not enough to name it: an image on its host."""
    generator: str | None = None
    checked: bool = False
    """False when no HTML page was served to look at (blocked, disallowed, error)."""


class VendorHit(_Model):
    vendor: VendorName
    status: Literal["present", "challenge"]
    bot_management: bool = True
    """False when only CDN headers were seen (e.g. Cloudflare cf-ray, server: AkamaiGHost)."""
    evidence: list[str] = Field(default_factory=list)


class AntiBotReport(_Model):
    vendors: list[VendorHit] = Field(default_factory=list)
    challenged: bool = False
    challenge_url: str | None = None


class StructuredItem(_Model):
    type: str
    source: Literal["json-ld", "microdata"]
    count: int
    nested: int = 0
    """How many of them stand inside another record: a product's variants, its reviews."""
    entries: int | None = None
    """For a list (``ItemList``): the entries of the longest one."""
    entries_hold: Literal["addresses", "names", "records"] | None = None
    """What the entries of a list say: only their addresses, also their names, or more."""
    fields: list[str] = Field(default_factory=list)
    """Key fields present on at least one item of this type."""
    sample: dict[str, str] = Field(default_factory=dict, title="First values")


class StructuredDataReport(_Model):
    jsonld_blocks: int = 0
    jsonld_invalid: int = 0
    microdata_items: int = 0
    types: dict[str, int] = Field(default_factory=dict)
    items: list[StructuredItem] = Field(default_factory=list)
    key_types: list[str] = Field(default_factory=list)
    """Types that carry collectable records (Product, JobPosting, Article...)."""
    names: SkipJsonSchema[list[str]] = Field(default_factory=list, exclude=True)
    """The first records' names, to compare with the page; not part of the output."""
    sites: SkipJsonSchema[list[str]] = Field(default_factory=list, exclude=True)
    """The same for a shop, an app or a data set that the page describes."""


class EmbeddedBlob(_Model):
    kind: Literal[
        "next_data",
        "next_flight",
        "nuxt_data",
        "nuxt_state",
        "apollo_state",
        "redux_state",
        "json_script",
        "json_attribute",
    ]
    locator: str
    bytes: int
    records: int | None = None
    """Records found in it; 0: it holds settings, words or a menu; null: not counted (not
    plain JSON, or a report of version 0.2.1 and earlier)."""
    matches_page: bool | None = None
    """False: it has none of the records the page shows; null: it cannot be told."""
    keys: list[str] = Field(default_factory=list)
    details: dict[str, str] = Field(default_factory=dict)


class EmbeddedStateReport(_Model):
    blobs: list[EmbeddedBlob] = Field(default_factory=list)


class RenderingReport(_Model):
    verdict: RenderVerdict = "unknown"
    html_bytes: int = 0
    text_chars: int = 0
    dense_chars: int = 0
    """Characters added for Chinese, Japanese and Korean, which say more in each."""
    links: int = 0
    script_bytes: int = 0
    external_scripts: int = 0
    """``<script src>`` elements: a page of no text drawn by these needs a browser."""
    app_shell: bool = False
    noscript_warning: bool = False
    reasons: list[str] = Field(default_factory=list)


class ListingReport(_Model):
    """The page's records in its raw HTML, and how a list of them goes on."""

    checked: bool = False
    """False when no page was looked at, and in reports of version 0.2.1 and earlier."""
    page: Literal["list", "record", "unknown"] = "unknown"
    """A list of records, or the page of one record."""
    reason: str | None = None
    records: int = 0
    """Repeated records found in the raw HTML (cards, rows, tiles)."""
    selector: str | None = None
    """Where they stand, as a short CSS selector."""
    inside: str | None = None
    """``<template>`` or ``<noscript>`` when they stand only there."""
    blank_field: str | None = None
    """A value every record has a place for and none has: a script fills it in."""
    empty: str | None = None
    """The empty element where a script puts the records."""
    frame: str | None = None
    """A frame (``<iframe>``) of the same site, when the page itself has no records."""
    next_url: str | None = None
    """The link to the next page of the list."""
    pages: int | None = None
    """How many pages the list has, where the page says so ("1 2 3 … 42", "Page 1 of 42")."""
    more: str | None = None
    """The sign that a script loads the next records."""
    api: str | None = None
    """An address the page's own script asks for data. Named, never requested."""
    login_for_more: str | None = None
    """What the page says, when it shows the whole list only after a login."""
    main_chars: int = 0
    """Text outside the menu and the footer."""
    script_runs: bool = False
    links: SkipJsonSchema[list[str]] = Field(default_factory=list, exclude=True)
    """The records' own links; used by the plan, not part of the output."""
    signs: SkipJsonSchema[list[str]] = Field(default_factory=list, exclude=True)
    """Names and addresses by which the same records are known elsewhere; not part of the
    output."""


class FeedCandidate(_Model):
    kind: Literal[
        "shopify_products_json",
        "shopify_product_js",
        "woo_store_api",
        "greenhouse_api",
        "lever_api",
        "ashby_api",
        "ckan_api",
        "socrata_api",
        "wp_rest",
        "json_link",
        "json_feed",
        "rss",
        "atom",
    ]
    url: str
    status: Literal[
        "ok", "not_found", "invalid", "skipped_robots", "skipped_budget", "blocked", "linked"
    ]
    """``linked``: found on the page but not requested (budget kept for others)."""
    http_status: int | None = None
    items_seen: int | None = None
    """Records in the probe response."""
    total_items: int | None = None
    """Total the endpoint reports (e.g. the X-WP-Total header)."""
    page_size: int | None = None
    fields: list[str] = Field(default_factory=list)
    matches_page: bool | None = None
    """False: its records are not the ones on this page; null: could not be told."""
    note: str | None = None


class FeedsReport(_Model):
    candidates: list[FeedCandidate] = Field(default_factory=list)


class MethodPlan(_Model):
    name: MethodName
    usable: bool
    summary: str
    urls: list[str] = Field(default_factory=list)
    fields: list[str] = Field(default_factory=list)
    est_requests: int | None = None
    est_hours: float | None = None
    partial: bool = False
    """The method reaches only part of the N items (e.g. a feed of the latest posts)."""
    covers: str | None = None
    """What the requests get, where that is known to be less than the N items: "all 37
    records", "the 432 records its sitemap lists"."""
    notes: list[str] = Field(default_factory=list)


class RatePlan(_Model):
    delay_seconds: float
    concurrency: int = 1
    max_requests_per_day: int | None = None
    reason: str


class Plan(_Model):
    verdict: FitVerdict
    recommended: MethodName | None = None
    items: int
    rate: RatePlan
    methods: list[MethodPlan]
    check_first: str | None = None
    """What the raw page could not show, and how to check it before building on the plan;
    null when the page showed everything the plan needs."""
    risks: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)


class Report(_Model):
    schema_version: Literal["1"] = SCHEMA_VERSION
    tool: ToolInfo
    input_url: str
    site: str
    started_at: str
    duration_seconds: float
    max_requests: int
    requests_used: int
    requests: list[RequestLogEntry] = Field(default_factory=list)
    skipped: list[SkippedRequest] = Field(default_factory=list)
    stopped: StopInfo | None = None
    page: PageInfo
    robots: RobotsReport
    sitemap: SitemapReport
    platform: PlatformReport
    antibot: AntiBotReport
    structured: StructuredDataReport
    embedded: EmbeddedStateReport
    rendering: RenderingReport
    feeds: FeedsReport
    listing: ListingReport = Field(default_factory=ListingReport)
    plan: Plan
