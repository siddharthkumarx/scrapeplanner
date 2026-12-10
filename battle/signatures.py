"""The battle's own signature tables: anti-bot vendors and platforms.

These tables are written for the battle and do not import scrapeplanner's detectors, so a
claim is checked by a second reading, made mostly of what a plain browser load shows: the
headers of its own request, the cookies the page set (by header or by script), the hosts
and paths the page requested, JavaScript globals and the rendered DOM.

Detection only (docs/decisions.md D-007): these are names of public artefacts, used to say
who is in front of a site. Nothing here avoids or answers a challenge.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Literal

Kind = Literal["header", "header_value", "cookie", "request", "html", "title", "global"]


@dataclass(frozen=True)
class VendorRule:
    vendor: str
    kind: Kind
    pattern: str
    level: Literal["cdn", "managed", "challenge"]
    label: str


VENDOR_RULES: tuple[VendorRule, ...] = (
    # Cloudflare
    VendorRule("cloudflare", "header", "cf-ray", "cdn", "cf-ray header"),
    VendorRule("cloudflare", "header_value", r"server=^cloudflare", "cdn", "server: cloudflare"),
    VendorRule("cloudflare", "cookie", r"^__cf_bm$", "managed", "__cf_bm cookie"),
    VendorRule("cloudflare", "cookie", r"^cf_clearance$", "managed", "cf_clearance cookie"),
    VendorRule("cloudflare", "cookie", r"^__cflb$", "cdn", "__cflb cookie"),
    VendorRule(
        "cloudflare", "request", r"/cdn-cgi/challenge-platform/", "managed", "challenge-platform"
    ),
    VendorRule("cloudflare", "header_value", r"cf-mitigated=challenge", "challenge", "mitigated"),
    VendorRule("cloudflare", "title", r"^just a moment", "challenge", "'Just a moment' page"),
    VendorRule("cloudflare", "html", r"_cf_chl_opt|cf-browser-verification", "challenge", "chl"),
    VendorRule("cloudflare", "title", r"attention required.*cloudflare", "challenge", "block page"),
    # Akamai
    VendorRule("akamai", "header_value", r"server=^akamai", "cdn", "server: Akamai"),
    VendorRule("akamai", "header", "akamai-grn", "cdn", "akamai-grn header"),
    VendorRule("akamai", "header", "x-akamai-transformed", "cdn", "x-akamai-transformed"),
    VendorRule("akamai", "header", "akamai-cache-status", "cdn", "akamai-cache-status"),
    VendorRule(
        "akamai",
        "cookie",
        r"^(?:_abck|bm_sz|ak_bmsc|bm_sv|bm_mi|bm_so|bm_s)$",
        "managed",
        "Bot Manager cookie",
    ),
    VendorRule("akamai", "request", r"/akam/\d+/", "managed", "/akam/ sensor"),
    VendorRule("akamai", "cookie", r"^sec_cpt$", "challenge", "sec_cpt cookie"),
    VendorRule("akamai", "html", r"/_sec/cp_challenge/|sec-if-cpt", "challenge", "sec-cpt page"),
    VendorRule("akamai", "html", r"errors\.edgesuite\.net", "challenge", "Access Denied page"),
    # DataDome
    VendorRule("datadome", "cookie", r"^datadome$", "managed", "datadome cookie"),
    VendorRule("datadome", "header", "x-datadome", "managed", "x-datadome header"),
    VendorRule("datadome", "header", "x-datadome-cid", "managed", "x-datadome-cid header"),
    VendorRule("datadome", "header", "x-dd-b", "managed", "x-dd-b header"),
    VendorRule("datadome", "request", r"datadome\.co/|js\.datadome", "managed", "DataDome tag"),
    VendorRule("datadome", "request", r"captcha-delivery\.com", "challenge", "captcha-delivery"),
    VendorRule("datadome", "html", r"captcha-delivery\.com", "challenge", "captcha-delivery"),
    # HUMAN (PerimeterX)
    VendorRule(
        "human",
        "cookie",
        r"^(?:_px3|_px2|_pxhd|_pxvid|_pxde|pxcts|_pxff_\w+)$",
        "managed",
        "_px cookie",
    ),
    VendorRule(
        "human",
        "request",
        r"perimeterx\.net|px-cdn\.net|px-cloud\.net|pxchk\.net",
        "managed",
        "HUMAN sensor host",
    ),
    VendorRule("human", "global", "_pxAppId", "managed", "window._pxAppId"),
    VendorRule("human", "html", r"px-captcha", "challenge", "px-captcha"),
    # Imperva
    VendorRule("imperva", "header", "x-iinfo", "managed", "x-iinfo header"),
    VendorRule("imperva", "header_value", r"x-cdn=(?:imperva|incapsula)", "managed", "x-cdn"),
    VendorRule(
        "imperva", "cookie", r"^(?:visid_incap_|incap_ses_|nlbi_)", "managed", "incap cookie"
    ),
    VendorRule("imperva", "cookie", r"^reese84$", "managed", "reese84 cookie"),
    VendorRule("imperva", "request", r"_Incapsula_Resource", "challenge", "Incapsula resource"),
    VendorRule(
        "imperva", "html", r"_Incapsula_Resource|Incapsula incident", "challenge", "Incapsula page"
    ),
    # Kasada
    VendorRule("kasada", "header", "x-kpsdk-ct", "managed", "x-kpsdk-ct header"),
    VendorRule("kasada", "header", "x-kpsdk-r", "managed", "x-kpsdk-r header"),
    VendorRule("kasada", "cookie", r"^(?:KP_UIDz|KP_UIDz-ssn)$", "managed", "KP_UIDz cookie"),
    VendorRule("kasada", "request", r"/ips\.js(?:\?|$)", "managed", "ips.js sensor"),
    VendorRule("kasada", "global", "KPSDK", "managed", "window.KPSDK"),
    # AWS WAF
    VendorRule("aws_waf", "cookie", r"^aws-waf-token$", "managed", "aws-waf-token cookie"),
    VendorRule("aws_waf", "request", r"\.awswaf\.com", "managed", "awswaf host"),
    VendorRule("aws_waf", "header", "x-amzn-waf-action", "challenge", "x-amzn-waf-action"),
    VendorRule(
        "aws_waf", "html", r"AwsWafIntegration|awsWafCookieDomainList", "challenge", "AWS WAF page"
    ),
)

# Hosts that serve a vendor's sensor or challenge for the site that loads them.
VENDOR_HOSTS = re.compile(
    r"(?:^|\.)(?:datadome\.co|captcha-delivery\.com|perimeterx\.net|px-cdn\.net"
    r"|px-cloud\.net|pxchk\.net|awswaf\.com)$",
    re.IGNORECASE,
)


def vendor_host(url: str) -> bool:
    host = re.sub(r"^[a-z]+://", "", url).split("/", 1)[0].split(":", 1)[0]
    return bool(VENDOR_HOSTS.search(host))


# Raw-HTML tokens that name a vendor's tag (features for fixtures; presence only).
VENDOR_TOKENS = {
    "datadome": r"datadome|ddjskey|captcha-delivery",
    "human": r"_pxAppId|perimeterx|px-cloud|px-cdn",
    "akamai": r"/akam/\d|akamai",
    "kasada": r"KPSDK|/ips\.js",
    "imperva": r"incapsula|_Incapsula_Resource|reese84",
    "aws_waf": r"awswaf|AwsWafIntegration",
    "cloudflare": r"/cdn-cgi/|cloudflare",
}


def vendor_tokens(html: str) -> list[str]:
    return sorted(v for v, rx in VENDOR_TOKENS.items() if re.search(rx, html, re.IGNORECASE))


# A site's own check: a CAPTCHA or "are you a robot" page instead of the content.
_OWN_CHECK = re.compile(
    r"are you a robot|verify (?:that )?you(?:'re| are) (?:a )?human|unusual traffic"
    r"|validateCaptcha|press (?:&amp; |and )?hold",
    re.IGNORECASE,
)
INTERSTITIAL_CHARS = 30_000
_VERIFY_TEXT = re.compile(
    r"are you a robot|verify (?:that )?you(?:'re| are) (?:a )?human|unusual traffic"
    r"|press (?:& |and )?hold|complete the (?:security |verification )?(?:check|test)"
    r"|verification test|select (?:the )?(?:icons?|images?|pictures?) in the (?:correct )?order"
    r"|slide (?:right |the slider )?to (?:verify|complete|continue)",
    re.IGNORECASE,
)
ROBOT_CHECK_TEXT_CHARS = 600
"""A rendered page with less text than this that asks for a robot check is a challenge,
whatever its HTTP status (some sites answer 200 with a check page)."""


def robot_check_text(text: str) -> bool:
    """The rendered text of a robot-check page: short, and asking to verify a human."""
    text = " ".join(text.split())
    return 0 < len(text) < ROBOT_CHECK_TEXT_CHARS and bool(_VERIFY_TEXT.search(text))


@dataclass
class Observation:
    """What one load showed. Values of cookies and bodies are never kept here."""

    status: int | None = None
    headers: Mapping[str, str] = field(default_factory=dict)
    cookies: Iterable[str] = ()
    requests: Iterable[str] = ()
    html: str = ""
    title: str = ""
    globals: Iterable[str] = ()
    text: str = ""
    """The rendered text (a browser load) or the visible text (a plain request)."""


@dataclass
class VendorSeen:
    vendor: str
    managed: bool
    challenge: bool
    evidence: list[str]


def vendors(obs: Observation) -> dict[str, VendorSeen]:
    headers = {k.lower(): v for k, v in obs.headers.items()}
    cookies = list(obs.cookies)
    requests = list(obs.requests)
    globals_ = set(obs.globals)
    small = len(obs.html) <= INTERSTITIAL_CHARS or (obs.status or 0) >= 400
    seen: dict[str, VendorSeen] = {}
    for rule in VENDOR_RULES:
        fired = False
        if rule.kind == "header":
            fired = rule.pattern in headers
        elif rule.kind == "header_value":
            name, _, rx = rule.pattern.partition("=")
            fired = name in headers and bool(re.search(rx, headers[name], re.IGNORECASE))
        elif rule.kind == "cookie":
            fired = any(re.search(rule.pattern, c) for c in cookies)
        elif rule.kind == "request":
            fired = any(re.search(rule.pattern, u, re.IGNORECASE) for u in requests)
        elif rule.kind == "global":
            fired = rule.pattern in globals_
        elif rule.kind == "title":
            fired = bool(re.search(rule.pattern, obs.title.strip(), re.IGNORECASE))
        else:
            fired = bool(re.search(rule.pattern, obs.html, re.IGNORECASE))
        if not fired:
            continue
        if rule.level == "challenge" and rule.kind in ("html", "request") and not small:
            # A sensor script named in a full page is not a block page.
            level: str = "managed"
        else:
            level = rule.level
        hit = seen.setdefault(rule.vendor, VendorSeen(rule.vendor, False, False, []))
        hit.evidence.append(rule.label)
        hit.managed |= level in ("managed", "challenge")
        hit.challenge |= level == "challenge"
    if small and (obs.status or 0) >= 400 and _OWN_CHECK.search(obs.html):
        seen.setdefault("own_check", VendorSeen("own_check", True, True, ["robot check page"]))
    elif robot_check_text(obs.text):
        seen.setdefault("own_check", VendorSeen("own_check", True, True, ["robot check text"]))
    return seen


def challenge_marker(text: str, headers: Mapping[str, str], status: int) -> str | None:
    """A challenge page (to stop the host), from the response of a plain request."""
    obs = Observation(status=status, headers=headers, html=text, title=_title(text))
    for hit in vendors(obs).values():
        if hit.challenge:
            return f"{hit.vendor}: {hit.evidence[-1]}"
    if len(text) <= INTERSTITIAL_CHARS and _OWN_CHECK.search(text):
        return "own check: robot check page"
    return None


def _title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html[:20_000], re.IGNORECASE | re.DOTALL)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


# -- platforms -----------------------------------------------------------------------------

# JavaScript run in the loaded page: each entry is (platform, expression). The expression
# is evaluated in the page; truthy means the platform's runtime is there.
PLATFORM_GLOBALS: tuple[tuple[str, str], ...] = (
    ("shopify", "!!(window.Shopify && (window.Shopify.shop || window.Shopify.routes))"),
    ("shopify", "!!window.ShopifyAnalytics"),
    (
        "woocommerce",
        "!!(window.wc || window.woocommerce_params || window.wc_add_to_cart_params"
        " || document.body.classList.contains('woocommerce'))",
    ),
    (
        "magento",
        "!!(window.require && window.require.s && JSON.stringify("
        "Object.keys(window.require.s.contexts._.config.paths || {})).includes('Magento_'))",
    ),
    ("magento", "!!document.querySelector('script[type=\"text/x-magento-init\"]')"),
    ("bigcommerce", "!!(window.BCData || window.stencilUtils)"),
    (
        "sfcc",
        '!!document.querySelector(\'[src*="demandware.static"],[href*="demandware.static"]\')',
    ),
    (
        "greenhouse",
        "location.hostname.endsWith('greenhouse.io') || "
        "!!document.querySelector('iframe[src*=\"greenhouse.io\"],#grnhse_app')",
    ),
    ("lever", "location.hostname.endsWith('lever.co')"),
    (
        "ashby",
        "location.hostname.endsWith('ashbyhq.com') || "
        "!!document.querySelector('iframe[src*=\"ashbyhq.com\"]')",
    ),
    (
        "ckan",
        "!!(window.ckan) || (document.querySelector('meta[name=generator]')||{}).content"
        "?.toLowerCase().startsWith('ckan')",
    ),
    ("socrata", "!!(window.socrata || window.blist || window.socrataConfig)"),
    ("wix", "!!(window.wixBiSession || window.wixEmbedsAPI || window.viewerModel)"),
    ("squarespace", "!!(window.Static && window.Static.SQUARESPACE_CONTEXT)"),
    ("webflow", "!!window.Webflow || !!document.documentElement.getAttribute('data-wf-site')"),
    (
        "wordpress",
        "!!(window.wp && (window.wp.i18n || window.wp.hooks)) || "
        "!!document.querySelector('link[rel=\"https://api.w.org/\"]')",
    ),
    ("drupal", "!!(window.Drupal || window.drupalSettings)"),
    (
        "hugo",
        "((document.querySelector('meta[name=generator]')||{}).content||'').startsWith('Hugo')",
    ),
    ("sphinx", "!!(window.DOCUMENTATION_OPTIONS)"),
    ("docusaurus", "!!(window.docusaurus) || !!document.getElementById('__docusaurus')"),
    ("nextjs", "!!(window.next || window.__NEXT_DATA__ || window.__next_f)"),
    (
        "nuxt",
        "!!(window.__NUXT__ || window.$nuxt || window.useNuxtApp || window.__nuxt_app)"
        " || !!document.getElementById('__nuxt')",
    ),
    ("gatsby", "!!(window.___gatsby || window.___loader)"),
    ("remix", "!!(window.__remixContext || window.__reactRouterContext)"),
    ("sveltekit", "Object.keys(window).some(k => k.startsWith('__sveltekit'))"),
    ("astro", "!!document.querySelector('astro-island')"),
    (
        "angular",
        "!!(window.ng || window.getAllAngularRootElements) || "
        "!!document.querySelector('[ng-version]')",
    ),
    (
        "react",
        "!!document.querySelector('[data-reactroot]') || "
        "[...document.querySelectorAll('body, body > *')].some(e => Object.keys(e)"
        ".some(k => k.startsWith('__reactContainer') || k.startsWith('__reactFiber')"
        " || k === '_reactRootContainer'))",
    ),
    (
        "vue",
        "!!window.__VUE__ || [...document.querySelectorAll('body *')].slice(0, 400)"
        ".some(e => e.__vue_app__ || e.__vue__)",
    ),
    ("lit", "!!(window.litElementVersions || window.litHtmlVersions)"),
)
# Network requests of the page that name a platform.
PLATFORM_REQUESTS: tuple[tuple[str, str], ...] = (
    ("shopify", r"/cdn/shop/|monorail-edge\.shopifysvc"),
    ("woocommerce", r"/wp-content/plugins/woocommerce/|/wc/store/"),
    ("magento", r"/static/version\d+/|/customer/section/load"),
    ("bigcommerce", r"cdn\d*\.bigcommerce\.com"),
    ("sfcc", r"demandware\.static|/on/demandware\.store/"),
    ("wix", r"static\.parastorage\.com"),
    ("squarespace", r"static1\.squarespace\.com|assets\.squarespace\.com"),
    ("webflow", r"website-files\.com"),
    ("wordpress", r"/wp-content/|/wp-includes/|/wp-json/"),
    ("drupal", r"/sites/default/files/|/core/misc/drupal"),
    ("nextjs", r"/_next/static/"),
    ("nuxt", r"/_nuxt/"),
    ("gatsby", r"/page-data/.*page-data\.json"),
)
# Platforms that decide which public feeds exist come first, then site builders, docs,
# frameworks, libraries: the same precedence scrapeplanner promises in its README.
PRECEDENCE: tuple[tuple[str, ...], ...] = (
    ("shopify", "woocommerce", "magento", "bigcommerce", "sfcc"),
    ("greenhouse", "lever", "ashby"),
    ("ckan", "socrata"),
    ("wix", "squarespace", "webflow", "wordpress", "drupal"),
    ("hugo", "sphinx", "docusaurus"),
    ("nextjs", "nuxt", "gatsby", "remix", "sveltekit", "astro", "angular"),
    ("react", "vue", "lit"),
)


# Platform asset hosts that only the platform's own sites load.
PLATFORM_HOSTS = re.compile(
    r"(?:^|\.)(?:bigcommerce\.com|parastorage\.com|squarespace\.com|website-files\.com"
    r"|shopifysvc\.com)$",
    re.IGNORECASE,
)


def group_of(platform: str) -> int:
    """Index of the precedence group (0 commerce ... 6 libraries); 99 for unknown."""
    return next((i for i, g in enumerate(PRECEDENCE) if platform in g), 99)


def platforms(globals_hit: Iterable[str], requests: Iterable[str], site: str = "") -> list[str]:
    """Every platform the load showed, best first (precedence order). Requests count when
    they go to the site's own domain or to a platform's own asset host."""
    found = set(globals_hit)

    def host(url: str) -> str:
        return re.sub(r"^[a-z]+://", "", url).split("/", 1)[0].split(":", 1)[0].lower()

    urls = [
        u
        for u in requests
        if not site
        or host(u) == site
        or host(u).endswith("." + site)
        or PLATFORM_HOSTS.search(host(u))
    ]
    for name, rx in PLATFORM_REQUESTS:
        if any(re.search(rx, u, re.IGNORECASE) for u in urls):
            found.add(name)
    ordered = [p for group in PRECEDENCE for p in group if p in found]
    return ordered
