"""Re-score a stored battle run with the current planner and readings, without a request.

Usage::

    python -m battle.rescore --run battle-2026-12-09-6            # write the re-scored run
    python -m battle.rescore --run battle-2026-12-09-6 --replay   # replay check only

A stored run keeps scrapeplanner's claims (what its detectors found), the battle's readings
(features, checks, short excerpts) and never a page body. The re-score:

1. plans every reached site again: the planner's inputs are rebuilt from the stored claims
   (feeds, structured data, inline state, the rendering measures, platform, vendors, the
   stop) and ``build_plan`` runs on them. ``--replay`` checks the rebuild first: with the
   stored rendering verdict, the plans must come out as stored.
2. judges again only what the stored readings can judge: a changed rendering claim against
   the stored rendering truth, a new browser plan against the stored browser load, a new
   HTML plan against the stored share of the browser's records in the raw HTML, and the
   readings corrected since (a robot-check text in a stored excerpt, a browser reading
   thinner than the raw page, a browser list not shown as text). A new plan the stored
   readings cannot judge is undecided: it counts as not worked until it is reviewed.
3. writes ``results/<run>-rescored/`` and ``review/<run>-rescored.yaml`` in the vault and
   the aggregate ``proof/runs/<run>-rescored.json``, named as a re-scored stored run.

A fix whose effect needs a request the stored run did not make (a probe in another order)
is not counted here; the next battle run measures it.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import UTC, date, datetime
from typing import Any, Literal
from urllib.parse import urljoin

from battle import collect, judge, metrics, provenance, signatures, vault
from battle.run import ITEMS
from scrapeplanner.detectors import rendering
from scrapeplanner.models import (
    AntiBotReport,
    EmbeddedBlob,
    EmbeddedStateReport,
    FeedCandidate,
    FeedsReport,
    ListingReport,
    PageInfo,
    Plan,
    PlatformReport,
    RenderingReport,
    RobotsReport,
    SitemapReport,
    StopInfo,
    StructuredDataReport,
    StructuredItem,
    VendorHit,
)
from scrapeplanner.planner import Findings, build_plan

SUFFIX = "-rescored"
BASE_DELAY = 2.0
"""The battle runs scrapeplanner with a 2-second delay (docs/battle.md)."""
_LOCATORS = {
    "next_data": "script#__NEXT_DATA__",
    "nuxt_data": "script#__NUXT_DATA__",
    "next_flight": "self.__next_f.push",
    "nuxt_state": "window.__NUXT__",
    "apollo_state": "window.__APOLLO_STATE__",
}
_TEXT_LINKS = re.compile(r"([\d,]+) characters of text, ([\d,]+) links")
_DATA_IN = re.compile(r"(?:data in|also in) (\S+)")
_SHARE = re.compile(
    r"(\d+)% of (\d+) key values in the raw HTML \((\d+)% as visible text\), (\d+)% after load"
)


# -- 1. the planner's inputs, rebuilt from the stored claims ---------------------------------


def _number(text: str) -> int:
    return int(text.replace(",", ""))


def _blobs(claims: dict[str, Any]) -> list[EmbeddedBlob]:
    """Inline state with its locator: stored since 10 Dec 2026; before, the planner's own
    words name the largest blob of 5 KB or more, and the framework kinds have fixed names."""
    named = None
    for reason in claims.get("rendering_reasons") or []:
        if m := _DATA_IN.search(reason):
            named = m.group(1)
    summary = str(claims.get("method_summary") or "")
    if claims.get("recommended") == "embedded_json" and " (" in summary:
        named = summary.split(" (", 1)[0]
    out = []
    for blob in claims.get("embedded") or []:
        locator = blob.get("locator") or _LOCATORS.get(blob["kind"], "")
        if not blob.get("locator") and named and blob["bytes"] >= rendering.MIN_DATA_BLOB_BYTES:
            locator, named = named, None  # the first data blob is the one the words name
        out.append(
            EmbeddedBlob(
                kind=blob["kind"],
                locator=locator or "?",
                bytes=blob["bytes"],
                records=blob.get("records"),  # counted since 0.2.2
                matches_page=blob.get("matches_page"),
            )
        )
    return out


def _rendering(
    claims: dict[str, Any], key_types: list[str], blobs: list[EmbeddedBlob]
) -> RenderingReport:
    reasons = list(claims.get("rendering_reasons") or [])
    links = claims.get("links")
    if links is None:
        found = next((m for r in reasons if (m := _TEXT_LINKS.search(r))), None)
        links = _number(found.group(2)) if found else 0
    text = int(claims.get("text_chars") or 0)
    noscript = claims.get("noscript")
    if noscript is None:
        noscript = any("<noscript> asks for JavaScript" in r for r in reasons)
    script_bytes = claims.get("script_bytes")
    if script_bytes is None:
        # not stored before 10 Dec 2026: a thin page planned for a browser or its inline
        # state without an empty app root had scripts outweighing its text tenfold
        thin_call = claims.get("rendering") in ("browser_likely", "embedded_json")
        scripted = thin_call and text < rendering.MIN_TEXT_CHARS and not claims.get("app_shell")
        script_bytes = 10 * max(text, 1) + 1 if scripted else 0
    return RenderingReport(
        verdict=claims.get("rendering") or "unknown",
        html_bytes=int(claims.get("html_bytes") or 0),
        text_chars=text,
        dense_chars=int(claims.get("dense_chars") or 0),  # stored since 0.2.2
        links=int(links),
        script_bytes=int(script_bytes),
        external_scripts=int(claims.get("external_scripts") or 0),  # stored from 13 Dec 2026
        app_shell=bool(claims.get("app_shell")),
        noscript_warning=bool(noscript),
        reasons=[r for r in reasons if r in ("<noscript> asks for JavaScript",)]
        + [r for r in reasons if r.startswith("empty app root")],
    )


def findings(row: dict[str, Any], replan_rendering: bool = True) -> Findings:
    c = row["claims"]
    url = row["url"]
    stop = c.get("stopped")
    stopped = None
    if stop:
        where = urljoin(url, stop.get("path") or "/") if stop.get("page_served") else url
        stopped = StopInfo(reason=stop["reason"], url=where, detail=stop.get("detail") or "")
    # what a list holds is stored in runs after battle-2026-12-26; before, the plan says it:
    # a list that it did not count held names, not records
    counted = "usable" not in c or "structured_data" in c["usable"]
    unsaid: Literal["names"] | None = None if counted else "names"
    items = [
        StructuredItem(
            type=s["type"],
            source=s["source"],
            count=s["count"],
            nested=s.get("nested") or 0,
            entries=s.get("entries"),
            entries_hold=s.get("entries_hold", unsaid if s.get("entries") else None),
            fields=s["fields"],
        )
        for s in c.get("structured") or []
    ]
    # the records of the raw page, stored since 0.2.2; without them the planner decides as
    # it did, by the amount of text
    listing = ListingReport.model_validate(c.get("listing") or {})
    key_types = c.get("key_types")
    if key_types is None:
        key_types = sorted({i.type for i in items})
    blobs = _blobs(c)
    platform = PlatformReport(
        name=c["platform"],
        frameworks=list(c.get("frameworks") or []),
        evidence=list(c.get("platform_evidence") or []),
        checked=bool(c.get("platform_checked")),
    )
    render = _rendering(c, key_types, blobs)
    if replan_rendering and (listing.checked or c.get("rendering") not in (None, "unknown")):
        found = StructuredDataReport(items=items, key_types=key_types)
        render = rendering.decide(
            render,
            rendering.record_types(found, listing),
            rendering.data_blobs(EmbeddedStateReport(blobs=blobs)),
            rendering.client_library(platform),
            listing,
        )
    if c.get("wall"):
        render.verdict = "unknown"  # as analyze() does: the page asked for was not seen
    delay = float(c.get("delay") or BASE_DELAY)
    return Findings(
        page=PageInfo(
            url=url,
            final_url=url,
            fetched=c.get("page_status") is not None,
            status=c.get("page_status"),
            wall=c.get("wall"),
        ),
        robots=RobotsReport(
            url=urljoin(url, "/robots.txt"),
            crawl_delay=delay if delay > BASE_DELAY else None,
        ),
        sitemap=SitemapReport(
            kind=(c.get("sitemap") or {}).get("kind"),
            url_count=(c.get("sitemap") or {}).get("urls"),
            broken=bool((c.get("sitemap") or {}).get("broken")),
        ),
        platform=platform,
        antibot=AntiBotReport(
            vendors=[
                VendorHit(
                    vendor=v,
                    status=hit["status"],
                    bot_management=hit["bot_management"],
                    evidence=hit.get("evidence") or [],
                )
                for v, hit in (c.get("vendors") or {}).items()
            ],
            challenged=bool(c.get("challenged")),
        ),
        structured=StructuredDataReport(items=items, key_types=key_types),
        embedded=EmbeddedStateReport(blobs=blobs),
        rendering=render,
        feeds=FeedsReport(
            candidates=[
                FeedCandidate(
                    kind=f["kind"],
                    url=urljoin(url, f.get("path") or "/"),
                    status=f["status"],
                    http_status=f.get("http"),
                    items_seen=f.get("items"),
                    total_items=f.get("total"),
                    matches_page=f.get("matches_page"),
                )
                for f in c.get("feeds") or []
            ]
        ),
        stopped=stopped,
        listing=listing,
        items=ITEMS,
        base_delay=BASE_DELAY,
        today=date.fromisoformat(str(row.get("finished_at") or "2026-12-09")[:10]),
    )


def replanned(row: dict[str, Any], replan_rendering: bool = True) -> tuple[Plan, Findings]:
    f = findings(row, replan_rendering)
    return build_plan(f), f


def plans_again(row: dict[str, Any]) -> bool:
    """Rows the planner can plan again: a page served and a plan made (a verdict of not a
    fit or unknown comes from robots.txt, a block or an unserved page, none of which the
    rules since change)."""
    c = row.get("claims") or {}
    return bool(row.get("checks")) and c.get("verdict") in ("good", "caution")


# -- 2. judge again what the stored readings can judge ---------------------------------------


def _excerpt_robot_check(row: dict[str, Any], excerpts: dict[str, list[str]]) -> bool:
    browser = (row.get("features") or {}).get("browser") or {}
    if (browser.get("text_chars") or 0) >= signatures.ROBOT_CHECK_TEXT_CHARS:
        return False
    return any(signatures.robot_check_text(t) for t in excerpts.get(row["id"], []))


def _html_from_stored(row: dict[str, Any]) -> judge.Check:
    """An HTML plan judged from the stored readings: the share of the browser's records in
    the raw HTML (the rendering check's key values when the browser showed a list)."""
    f = row.get("features") or {}
    browser = f.get("browser") or {}
    rc = (row.get("checks") or {}).get("rendering") or {}
    m = _SHARE.search(str(rc.get("reason", "")))
    items = int(browser.get("items") or 0)
    raw_items = int(f.get("raw_items") or 0)
    if not browser.get("ok"):
        return judge.Check("undecided", "re-scored: no browser reading to judge the HTML plan")
    if m and int(m.group(4)) >= 50:
        share, visible = int(m.group(1)) / 100, int(m.group(3)) / 100
        if items >= 3 and _number(m.group(2)) == min(items, 20):
            data = {"method": "html", "records": items, "fields": ["name"], "promised": ["name"]}
            if share >= 0.5:
                return judge.Check(
                    "right", "re-scored: the browser's records are in the raw HTML", data
                )
            if share <= 0.1 and (raw_items < 3 or items >= max(6, 2 * raw_items)):
                return judge.Check(
                    "wrong", "the page's records appear only after JavaScript runs", data
                )
        was = (row.get("checks") or {}).get("plan") or {}
        if items < 3 and (was.get("label") or was.get("status")) == "right" and visible >= 0.5:
            # no list in the browser: the key values are the stored plan's records, verified
            # in the browser, and the raw HTML shows them as text
            data = {"method": "html", "fields": ["name"], "promised": ["name"]}
            return judge.Check(
                "right", "re-scored: the verified records are visible text in the raw HTML", data
            )
    return judge.Check("undecided", "re-scored: the stored readings cannot judge the HTML plan")


def _browser_from_stored(row: dict[str, Any]) -> judge.Check:
    browser = (row.get("features") or {}).get("browser") or {}
    if not browser.get("ok"):
        return judge.Check("undecided", "the browser load did not complete")
    data = {"method": "browser", "promised": ["name"]}
    if (browser.get("items") or 0) > 0:
        return judge.Check("right", "re-scored: read from the browser itself", data)
    if (browser.get("text_chars") or 0) >= 200:
        return judge.Check("right", "re-scored: the browser shows the page's content", data)
    return judge.Check("undecided", "no list of records after the browser load either", data)


def rejudge(
    row: dict[str, Any], excerpts: dict[str, list[str]], tally: Counter[str]
) -> dict[str, Any]:
    out = copy.deepcopy(row)
    if not out.get("checks") or not out.get("claims"):
        return out
    claims, checks = out["claims"], out["checks"]
    old = copy.deepcopy(claims)
    if plans_again(row):
        plan, f = replanned(row)
        method = next((m for m in plan.methods if m.name == plan.recommended), None)
        claims.update(
            verdict=plan.verdict,
            recommended=plan.recommended,
            delay=plan.rate.delay_seconds,
            rendering=f.rendering.verdict,
            usable=[m.name for m in plan.methods if m.usable],
        )
        if plan.recommended != old["recommended"]:
            claims.update(
                est_requests=method.est_requests if method else None,
                method_summary=method.summary if method else None,
                method_fields=method.fields if method else [],
                partial=method.partial if method else None,
            )
    blocked = row.get("battle_blocked")
    if not blocked and _excerpt_robot_check(row, excerpts):
        blocked = "browser load: a robot check page (a reading corrected since)"
        out["battle_blocked"] = blocked
        browser = out["features"].get("browser") or {}
        vendors = dict(browser.get("vendors") or {})
        vendors["own_check"] = {"managed": True, "challenge": True, "evidence": ["text"]}
        checks["vendor"] = judge.vendor_check(claims["vendors"], vendors, "browser load").as_dict()
        checks["rendering"] = judge.Check("undecided", "cannot tell; no browser reading").as_dict()
        tally["robot check page"] += 1
    changed_plan = claims.get("recommended") != old.get("recommended")
    if blocked and not row.get("battle_blocked") and checks["plan"]["status"] != "n/a":
        # judged against a robot-check page: no browser reading to judge against
        checks["plan"] = judge.Check(
            "undecided", "no browser reading: the browser load met a robot check"
        ).as_dict()
        tally["plan judged against a robot check: undecided"] += 1
    elif changed_plan:
        tally[f"plan {old.get('recommended')} -> {claims.get('recommended')}"] += 1
        new = claims.get("recommended")
        if claims.get("verdict") not in ("good", "caution") or not new:
            checks["plan"] = judge.Check("n/a", "no method recommended").as_dict()
        elif new == "browser":
            checks["plan"] = _browser_from_stored(row).as_dict()
        elif new == "html":
            checks["plan"] = _html_from_stored(row).as_dict()
        else:
            checks["plan"] = judge.Check(
                "undecided", "re-scored: no stored reading of this method"
            ).as_dict()
        checks["estimate"] = judge.Check("n/a", "re-scored: not measured").as_dict()
    else:
        plan_check = checks.get("plan") or {}
        feats = row.get("features") or {}
        browser = feats.get("browser") or {}
        raw_text = int((feats.get("raw") or {}).get("text_chars") or 0)
        reason = str(plan_check.get("reason", ""))
        if plan_check.get("status") == "wrong" and reason.startswith("only "):
            if browser.get("ok") and int(browser.get("text_chars") or 0) * 2 < raw_text:
                checks["plan"] = judge.Check(
                    "undecided", "the browser shows less text than the raw page"
                ).as_dict()
                tally["browser reading thinner than the raw page"] += 1
        elif plan_check.get("status") == "wrong" and plan_check.get("method") == "html":
            m = _SHARE.search(str((checks.get("rendering") or {}).get("reason", "")))
            if m and int(m.group(4)) < 50:
                checks["plan"] = judge.Check(
                    "undecided", "re-scored: the browser's list is not shown as text"
                ).as_dict()
                tally["browser list not shown as text"] += 1
    if claims.get("rendering") != old.get("rendering"):
        said = "raw" if claims["rendering"] in judge.NO_BROWSER else "browser"
        was = "raw" if old.get("rendering") in judge.NO_BROWSER else "browser"
        truth = (checks.get("rendering") or {}).get("truth")
        if said != was and truth:
            status = "right" if said == truth else "wrong"
            checks["rendering"] = judge.Check(
                status, f"re-scored: claimed {said}, stored reading {truth}", {"truth": truth}
            ).as_dict()
            tally[f"rendering {was} -> {said} ({status})"] += 1
    newly_blocked = bool(blocked) and not row.get("battle_blocked")
    stop_claims = (claims.get("verdict"), claims.get("delay"))
    if newly_blocked or stop_claims != (old.get("verdict"), old.get("delay")):
        checks["honest_stop"] = judge.honest_stop_check(claims, None, blocked).as_dict()
    out["rescored"] = {
        "claims_changed": sorted(k for k in claims if claims.get(k) != old.get(k)),
        "checks_changed": sorted(
            k for k in checks if checks[k].get("status") != row["checks"][k].get("status")
        ),
    }
    return out


# -- 3. labels, metrics, files ---------------------------------------------------------------


def carry_labels(
    rows: list[dict[str, Any]], source: list[dict[str, Any]], run: str, own_labels: bool = True
) -> int:
    """The source run's labels hold where the claim and the reading are unchanged; the
    re-scored run's own labels (labels.yaml, run <run>-rescored) replace them."""
    before = {r["id"]: r for r in source}
    labels = collect.load_labels()
    own = {
        (lab["id"], lab["check"]): lab
        for lab in labels
        if own_labels and lab.get("run") == run + SUFFIX
    }
    old = {(lab["id"], lab["check"]): lab for lab in labels if lab.get("run") == run}
    applied = 0
    faults: list[tuple[Any, str]] = []
    for row in rows:
        for check, item in (row.get("checks") or {}).items():
            for key in collect.LABEL_KEYS:
                item.pop(key, None)
            was = ((before[row["id"]].get("checks") or {}).get(check)) or {}
            lab = own.get((row["id"], check))
            if lab is None and (row["id"], check) in old:
                same = {k: v for k, v in was.items() if k not in collect.LABEL_KEYS}
                if same == item:
                    lab = old[(row["id"], check)]
            if lab is None:
                continue
            if fault := collect.label_fault(lab, item["status"]):
                faults.append((lab.get("entry"), fault))
                continue
            collect.set_label(item, lab)
            applied += 1
    collect.refuse(faults)
    return applied


def _excerpts(run: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for path in (collect.results_dir() / run / "shards").glob("shard-*/excerpts.jsonl"):
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                out.setdefault(e["id"], []).append(e.get("excerpt") or "")
    return out


def _commit() -> str:
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "local"
    return sha or "local"


def replay_check(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Plan every reached site from its stored claims, with the stored rendering verdict:
    how many plans come out as stored (method, verdict, delay)."""
    same = 0
    differ: Counter[str] = Counter()
    for row in rows:
        if not plans_again(row):
            continue
        plan, _ = replanned(row, replan_rendering=False)
        c = row["claims"]
        if (plan.recommended, plan.verdict, plan.rate.delay_seconds) == (
            c["recommended"],
            c["verdict"],
            c["delay"],
        ):
            same += 1
        else:
            differ[f"{c['recommended']} -> {plan.recommended}"] += 1
    return {"same": same, "differ": dict(differ)}


def rescore(run: str) -> dict[str, Any]:
    out_dir = collect.results_dir() / run
    source = [json.loads(x) for x in (out_dir / "sites.jsonl").read_text("utf-8").splitlines() if x]
    old = json.loads((out_dir / "metrics.json").read_text("utf-8"))
    for row in source:
        row.setdefault("finished_at", old["meta"]["finished_at"])
    excerpts = _excerpts(run)
    tally: Counter[str] = Counter()
    rows = [rejudge(r, excerpts, tally) for r in source]
    for row in rows:
        row.pop("finished_at", None)
        row.pop("unseen", None)  # today's rules came after these readings
    name = run + SUFFIX
    meta = {
        **{k: v for k, v in old["meta"].items() if k not in ("hold", "status", "review_queue")},
        "run": name,
        "rescore_of": run,
        "rescored_at": datetime.now(UTC).date().isoformat(),
        "version": __import__("scrapeplanner").__version__,
        "code": provenance.digest(),
        "tool_code": provenance.tool_digest(),
        "commit": _commit(),
        "planner_ref": None,
        "workflow_run": os.environ.get("RUN_URL"),
        "actions_minutes": None,
        "rescore": {"requests": 0, "changes": dict(sorted(tally.items()))},
    }
    judged = copy.deepcopy(rows)
    carry_labels(judged, source, run, own_labels=False)
    m = metrics.compute(judged)
    meta["rescore"]["judged_only"] = {  # before the re-score's own labels
        "overall": {k: m["overall"][k] for k in ("plan_worked", "wrong_claims")},
        "tiers": {
            t: {k: m["tiers"][t][k] for k in ("plan_worked", "wrong_claims")} for t in m["tiers"]
        },
    }
    meta["labels_applied"] = carry_labels(rows, source, run)
    meta["rescore"]["own_labels"] = sum(
        1 for lab in collect.load_labels() if lab.get("run") == name
    )
    return collect.measure(rows, meta, name, public_file=collect.in_workflow())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="the stored run to re-score")
    parser.add_argument("--replay", action="store_true", help="replay check only")
    args = parser.parse_args(argv)
    vault.require()
    if args.replay:
        path = collect.results_dir() / args.run / "sites.jsonl"
        rows = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x]
        print(json.dumps(replay_check(rows)))
        return 0
    payload = rescore(args.run)
    o = payload["overall"]
    print(
        json.dumps(
            {
                "run": payload["meta"]["run"],
                "plan_worked": o["plan_worked"]["rate"],
                "wrong": o["wrong_claims"]["k"],
                "review_queue": payload["meta"]["review_queue"],
                "changes": payload["meta"]["rescore"]["changes"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
