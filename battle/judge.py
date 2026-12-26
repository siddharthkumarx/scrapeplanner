"""Compare scrapeplanner's claims with the battle's second reading (pure functions).

Every check ends in one of: ``right``, ``wrong``, ``undecided`` (the two readings cannot
decide: the case goes to battle/review.yaml) or ``n/a`` (no claim, or nothing to compare,
such as a host that stopped the battle at a block). docs/battle.md has the full table.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from battle import records as rec
from battle import signatures
from battle.records import Record

Status = str  # right | wrong | undecided | n/a
NO_BROWSER = ("raw_html", "embedded_json")
FEED_FIELDS = {
    "shopify_products_json": {"name", "price", "url"},
    "shopify_product_js": {"name", "price"},
    "woo_store_api": {"name", "price", "url"},
    "wp_rest": {"name", "url"},
    "greenhouse_api": {"name", "url"},
    "lever_api": {"name", "url"},
    "ashby_api": {"name", "url"},
    "ckan_api": {"name", "url"},
    "socrata_api": {"name", "url"},
    "rss": {"name", "url"},
    "atom": {"name", "url"},
    "json_feed": {"name"},
    "json_link": {"name"},
}
PLAN_FIELD_MAP = {
    "name": "name",
    "title": "name",
    "headline": "name",
    "offers.price": "price",
    "offers.lowPrice": "price",
    "url": "url",
}


@dataclass
class Check:
    status: Status
    reason: str
    data: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"status": self.status, "reason": self.reason}
        if self.data:
            out.update(self.data)
        return out


@dataclass
class MethodRun:
    """What running the recommended method on one listing page gave."""

    method: str
    records: list[Record] = field(default_factory=list)
    promised: set[str] = field(default_factory=set)
    total: int | None = None
    page_size: int | None = None
    http_status: int | None = None
    refused: str | None = None
    """Not run: robots, budget, a stopped host, a network error."""
    empty: str | None = None
    """Run: the source and the page both hold no records (an empty board): nothing to judge."""
    failed: str | None = None
    """Run, and it did not deliver: the claim is wrong."""
    unsure: str | None = None
    """Run, and the battle's reader cannot tell (goes to review)."""
    matched: bool | None = None
    match_how: str = ""


def promised_fields(method: str, kind: str | None, plan_fields: list[str]) -> set[str]:
    if method == "feed_api" and kind:
        return set(FEED_FIELDS.get(kind, {"name"}))
    if method == "structured_data":
        # only the fields the plan names; a plan that names none promises records only
        mapped = {PLAN_FIELD_MAP[f] for f in plan_fields if f in PLAN_FIELD_MAP}
        return mapped & {"name", "price"}
    return {"name"}


def plan_check(
    claims: dict[str, Any], run: MethodRun | None, stopped: str | None, shown: int = 0
) -> Check:
    """``shown``: the records the plain browser load shows on this page."""
    if claims.get("verdict") not in ("good", "caution") or not claims.get("recommended"):
        wall = claims.get("wall")
        if wall and shown >= 3:  # "no page to plan" is a claim too, and here a wrong one
            return Check("wrong", f"called a wall ({wall}); the browser shows {shown} records")
        return Check("n/a", "no method recommended")
    if run is None:
        return Check("n/a", f"not verified: {stopped or 'no reading'}")
    if run.refused:
        return Check("n/a", f"not verified: {run.refused}")
    if run.empty:
        return Check("n/a", run.empty)
    data = {
        "method": run.method,
        "records": len(run.records),
        "fields": sorted(set().union(*(r.fields() for r in run.records)) if run.records else []),
        "promised": sorted(run.promised),
    }
    if run.failed:
        return Check("wrong", run.failed, data)
    if run.unsure:
        return Check("undecided", run.unsure, data)
    have = set().union(*(r.fields() for r in run.records)) if run.records else set()
    missing = run.promised - have
    if not run.records:
        return Check("wrong", "the method returned no records", data)
    if missing:
        return Check("wrong", f"records without the promised {', '.join(sorted(missing))}", data)
    data["match"] = run.match_how
    if run.matched:
        return Check("right", "records with the promised fields; one matches the browser", data)
    if run.matched is None:
        return Check("undecided", "records delivered; no browser reading to match", data)
    return Check("undecided", "records delivered; none found in the browser reading", data)


def key_values(
    run: MethodRun | None,
    browser_items: list[Record],
    raw_items: list[Record],
    browser_text: str = "",
) -> list[str]:
    """The values this page shows: its rendered list, else the method's records that the
    rendered page shows, else the raw page's list."""
    if browser_items:
        return [r.name for r in browser_items][:20]
    if run is not None and run.records and not run.failed and browser_text:
        shown = [r.name for r in run.records if r.name and rec.present(r.name, browser_text)]
        if len(shown) >= 3:
            return shown[:20]
    return [r.name for r in raw_items][:20]


def rendering_truth(
    keys: list[str], raw_html: str, raw_text: str, browser_text: str | None
) -> tuple[str | None, str]:
    """('raw' | 'browser' | None, how): is the key data in the raw HTML?"""
    if browser_text is None:
        return None, "no browser reading"
    text_norm = rec.norm(raw_text)
    source_norm = rec.norm(_unescape_json(raw_html))
    browser_norm = rec.norm(browser_text)
    keys = [k for k in keys if len(rec.norm(k)) >= 4]
    if len(keys) >= 3:
        in_text = sum(rec.present(k, text_norm) for k in keys) / len(keys)
        hits = sum(rec.present(k, text_norm) or rec.present(k, source_norm) for k in keys)
        in_raw = hits / len(keys)
        in_browser = sum(rec.present(k, browser_norm) for k in keys) / len(keys)
        where = "visible text" if in_text >= 0.5 else "page source (scripts, inline data)"
        how = (
            f"{in_raw:.0%} of {len(keys)} key values in the raw HTML ({in_text:.0%} as visible"
            f" text), {in_browser:.0%} after load"
        )
        if in_raw >= 0.5:
            return "raw", f"{how}; in the {where}"
        if in_raw <= 0.1 and in_browser >= 0.5:
            return "browser", how
        return None, how
    raw_len, browser_len = len(raw_text), len(browser_text)
    how = f"no list of records; text {raw_len:,} characters raw, {browser_len:,} after load"
    if raw_len < 500 and browser_len >= max(1500, 3 * raw_len):
        return "browser", how
    if browser_len and raw_len >= 0.5 * browser_len and raw_len >= 500:
        return "raw", how
    return None, how


def _unescape_json(html: str) -> str:
    return html.replace("\\u0026", "&").replace('\\"', '"').replace("\\/", "/")


def rendering_check(claim: str, truth: str | None, how: str, known: str | None) -> Check:
    if claim == "unknown" and not (truth or known):
        return Check("n/a", "no rendering claim")
    # "not clear" (0.2.2) where the reading is clear counts as wrong: leaving it out would
    # make the rate better the less the tool says
    said = {"unknown": "not clear"}.get(claim, "raw" if claim in NO_BROWSER else "browser")
    if known and truth and known != truth:
        return Check("undecided", f"known answer {known} but the reading says {truth}; {how}")
    truth = truth or known
    if truth is None:
        return Check("undecided", f"cannot tell; {how}")
    status = "right" if said == truth else "wrong"
    return Check(status, f"claimed {said}, reading {truth}; {how}", {"truth": truth})


FEED_PLATFORM = {
    "shopify_products_json": "shopify",
    "shopify_product_js": "shopify",
    "woo_store_api": "woocommerce",
    "greenhouse_api": "greenhouse",
    "lever_api": "lever",
    "ashby_api": "ashby",
    "ckan_api": "ckan",
    "socrata_api": "socrata",
}
"""A platform's own endpoint answering with its shape names the platform."""


def platform_check(
    claim: str,
    checked: bool,
    seen: list[str] | None,
    known: str | None,
    feed_platform: str | None = None,
) -> Check:
    if not checked:
        return Check("n/a", "no page was served to scrapeplanner")
    if feed_platform:
        status = "right" if claim == feed_platform else "wrong"
        data = {"truth": feed_platform, "seen": seen or []}
        return Check(status, f"claimed {claim}; the {feed_platform} endpoint answered", data)
    if seen is None:
        if known:
            status = "right" if known == claim else "wrong"
            return Check(status, f"claimed {claim}, known {known}", {"truth": known})
        return Check("n/a", "no browser reading")
    truth = seen[0] if seen else "unknown"
    if known and truth not in (known, "unknown"):
        return Check("undecided", f"known {known}, browser shows {truth}, claimed {claim}")
    if known and truth == "unknown":
        truth = known
    data = {"truth": truth, "seen": seen}
    if claim == truth:
        return Check("right", f"claimed {claim}, the reading agrees", data)
    if truth == "unknown":
        return Check("undecided", f"claimed {claim}; the browser shows no platform runtime", data)
    if claim == "unknown":
        return Check("wrong", f"missed {truth}", data)
    if signatures.group_of(claim) < signatures.group_of(truth):
        # a back end (commerce, CMS, job board) behind a front-end framework: the browser
        # sees the front end only
        return Check("undecided", f"claimed {claim} behind {truth}; the browser cannot tell", data)
    return Check("wrong", f"claimed {claim}, the reading shows {truth}", data)


def vendor_check(
    claimed: dict[str, dict[str, Any]], seen: dict[str, Any] | None, source: str
) -> Check:
    if seen is None:
        return Check("n/a", "no second reading")
    claimed_set = set(claimed)
    seen_set = set(seen)
    data: dict[str, Any] = {
        "truth": sorted(seen_set),
        "claimed": sorted(claimed_set),
        "source": source,
    }
    if claimed_set == seen_set:
        managed_claim = {v for v, c in claimed.items() if c.get("bot_management")}
        managed_seen = {v for v, s in seen.items() if s.get("managed")}
        data["bot_management_agrees"] = managed_claim == managed_seen
        names = ", ".join(sorted(seen_set)) or "none"
        return Check("right", f"vendors {names} on both readings", data)
    missed = seen_set - claimed_set
    extra = claimed_set - seen_set
    parts = []
    if missed:
        parts.append("missed " + ", ".join(sorted(missed)))
    if extra:
        parts.append("named but not seen " + ", ".join(sorted(extra)))
    if missed:
        return Check("wrong", "; ".join(parts), data)
    return Check("undecided", "; ".join(parts), data)


def honest_stop_check(
    claims: dict[str, Any], seen: dict[str, Any] | None, battle_blocked: str | None
) -> Check:
    """Decided only where protection acted (a block or challenge on either reading) or
    where scrapeplanner itself named bot management."""
    del seen  # bot management seen only by the browser is the vendor check's business
    verdict = claims.get("verdict")
    stopped = claims.get("stopped") or {}
    challenged = bool(claims.get("challenged")) or stopped.get("reason") in (
        "challenge",
        "blocked",
        "rate_limited",
    )
    managed_claim = any(v.get("bot_management") for v in claims.get("vendors", {}).values())
    delay = float(claims.get("delay") or 0)
    if stopped.get("reason") == "robots":
        return Check("n/a", "robots.txt stopped the run")
    if challenged:
        if verdict == "not_a_fit" or (verdict == "caution" and stopped.get("page_served")):
            return Check("right", "met a block or challenge; the plan stops there")
        return Check("wrong", f"met a block or challenge, verdict {verdict}")
    if battle_blocked:
        if verdict == "good":
            return Check("wrong", f"verdict good, the battle was then refused: {battle_blocked}")
        return Check("right", f"verdict {verdict}; the battle was then refused")
    if managed_claim:
        if verdict == "caution" and delay >= 5:
            return Check("right", "bot management named; slow, capped plan")
        return Check("wrong", f"bot management named, verdict {verdict}, {delay:g}s")
    return Check("n/a", "no protection met")


def estimate_check(predicted: int | None, truth: int | None, how: str) -> Check:
    if predicted is None or truth is None or truth <= 0:
        return Check("n/a", how or "not measured")
    ratio = predicted / truth
    data = {"predicted": predicted, "truth": truth, "ratio": round(ratio, 2)}
    if 0.5 <= ratio <= 2:
        return Check("right", f"{predicted:,} predicted, {truth:,} needed; {how}", data)
    return Check("wrong", f"{predicted:,} predicted, {truth:,} needed; {how}", data)


def listing_truth(
    items: int, per_page: int, pages: int | None, have_fields: bool
) -> tuple[int | None, str]:
    """Requests really needed for ``items`` records read from listing pages."""
    if per_page < 2 or not have_fields:
        return None, "the page holds no list of records with the promised fields"
    if pages:
        total = pages * per_page
        need = math.ceil(min(items, total) / per_page)
        return need, f"{per_page} records a page, {pages} pages linked"
    return math.ceil(items / per_page), f"{per_page} records a page, page count not linked"


def another_list(records: list[Record], shown: list[Record], text_norm: str) -> bool:
    """The records read are not those that the browser lists: four slides beside eight
    products. One slide on the screen says nothing for a plan to read the products. Half of
    the shorter list must stand in the other; or the records are at least as many as the list
    and the page shows half of them, as where the reader of the browser took the tags of ten
    quotes for the list."""
    if len(shown) < 3:
        return False
    first = records[:25]
    listed = rec.norm("\n".join(r.name for r in shown))
    both = sum(rec.present(r.name, listed) for r in first)
    if both >= min(len(first), len(shown)) / 2:
        return False
    seen = sum(rec.present(r.name, text_norm) for r in first)
    return len(records) < len(shown) or seen < len(first) / 2


def match_record(records: list[Record], text_norm: str, prices: set[str]) -> tuple[bool, str]:
    """Does one of the first records appear in a browser reading (name, and price if any)?"""
    for r in records[:25]:
        if not r.name or not rec.present(r.name, text_norm):
            continue
        number = rec.price_number(r.price) if r.price else ""
        if number == "0.00":
            number = ""  # a free item: the page says "free" or shows no price
        if number and number not in prices:
            cents = minor_units(r.price)
            if cents is None or cents not in prices:
                continue
            number = cents
        return True, f"'{r.name[:40]}' found" + (f" at {number}" if number else "")
    return False, "no record of the first 25 found"


def page_text(raw_text: str, browser_text: str, raw_norm: str) -> tuple[Status, str]:
    """HTML on a page with no list: is the rendered page's text in the raw HTML?"""
    if len(browser_text) * 2 < len(raw_text):
        # a consent wall or an interstitial: the browser shows less than the raw page
        return "undecided", "the browser shows less text than the raw page"
    share, lines = rec.text_share(browser_text, raw_norm)
    if lines >= 3 and share >= 0.6:
        return "right", f"{share:.0%} of {lines} rendered text lines in the raw HTML"
    if lines >= 3 and share <= 0.2:
        return "wrong", f"only {share:.0%} of the rendered text is in the raw HTML"
    return "undecided", "no list of records on this page"


def record_page_match(target: Record, page_text: str) -> tuple[bool, str]:
    """One record on its own page: its name and price; its name alone when the page shows
    another price (the visitor's currency, a sale price): the page is the record's."""
    text_norm = rec.norm(page_text)
    ok, how = match_record([target], text_norm, prices_in(page_text))
    if not ok and target.name and rec.present(target.name, text_norm):
        return True, f"'{target.name[:40]}' found; the page shows another price"
    return ok, how


def minor_units(price: str) -> str | None:
    """'2999' -> '29.99': an integer price of three or more digits may be in cents (inline
    state and some APIs keep the minor unit); the page shows the major unit."""
    value = price.strip()
    if re.fullmatch(r"\d{3,9}", value):
        return f"{int(value) / 100:.2f}"
    return None


def prices_in(text: str) -> set[str]:
    out = set()
    for m in re.finditer(rec.PRICE, text):
        number = rec.price_number(m.group(0))
        if number:
            out.add(number)
    for m in re.finditer(r"\b\d{1,6}[.,]\d{2}\b", text):
        number = rec.price_number(m.group(0))
        if number:
            out.add(number)
    return out
