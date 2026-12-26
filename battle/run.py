"""Run the battle on one shard of the site list (GitHub Actions only).

Usage::

    python -m battle.run --shard 0 --shards 12 --out DIR [--only ID ...]

Per site: scrapeplanner's own run (at most 10 requests, two seconds apart, the battle's
user agent), then at most five verification requests by a second method (docs/battle.md).
Writes ``DIR/sites.jsonl`` (claims, features, checks; no page bodies) and
``DIR/excerpts.jsonl`` (at most 300 characters per undecided case). DIR is in the private
vault; the log prints counts only (a public repository's logs are public).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import httpx

from battle import judge, net, provenance, signatures
from battle import records as rec
from battle.judge import MethodRun
from battle.sitelist import Site, load, registrable, skip_reason
from scrapeplanner import __version__
from scrapeplanner.analyze import Options, analyze
from scrapeplanner.models import Report
from scrapeplanner.record import load_body, load_exchanges

if TYPE_CHECKING:
    from battle.browser import BrowserLoad

ITEMS = 1000
WORKERS = 6
HEADER_VALUES = ("server", "x-powered-by", "via", "x-cache", "cf-cache-status", "x-served-by")
FEED_PAGE = {
    "shopify_products_json": 250,
    "woo_store_api": 100,
    "wp_rest": 100,
    "ckan_api": 1000,
    "socrata_api": 100,
    "lever_api": 100,
}


# -- shards ----------------------------------------------------------------------------------


def shard_of(sites: list[Site], shards: int) -> dict[str, int]:
    """Registrable domain -> shard: the sites of one domain run in one shard, one after
    another; shards are balanced by an estimate of their running time."""
    groups: dict[str, list[Site]] = {}
    for site in sites:
        groups.setdefault(site.group, []).append(site)
    load_of = [0.0] * shards
    out: dict[str, int] = {}
    for name, members in sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])):
        cost = sum(15.0 if skip_reason(s) else 60.0 for s in members)
        # one domain is one thread: its time is its length, the shard's is shared by WORKERS
        target = min(range(shards), key=lambda i: (load_of[i], i))
        out[name] = target
        load_of[target] += cost
    return out


# -- the recorded run ------------------------------------------------------------------------


class Recorded:
    """scrapeplanner's recorded exchanges of one run (temporary; bodies never kept)."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.entries = load_exchanges(directory) if (directory / "exchanges.json").exists() else []

    def body(self, entry: dict[str, Any]) -> bytes:
        if "body" not in entry:
            return b""
        return load_body(self.directory, entry)

    def headers(self, entry: dict[str, Any]) -> httpx.Headers:
        return httpx.Headers([tuple(pair) for pair in entry.get("headers", [])])

    def last(self, purpose: str) -> dict[str, Any] | None:
        found = [e for e in self.entries if e.get("purpose") == purpose and "status" in e]
        return found[-1] if found else None

    def robots(self) -> dict[str, net.Robots]:
        out: dict[str, net.Robots] = {}
        for e in self.entries:
            if e.get("purpose") != "robots":
                continue
            host = (urlsplit(str(e["url"])).hostname or "").lower()
            if "status" not in e:
                out[host] = net.Robots.from_response(None, "")
                continue
            headers = self.headers(e)
            text = self.body(e).decode("utf-8", "replace")
            ctype = str(headers.get("content-type", "")).split(";")[0].lower()
            out[host] = net.Robots.from_response(int(e["status"]), text, ctype)
        return out

    def observation(self) -> signatures.Observation:
        """Every response of the run as one reading (for a host stopped at a block)."""
        headers: dict[str, str] = {}
        cookies: list[str] = []
        html = ""
        status = None
        for e in self.entries:
            if "status" not in e:
                continue
            h = self.headers(e)
            for k, v in h.items():
                headers.setdefault(k.lower(), v)
            cookies += [v.split("=", 1)[0].strip() for v in h.get_list("set-cookie")]
            if int(e["status"]) >= 400 or e.get("purpose") == "page":
                status = int(e["status"])
                html = self.body(e).decode("utf-8", "replace")
        title = signatures._title(html)
        return signatures.Observation(status, headers, cookies, (), html, title, ())


# -- claims ----------------------------------------------------------------------------------


def claims_of(report: Report) -> dict[str, Any]:
    plan = report.plan
    method = next((m for m in plan.methods if m.name == plan.recommended), None)
    stop = report.stopped
    page_url = report.page.final_url or report.page.url
    return {
        "version": report.tool.version,
        "verdict": plan.verdict,
        "recommended": plan.recommended,
        "delay": plan.rate.delay_seconds,
        "daily_cap": plan.rate.max_requests_per_day,
        "est_requests": method.est_requests if method else None,
        "method_summary": method.summary if method else None,
        "method_fields": method.fields if method else [],
        "method_urls": method.urls[:1] if method else [],
        "partial": method.partial if method else None,
        "usable": [m.name for m in plan.methods if m.usable],
        "platform": report.platform.name,
        "platform_checked": report.platform.checked,
        "frameworks": report.platform.frameworks,
        "platform_evidence": report.platform.evidence,
        "rendering": report.rendering.verdict,
        "rendering_reasons": report.rendering.reasons,
        "text_chars": report.rendering.text_chars,
        "dense_chars": report.rendering.dense_chars,
        "app_shell": report.rendering.app_shell,
        "links": report.rendering.links,
        "script_bytes": report.rendering.script_bytes,
        "external_scripts": report.rendering.external_scripts,
        "html_bytes": report.rendering.html_bytes,
        "noscript": report.rendering.noscript_warning,
        "wall": report.page.wall,
        "check_first": plan.check_first,
        "listing": report.listing.model_dump(mode="json"),
        "key_types": report.structured.key_types,
        "vendors": {
            v.vendor: {
                "status": v.status,
                "bot_management": v.bot_management,
                "evidence": v.evidence,
            }
            for v in report.antibot.vendors
        },
        "challenged": report.antibot.challenged,
        "stopped": None
        if stop is None
        else {
            "reason": stop.reason,
            "path": urlsplit(stop.url).path,
            "detail": stop.detail,
            "page_served": report.page.fetched
            and (report.page.status or 0) < 300
            and stop.url != page_url,
        },
        "page_status": report.page.status,
        "feeds": [
            {
                "kind": c.kind,
                "status": c.status,
                "http": c.http_status,
                "items": c.items_seen,
                "total": c.total_items,
                "matches_page": c.matches_page,
                "path": urlsplit(c.url).path,
            }
            for c in report.feeds.candidates
        ],
        "structured": [
            {
                "type": i.type,
                "source": i.source,
                "count": i.count,
                "nested": i.nested,
                "entries": i.entries,
                "entries_hold": i.entries_hold,
                "fields": i.fields,
            }
            for i in report.structured.items
        ],
        "embedded": [
            {
                "kind": b.kind,
                "bytes": b.bytes,
                "locator": b.locator,
                "records": b.records,
                "matches_page": b.matches_page,
            }
            for b in report.embedded.blobs
        ],
        "sitemap": {
            "kind": report.sitemap.kind,
            "urls": report.sitemap.url_count,
            "broken": report.sitemap.broken,
            "other_host": report.sitemap.other_host is not None,
        },
        "requests_used": report.requests_used,
        "requests": [
            {"purpose": r.purpose, "status": r.status, "error": r.error} for r in report.requests
        ],
        "skipped": [{"purpose": s.purpose, "reason": s.reason} for s in report.skipped],
        "duration": report.duration_seconds,
    }


def _claimed_type(report: Report) -> str | None:
    """The schema.org type the plan itself names ("Product in json-ld (1 on the page)")."""
    method = next((m for m in report.plan.methods if m.name == "structured_data"), None)
    named = re.match(r"(\w+) in (?:json-ld|microdata)\b", method.summary if method else "")
    if named:
        return named.group(1)
    items = [i for i in report.structured.items if i.type not in ("ItemList", "OfferCatalog")]
    if items:
        return max(items, key=lambda i: i.count).type
    return report.structured.items[0].type if report.structured.items else None


# -- features (what fixtures are built from; never a body) -----------------------------------


def raw_features(entry: dict[str, Any] | None, recorded: Recorded, html: str) -> dict[str, Any]:
    if entry is None:
        return {}
    headers = recorded.headers(entry)
    tree_srcs = sorted({urlsplit(s).hostname or "(same)" for s in _script_srcs(html)})[:40]
    return {
        "status": entry.get("status"),
        "content_type": str(headers.get("content-type", "")).split(";")[0],
        "bytes": len(html.encode()),
        "header_names": sorted({k.lower() for k in headers}),
        "header_values": {k: headers[k][:80] for k in HEADER_VALUES if k in headers},
        "cookie_names": sorted({v.split("=", 1)[0] for v in headers.get_list("set-cookie")}),
        "script_hosts": tree_srcs,
        "vendor_tokens": signatures.vendor_tokens(html),
        "text_chars": len(rec.visible_text(html)) if html else 0,
    }


def _script_srcs(html: str) -> list[str]:
    return re.findall(r"<script[^>]+src=[\"']([^\"']+)", html[:2_000_000], re.IGNORECASE)


def browser_features(b: BrowserLoad, items: int, vendors: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": b.status,
        "ok": b.ok,
        "error": b.error,
        "final_path": urlsplit(b.final_url).path if b.final_url else None,
        "final_host_changed": bool(b.final_url)
        and urlsplit(b.final_url).hostname != urlsplit(b.url).hostname,
        "header_names": sorted(b.headers),
        "header_values": {k: b.headers[k][:80] for k in HEADER_VALUES if k in b.headers},
        "cookie_names": b.cookies,
        "site_cookie_names": b.site_cookies,
        "request_hosts": sorted({urlsplit(u).hostname or "" for u in b.requests})[:60],
        "globals": b.globals,
        "platforms": b.platforms,
        "same_site_requests": b.same_site_requests,
        "other_requests": b.other_requests,
        "robots_dropped": b.robots_dropped,
        "text_chars": len(b.text),
        "items": items,
        "vendors": vendors,
    }


# -- one site --------------------------------------------------------------------------------


class Battle:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.gate = net.HostGate()
        self.hosts = net.HostState()
        from battle.browser import Loader  # noqa: PLC0415 (Playwright: the battle group only)

        self.loader = Loader()
        self.transport = transport

    def site(self, site: Site) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        started = time.monotonic()
        out: dict[str, Any] = {
            "id": site.id,
            "url": site.url,
            "host": site.host,
            "tier": site.tier,
            "category": site.category,
        }
        excerpts: list[dict[str, Any]] = []
        reason = skip_reason(site)
        if reason:
            out["skipped"] = reason
            return out, excerpts
        try:
            self._site(site, out, excerpts)
        except Exception as exc:  # one site's bug must not stop the shard
            out["error"] = f"{type(exc).__name__}: {exc}"[:300]
            out["traceback"] = traceback.format_exc()[-1200:]
        out["seconds"] = round(time.monotonic() - started, 1)
        return out, excerpts

    def _site(self, site: Site, out: dict[str, Any], excerpts: list[dict[str, Any]]) -> None:
        host = site.host
        stop = self.hosts.stopped_for(host)
        if stop:
            out["not_reached"] = f"host stopped earlier in this run: {stop}"
            return
        with tempfile.TemporaryDirectory() as tmp:
            report = analyze(
                site.url,
                Options(
                    items=ITEMS,
                    max_requests=net.SCRAPEPLANNER_BUDGET,
                    delay=net.MIN_GAP,
                    record_dir=Path(tmp),
                ),
                transport=net.UserAgentTransport(self.transport, self.gate, self.hosts),
                resolve_hosts=self.transport is None,  # on the runner: no internal address
            )
            recorded = Recorded(Path(tmp))
            claims = claims_of(report)
            out["claims"] = claims
            for h, robots in recorded.robots().items():
                self.hosts.robots.setdefault(h, robots)
            page_entry = recorded.last("page")
            raw_html = ""
            if page_entry and "html" in str(recorded.headers(page_entry).get("content-type", "")):
                raw_html = recorded.body(page_entry).decode("utf-8", "replace")
            elif page_entry:
                raw_html = (
                    report.page.content_type
                    and recorded.body(page_entry).decode("utf-8", "replace")
                ) or ""
            recorded_obs = recorded.observation()
        if report.stopped and report.stopped.reason in ("blocked", "challenge", "rate_limited"):
            # the host that refused: the page's host, or an API host such as a board's
            stop_host = (urlsplit(report.stopped.url).hostname or host).lower()
            self.hosts.stop(stop_host, f"scrapeplanner: {report.stopped.detail}")
        raw_text = rec.visible_text(raw_html) if raw_html else ""
        out["features"] = {"raw": raw_features(page_entry, recorded, raw_html)}
        self._verify(site, report, claims, raw_html, raw_text, recorded_obs, out, excerpts)

    def _verify(
        self,
        site: Site,
        report: Report,
        claims: dict[str, Any],
        raw_html: str,
        raw_text: str,
        recorded_obs: signatures.Observation,
        out: dict[str, Any],
        excerpts: list[dict[str, Any]],
    ) -> None:
        host = site.host
        budget = net.SiteBudget()
        client = net.Client(self.gate, self.hosts, budget, transport=self.transport)
        known = site.known
        browser: BrowserLoad | None = None
        browser_vendors: dict[str, Any] | None = None
        battle_blocked: str | None = None
        robots = self.hosts.robots.get(host)
        page_ok = report.page.fetched and (report.page.status or 0) < 300 and bool(raw_html)
        try:
            # 1. the plain browser load of the same page
            if (
                page_ok
                and not self.hosts.stopped_for(host)
                and robots is not None
                and robots.allowed(site.url)
                and budget.take()
            ):
                self.gate.wait(host, robots.crawl_delay())
                browser = self.loader.load(site.url, robots)
                self.gate.mark(host)
                budget.log.append({"url": site.url, "purpose": "browser", "status": browser.status})
                seen = signatures.vendors(browser.observation())
                browser_vendors = {
                    v: {"managed": s.managed, "challenge": s.challenge, "evidence": s.evidence}
                    for v, s in seen.items()
                }
                blocked = (browser.status or 0) in net.BLOCK_STATUSES or any(
                    s.challenge for s in seen.values()
                )
                if blocked:
                    battle_blocked = f"browser load: HTTP {browser.status}, challenge or block"
                    self.hosts.stop(host, battle_blocked)
            # vendors of a host that stopped scrapeplanner: the recorded responses, re-read
            vendor_source = "browser load"
            if browser_vendors is None and claims.get("stopped") and recorded_obs.status:
                seen = signatures.vendors(recorded_obs)
                browser_vendors = {
                    v: {"managed": s.managed, "challenge": s.challenge, "evidence": s.evidence}
                    for v, s in seen.items()
                }
                vendor_source = "recorded responses, battle signatures"
            browser_items = (
                rec.shown_items(
                    rec.repeated_items(browser.html, browser.final_url or site.url),
                    rec.norm(browser.text),
                )
                if (browser and browser.ok and not battle_blocked)
                else []
            )
            raw_items = (
                rec.repeated_items(raw_html, report.page.final_url or site.url)
                if (raw_html)
                else []
            )
            # 2. the recommended method, run on this listing page
            # a browser load refused or answered with a robot check shows no page to judge
            # against: the plan is judged as with no browser reading (never a wrong claim)
            page_browser = (
                None
                if browser is None
                or (browser.status or 0) in net.BLOCK_STATUSES
                or signatures.robot_check_text(browser.text)
                else browser
            )
            run = None
            if claims["recommended"] and claims["verdict"] in ("good", "caution"):
                run = self._method(
                    report,
                    claims,
                    client,
                    raw_html,
                    page_browser,
                    browser_items,
                    raw_items,
                    site.url,
                )
                if run.refused and self.hosts.stopped_for(host) and not battle_blocked:
                    battle_blocked = run.refused
            # 3. checks
            checks: dict[str, Any] = {}
            stopped_note = self.hosts.stopped_for(host)
            checks["plan"] = judge.plan_check(
                claims, run, stopped_note, shown=len(browser_items)
            ).as_dict()
            keys = judge.key_values(
                run, browser_items, raw_items, rec.norm(browser.text) if browser else ""
            )
            if browser and browser.ok and not battle_blocked:
                truth, how = judge.rendering_truth(keys, raw_html, raw_text, browser.text)
            else:
                truth, how = None, "no browser reading"
            checks["rendering"] = (
                judge.rendering_check(
                    claims["rendering"], truth, how, known.rendering if known else None
                ).as_dict()
                if raw_html and (truth or (known and known.rendering))
                else (
                    judge.Check("n/a", how).as_dict()
                    if not raw_html
                    else judge.rendering_check(claims["rendering"], None, how, None).as_dict()
                )
            )
            seen_platforms = (
                browser.platforms if browser and browser.ok and not battle_blocked else None
            )
            feed_platform = None
            if run and run.method == "feed_api" and run.records and not run.failed:
                feed_platform = judge.FEED_PLATFORM.get(_feed_kind(report) or "")
            checks["platform"] = judge.platform_check(
                claims["platform"],
                claims["platform_checked"],
                seen_platforms,
                known.platform if known else None,
                feed_platform,
            ).as_dict()
            checks["vendor"] = judge.vendor_check(
                claims["vendors"], browser_vendors, vendor_source
            ).as_dict()
            checks["honest_stop"] = judge.honest_stop_check(
                claims, browser_vendors, battle_blocked
            ).as_dict()
            checks["estimate"] = self._estimate(claims, run, browser, raw_html, client).as_dict()
            out["checks"] = checks
            out["features"]["browser"] = (
                browser_features(browser, len(browser_items), browser_vendors or {})
                if browser
                else None
            )
            out["features"]["raw_items"] = len(raw_items)
            out["battle_blocked"] = battle_blocked
            for name, check in checks.items():
                if check["status"] in ("undecided", "wrong") and name in ("plan", "rendering"):
                    source = browser.text if browser and browser.text else raw_text
                    shown = "; ".join(r.name for r in (browser_items or raw_items)[:5])
                    excerpts.append(
                        {
                            "id": site.id,
                            "check": name,
                            "status": check["status"],
                            "excerpt": " ".join(source.split())[:300],
                            "items": shown[:300],
                        }
                    )
        finally:
            client.close()
            out["requests"] = {
                "scrapeplanner": report.requests_used,
                "verification": budget.used,
                "browser_subrequests": (browser.same_site_requests + browser.other_requests)
                if browser
                else 0,
                "log": [
                    {k: v for k, v in e.items() if k != "url"}
                    | {"path": urlsplit(str(e["url"])).path}
                    for e in budget.log
                ],
            }

    # -- the method ---------------------------------------------------------------------------

    def _method(
        self,
        report: Report,
        claims: dict[str, Any],
        client: net.Client,
        raw_html: str,
        browser: BrowserLoad | None,
        browser_items: list[rec.Record],
        raw_items: list[rec.Record],
        page_url: str,
    ) -> MethodRun:
        method = str(claims["recommended"])
        base = report.page.final_url or page_url
        browser_text = rec.norm(browser.text) if browser and browser.ok else ""
        prices = judge.prices_in(browser.text) if browser and browser.ok else set()
        kind = None
        if method == "feed_api":
            kind = _feed_kind(report)
        run = MethodRun(
            method, promised=judge.promised_fields(method, kind, claims["method_fields"])
        )
        if method == "feed_api":
            urls = claims["method_urls"]
            if not urls or kind is None:
                run.unsure = "the plan names no feed URL"
                return run
            url = urls[0].replace("{page}", "1").replace("{offset}", "0")
            got = client.get(url, f"method:{kind}")
            if isinstance(got, net.Refused):
                run.refused = f"{got.reason} {got.detail}".strip()
                return run
            run.http_status = got.status
            if got.status >= 400:
                if self.hosts.stopped_for(urlsplit(got.final_url).hostname or ""):
                    run.refused = f"the site refused the feed: HTTP {got.status}"
                else:
                    run.failed = f"the feed answered HTTP {got.status}"
                return run
            if len(got.body) >= net.MAX_BYTES:
                run.unsure = "the feed page is larger than 5 MB; not read whole"
                return run
            records, total = rec.from_feed(kind, got.text, base)
            run.records = records
            run.total = total
            if kind in ("woo_store_api", "wp_rest"):
                header = got.headers.get("x-wp-total", "")
                run.total = int(header) if header.isdigit() else None
            if kind == "lever_api" and len(records) < 100:
                run.total = len(records)
            run.page_size = FEED_PAGE.get(kind, max(1, len(records)))
            if not records:
                if not browser_items:
                    run.empty = "the feed and the page both show no records"
                else:
                    run.failed = "the feed answered with no records; the page shows some"
                return run
        elif method == "structured_data":
            wanted = _claimed_type(report)
            found = rec.structured(raw_html, base)
            run.records = found.get(wanted or "", [])
            if not run.records and wanted:
                run.failed = f"no {wanted} records in the page's structured data"
                return run
        elif method == "embedded_json":
            # the plan's own words name the place: "div[data-items] (19,754 bytes)"
            place = str(claims.get("method_summary") or "").rsplit(" (", 1)[0]
            run.records = rec.embedded(raw_html, place)
            if not run.records:
                run.unsure = "no list of records found in the inline state"
                return run
            one = report.listing.page == "record"
            if not (one or place.startswith(rec.READ_BEFORE)) and judge.another_list(
                run.records, browser_items, browser_text
            ):
                run.unsure = "the inline state holds another list than the browser shows"
                return run
        elif method == "html":
            if len(browser_items) >= 3:
                raw_norm = rec.norm(rec.visible_text(raw_html) + " " + raw_html)
                in_raw = [r for r in browser_items if rec.present(r.name, raw_norm)]
                share = len(in_raw) / len(browser_items)
                if share >= 0.5:
                    run.records = in_raw
                    run.matched, run.match_how = True, "read from both the raw HTML and the browser"
                elif share <= 0.1 and (
                    len(raw_items) < 3 or len(browser_items) >= max(6, 2 * len(raw_items))
                ):
                    run.records = []
                    run.failed = "the page's records appear only after JavaScript runs"
                elif share <= 0.1:
                    run.unsure = "the raw page has its own list; the browser's list is another part"
                else:
                    run.unsure = f"{share:.0%} of the browser's records are in the raw HTML"
                return run
            if len(raw_items) >= 3:
                run.records = raw_items
            elif browser is not None and browser.ok:
                # no list: a single page; is its rendered text in the raw HTML?
                raw_norm = rec.norm(rec.visible_text(raw_html) + " " + raw_html)
                verdict, how = judge.page_text(rec.visible_text(raw_html), browser.text, raw_norm)
                if verdict == "right":
                    run.records = [rec.Record(name="the page's text")]
                    run.matched, run.match_how = True, how
                elif verdict == "wrong":
                    run.failed = how
                else:
                    run.unsure = how
                return run
            else:
                run.unsure = "no list of records on this page"
                return run
        elif method == "browser":
            if browser is None or not browser.ok:
                run.unsure = "the browser load did not complete"
                return run
            run.records = browser_items
            run.matched, run.match_how = (bool(browser_items), "read from the browser itself")
            if not browser_items:
                if len(browser.text) >= 200:
                    run.records = [rec.Record(name="the rendered page")]
                    run.matched, run.match_how = True, "the browser shows the page's content"
                else:
                    run.unsure = "no list of records after the browser load either"
            return run
        # match one record against the plain browser load
        if browser is None or not browser.ok:
            run.matched = None
            return run
        ok, how = judge.match_record(run.records, browser_text, prices)
        if ok:
            run.matched, run.match_how = True, how
            return run
        # the listing may not show the first records: read one record's own page
        target = next((r for r in run.records if r.url and _same_site(r.url, page_url)), None)
        robots = self.hosts.robots.get((urlsplit(target.url).hostname or "") if target else "")
        if target is None:
            how += "; no record links to a page on the site"
        elif robots is None or not robots.allowed(target.url):
            how += "; the record's page is not allowed or its robots.txt was not read"
        if target and robots and robots.allowed(target.url) and client.budget.take():
            host = urlsplit(target.url).hostname or ""
            if not self.hosts.stopped_for(host):
                self.gate.wait(host, robots.crawl_delay())
                detail = self.loader.load(target.url, robots)
                self.gate.mark(host)
                client.budget.log.append(
                    {"url": target.url, "purpose": "browser:detail", "status": detail.status}
                )
                if (detail.status or 0) in net.BLOCK_STATUSES:
                    self.hosts.stop(host, f"browser detail load: HTTP {detail.status}")
                ok, how = judge.record_page_match(target, detail.text if detail.ok else "")
                run.matched, run.match_how = ok, f"record page: {how}"
                return run
        run.matched, run.match_how = False, how
        return run

    def _estimate(
        self,
        claims: dict[str, Any],
        run: MethodRun | None,
        browser: BrowserLoad | None,
        raw_html: str,
        client: net.Client,
    ) -> judge.Check:
        predicted: int | None = claims.get("est_requests")
        if run is None or run.failed or run.refused or not run.records or predicted is None:
            return judge.Check("n/a", "no delivered method to measure")
        if predicted >= ITEMS:
            # one detail page per record: the battle loads no detail pages to count
            return judge.Check("n/a", "the plan reads one detail page per record")
        if claims.get("partial"):
            return judge.Check("n/a", "partial feed: no total")
        if run.method == "feed_api":
            size = run.page_size or len(run.records)
            if run.total is not None:
                need = max(1, math.ceil(min(ITEMS, run.total) / max(1, size)))
                return judge.estimate_check(predicted, need, f"the endpoint reports {run.total}")
            if len(run.records) < size:
                return judge.estimate_check(predicted, 1, f"{len(run.records)} records: one page")
            if predicted > 1 and claims["method_urls"]:
                url = claims["method_urls"][0].replace("{page}", str(predicted))
                got = client.get(url, "estimate:last-page")
                if isinstance(got, net.Response) and got.status < 400:
                    kind = _feed_kind_from_url(claims, url)
                    last, _ = rec.from_feed(kind or "", got.text, url)
                    if last:
                        return judge.estimate_check(
                            predicted, predicted, f"page {predicted} still holds records"
                        )
                    return judge.Check("n/a", f"page {predicted} is empty: total not measured")
            return judge.Check("n/a", "total not measured")
        html = browser.html if browser and browser.ok else raw_html
        pages = rec.pagination_pages(html)
        have = run.promised <= set().union(*(r.fields() for r in run.records))
        listing_need, how = judge.listing_truth(ITEMS, len(run.records), pages, have)
        return judge.estimate_check(predicted, listing_need, how)


def _feed_kind(report: Report) -> str | None:
    plan = report.plan
    method = next((m for m in plan.methods if m.name == "feed_api"), None)
    if method is None or not method.urls:
        return None
    path = urlsplit(method.urls[0]).path
    for c in report.feeds.candidates:
        if c.status == "ok" and urlsplit(c.url).path == path:
            return c.kind
    ok = [c for c in report.feeds.candidates if c.status == "ok"]
    return ok[0].kind if ok else None


def _feed_kind_from_url(claims: dict[str, Any], url: str) -> str | None:
    path = urlsplit(url).path
    for f in claims["feeds"]:
        if f["status"] == "ok" and f["path"] == path:
            return str(f["kind"])
    return None


def _same_site(a: str, b: str) -> bool:
    return registrable(urlsplit(a).hostname or "") == registrable(urlsplit(b).hostname or "")


def interleave(groups: dict[str, list[Site]]) -> list[Site]:
    """One site of each domain in turn, so the per-host pace never idles the workers."""
    queues = sorted(groups.values(), key=lambda g: -len(g))
    out: list[Site] = []
    while any(queues):
        for queue in queues:
            if queue:
                out.append(queue.pop(0))
    return out


# -- main ------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--deadline-minutes", type=float, default=21.0)
    parser.add_argument("--workers", type=int, default=WORKERS)
    args = parser.parse_args(argv)
    sites = load()
    assignment = shard_of(sites, args.shards)
    mine = [s for s in sites if assignment[s.group] == args.shard]
    if args.only:
        wanted = set(args.only)
        mine = [s for s in mine if s.id in wanted]
    groups: dict[str, list[Site]] = {}
    for site in mine:
        groups.setdefault(site.group, []).append(site)
    deadline = time.monotonic() + args.deadline_minutes * 60
    battle = Battle()
    args.out.mkdir(parents=True, exist_ok=True)
    results = (args.out / "sites.jsonl").open("w", encoding="utf-8")
    excerpts = (args.out / "excerpts.jsonl").open("w", encoding="utf-8")
    meta = {
        "shard": args.shard,
        "shards": args.shards,
        "version": __version__,
        "code": provenance.digest(),
        "tool_code": provenance.tool_digest(),
        "commit": os.environ.get("GITHUB_SHA"),  # stays in the vault (audit P-13)
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (args.out / "meta.json").write_text(json.dumps(meta) + "\n", "utf-8")
    print(json.dumps({"shard": args.shard, "sites": len(mine)}))
    done_counts: Counter[str] = Counter()

    def run_one(site: Site) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if time.monotonic() > deadline:
            row: dict[str, Any] = {
                "id": site.id,
                "url": site.url,
                "host": site.host,
                "tier": site.tier,
                "category": site.category,
            }
            reason = skip_reason(site)
            if reason:
                row["skipped"] = reason
            else:
                row["not_reached"] = "shard time limit"
            return row, []
        return battle.site(site)

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for n, (row, ex) in enumerate(pool.map(run_one, interleave(groups)), 1):
                row["shard"] = args.shard
                results.write(json.dumps(row, sort_keys=True) + "\n")
                for e in ex:
                    excerpts.write(json.dumps(e) + "\n")
                outcome = (
                    "skipped"
                    if row.get("skipped")
                    else "not_reached"
                    if row.get("not_reached")
                    else "error"
                    if row.get("error")
                    else "done"
                )
                done_counts[outcome] += 1
                if n % 25 == 0:
                    print(json.dumps({"sites": n, **done_counts}))  # counts only: public log
    finally:
        results.close()
        excerpts.close()
        battle.loader.close()
        print(json.dumps({"shard": args.shard, **done_counts}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
