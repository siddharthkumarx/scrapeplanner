"""Battle metrics, overall and per tier, with 95% Wilson score intervals."""

from __future__ import annotations

import math
import random
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

from battle.sitelist import TIER_NAMES, TIERS, registrable

Z95 = 1.959964
CHECKS = ("plan", "rendering", "platform", "vendor", "honest_stop", "estimate")
HOLD_REACHED = 0.8
"""A run is held when it reached fewer than this share of the runnable sites..."""
HOLD_TIER_REACHED = 0.5
"""...or fewer than this share of the runnable sites of any tier."""


def wilson(k: int, n: int) -> tuple[float, float] | None:
    """95% Wilson score interval of k successes in n trials (None when n is 0)."""
    if n <= 0:
        return None
    p = k / n
    denom = 1 + Z95**2 / n
    centre = (p + Z95**2 / (2 * n)) / denom
    half = Z95 * math.sqrt(p * (1 - p) / n + Z95**2 / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def status_of(row: dict[str, Any], check: str) -> str | None:
    checks = row.get("checks") or {}
    item = checks.get(check)
    if not item:
        return None
    return str(item.get("label") or item["status"])


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    listed = len(rows)
    skipped_robots = sum(1 for r in rows if r.get("skipped") == "robots")
    skipped_terms = sum(1 for r in rows if r.get("skipped") == "terms")
    runnable = [r for r in rows if not r.get("skipped")]
    reached = [r for r in runnable if "claims" in r]
    out: dict[str, Any] = {
        "sites": listed,
        "skipped_robots": skipped_robots,
        "skipped_terms": skipped_terms,
        "runnable": len(runnable),
        "reached": len(reached),
        "not_reached": len(runnable) - len(reached),
        "errors": sum(1 for r in runnable if r.get("error")),
    }

    def counts(check: str) -> dict[str, int]:
        c = {"right": 0, "wrong": 0, "undecided": 0, "n/a": 0}
        for r in reached:
            s = status_of(r, check)
            if s in c:
                c[s] += 1
        return c

    plan = counts("plan")
    applicable = plan["right"] + plan["wrong"] + plan["undecided"]
    out["plan_worked"] = rate(plan["right"], applicable)
    out["plan_worked"]["undecided"] = plan["undecided"]
    out["wrong_claims"] = rate(plan["wrong"], applicable)
    for check, key in (
        ("rendering", "rendering_accuracy"),
        ("platform", "platform_accuracy"),
        ("vendor", "vendor_accuracy"),
        ("estimate", "estimate_accuracy"),
        ("honest_stop", "honest_stop"),
    ):
        c = counts(check)
        out[key] = rate(c["right"], c["right"] + c["wrong"])
        out[key]["undecided"] = c["undecided"]
    requests = [
        int(r["requests"]["scrapeplanner"]) + int(r["requests"]["verification"])
        for r in reached
        if r.get("requests")
    ]
    sp = [int(r["requests"]["scrapeplanner"]) for r in reached if r.get("requests")]
    out["requests"] = {
        "total": sum(requests),
        "scrapeplanner_total": sum(sp),
        "verification_total": sum(requests) - sum(sp),
        "per_site_mean": round(sum(requests) / len(requests), 2) if requests else None,
        "per_site_max": max(requests) if requests else None,
        "scrapeplanner_max": max(sp) if sp else None,
        "browser_subrequests": sum(
            int(r["requests"].get("browser_subrequests", 0)) for r in reached if r.get("requests")
        ),
    }
    return out


def methods(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Recommended method per reached site, and the sites with no method (not a fit)."""
    out: Counter[str] = Counter()
    for r in rows:
        claims = r.get("claims")
        if not claims:
            continue
        if claims.get("verdict") == "not_a_fit":
            out["not_a_fit"] += 1
        elif claims.get("recommended"):
            out[str(claims["recommended"])] += 1
        else:
            out["none"] += 1
    return dict(sorted(out.items()))


MIN_CATEGORY_SITES = 5
"""A category is published only with at least this many listed pages on as many registrable
domains; smaller ones are folded into "other" (audit P-02: a category of one or two sites is
a per-site row, and so is one of five pages on one domain)."""
OTHER = "other"


def public_category(category: str) -> str:
    """The published grain: the kind of site only, the part of the description before its
    first comma, without any parenthetical detail ("Shopify store, audio (Next.js)" ->
    "Shopify store"). The detail after the comma can name a product or a brand."""
    kind = re.sub(r"\s*\([^)]*\)", "", category).split(",")[0].strip()
    return kind or OTHER


def _breadth(rows: list[dict[str, Any]]) -> int:
    """How many sites a group stands for: its pages, but no more than its domains."""
    return min(len(rows), len({registrable(str(r.get("host", ""))) for r in rows}))


def category_groups(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Rows by published category; every kind under MIN_CATEGORY_SITES pages or domains goes
    to "other", and while "other" itself is under it, the smallest kind joins it."""
    kinds: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        kinds.setdefault(public_category(str(r.get("category", ""))), []).append(r)
    other = kinds.pop(OTHER, [])
    for kind in [k for k, v in kinds.items() if _breadth(v) < MIN_CATEGORY_SITES]:
        other += kinds.pop(kind)
    while other and _breadth(other) < MIN_CATEGORY_SITES and kinds:
        smallest = min(kinds, key=lambda k: (_breadth(kinds[k]), len(kinds[k]), k))
        other += kinds.pop(smallest)
    if other:
        kinds[OTHER] = other
    return kinds


def by_category(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Short numbers per kind of site (such as "Shopify store"), each of at least
    MIN_CATEGORY_SITES listed sites: no site is named and no row narrows to one site."""
    out: dict[str, Any] = {}
    groups = category_groups(rows)
    for category in sorted(groups, key=lambda c: (c == OTHER, c.lower())):
        m = summarise(groups[category])
        out[category] = {
            "sites": m["sites"],
            "reached": m["reached"],
            "skipped": m["skipped_robots"] + m["skipped_terms"],
            "plan_worked": m["plan_worked"],
            "wrong_claims": m["wrong_claims"]["k"],
        }
    return out


BOOTSTRAP_ROUNDS = 2000
BOOTSTRAP_SEED = 20261211


def domain_interval(rows: list[dict[str, Any]], check: str = "plan") -> tuple[float, float] | None:
    """95% interval of a check's right / (right + wrong + undecided) when whole registrable
    domains are resampled (a percentile bootstrap, fixed seed): pages of one domain, such as
    one job-board vendor's boards, are not independent (audit P-04)."""
    per: dict[str, list[int]] = {}
    for r in rows:
        s = status_of(r, check) if "claims" in r else None
        if s not in ("right", "wrong", "undecided"):
            continue
        k_n = per.setdefault(registrable(str(r.get("host", ""))), [0, 0])
        k_n[0] += s == "right"
        k_n[1] += 1
    groups = list(per.values())
    if len(groups) < 2:
        return None
    rng = random.Random(BOOTSTRAP_SEED)  # noqa: S311 (a reproducible statistic, not a secret)
    rates = []
    for _ in range(BOOTSTRAP_ROUNDS):
        pick = [groups[rng.randrange(len(groups))] for _ in groups]
        n = sum(g[1] for g in pick)
        rates.append(sum(g[0] for g in pick) / n if n else 0.0)
    rates.sort()
    lo = rates[int(0.025 * (BOOTSTRAP_ROUNDS - 1))]
    hi = rates[math.ceil(0.975 * (BOOTSTRAP_ROUNDS - 1))]
    return round(lo, 4), round(hi, 4)


def _decided(r: dict[str, Any], check: str) -> str | None:
    s = status_of(r, check)
    return s if s in ("right", "wrong") else None


def scope(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What a rate rests on and what it can be compared with (audit P-04, P-08 to P-11):
    hosts and domains, the largest domains' share, an interval that resamples domains, the
    wrong-claim rate if every undecided case were wrong, the rendering answer "needs a
    browser" against always answering "raw HTML", the vendor rate where a vendor was seen,
    and the platform rate where a platform exists."""
    reached = [r for r in rows if not r.get("skipped") and "claims" in r]
    judged = [r for r in reached if status_of(r, "plan") in ("right", "wrong", "undecided")]
    domains = Counter(registrable(str(r.get("host", ""))) for r in judged)
    out: dict[str, Any] = {
        "listed_hosts": len({r.get("host") for r in rows}),
        "reached_hosts": len({r.get("host") for r in reached}),
        "judged_hosts": len({r.get("host") for r in judged}),
        "domains_judged": len(domains),
        "largest_domains": sorted(domains.values(), reverse=True)[:7],
        "largest_platforms": [  # judged pages that one platform reader handles alike
            [name, n]
            for name, n in Counter(
                str((r.get("claims") or {}).get("platform") or "unknown") for r in judged
            ).most_common()
            if name != "unknown" and n >= MIN_CATEGORY_SITES
        ][:4],
        "plan_worked_ci95_domains": domain_interval(rows),
    }
    plan = Counter(status_of(r, "plan") for r in judged)
    out["wrong_claims_if_undecided_wrong"] = rate(plan["wrong"] + plan["undecided"], len(judged))
    rendering = [(r, _decided(r, "rendering")) for r in reached]
    rendering = [(r, s) for r, s in rendering if s and r["checks"]["rendering"].get("truth")]
    browser = [s for r, s in rendering if r["checks"]["rendering"]["truth"] == "browser"]
    raw = sum(1 for r, _ in rendering if r["checks"]["rendering"]["truth"] == "raw")
    out["rendering_needs_browser"] = rate(browser.count("right"), len(browser))
    out["rendering_always_raw"] = rate(raw, len(rendering))
    vendor_rows = [r for r in reached if (r.get("checks") or {}).get("vendor", {}).get("source")]
    present = [  # a real second reading only: not the tool's own responses read again
        _decided(r, "vendor")
        for r in vendor_rows
        if r["checks"]["vendor"]["truth"] and r["checks"]["vendor"]["source"] == "browser load"
    ]
    present = [s for s in present if s]
    out["vendor_present"] = rate(present.count("right"), len(present))
    out["vendor_named_not_seen"] = sum(
        1
        for r in vendor_rows
        if r["checks"]["vendor"]["claimed"] and not r["checks"]["vendor"]["truth"]
    )
    out["vendor_read_from_recorded_responses"] = sum(
        1 for r in vendor_rows if r["checks"]["vendor"]["source"] != "browser load"
    )
    agree = [  # where both readings name a vendor: do they agree on bot management?
        r["checks"]["vendor"].get("bot_management_agrees")
        for r in vendor_rows
        if r["checks"]["vendor"]["claimed"] and r["checks"]["vendor"]["truth"]
    ]
    out["bot_management_agrees"] = rate(agree.count(True), agree.count(True) + agree.count(False))
    platform = [
        _decided(r, "platform")
        for r in reached
        if "truth" in (r.get("checks") or {}).get("platform", {})
        and not (
            r["claims"].get("platform") == "unknown"
            and r["checks"]["platform"]["truth"] == "unknown"
        )
    ]
    platform = [s for s in platform if s]
    out["platform_present"] = rate(platform.count("right"), len(platform))
    return out


MIN_UNSEEN = 30
"""A rate on unseen pages is given from this many judged pages on as many domains: under it
the interval is wider than the difference it should show."""


def unseen(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The rates on the pages the rules had not seen (battle.unseen), or only their number."""
    mine = [r for r in rows if r.get("unseen")]
    judged = [r for r in mine if status_of(r, "plan") in ("right", "wrong", "undecided")]
    if _breadth(judged) < MIN_UNSEEN:
        return {"pages": len(mine), "enough": False}
    return {"pages": len(mine), "enough": True, **summarise(mine), "scope": scope(mine)}


def compute(rows: list[dict[str, Any]]) -> dict[str, Any]:
    overall = {**summarise(rows), "scope": scope(rows)}
    tiers = {
        str(t): {
            "name": TIER_NAMES[t],
            **summarise(tier_rows := [r for r in rows if r.get("tier") == t]),
            "scope": scope(tier_rows),
        }
        for t in TIERS
    }
    return {
        "overall": overall,
        "unseen": unseen(rows),
        "tiers": tiers,
        "methods": methods(rows),
        "categories": by_category(rows),
    }


def hold_reasons(metrics: dict[str, Any], shards_seen: int, shards_expected: int) -> list[str]:
    reasons = []
    if shards_seen < shards_expected:
        reasons.append(f"{shards_expected - shards_seen} of {shards_expected} shards missing")
    o = metrics["overall"]
    if o["runnable"] and o["reached"] / o["runnable"] < HOLD_REACHED:
        reasons.append(f"reached {o['reached']} of {o['runnable']} runnable sites")
    for t, m in metrics["tiers"].items():
        if m["runnable"] and m["reached"] / m["runnable"] < HOLD_TIER_REACHED:
            reasons.append(f"tier {t} reached {m['reached']} of {m['runnable']}")
    return reasons


def pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.1f}%"


def ci_text(item: dict[str, Any]) -> str:
    ci = item.get("ci95")
    if not ci:
        return "-"
    return f"{ci[0] * 100:.1f} to {ci[1] * 100:.1f}%"


def flatten(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return list(rows)
