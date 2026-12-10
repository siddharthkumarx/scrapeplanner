"""Publish a battle: the README section, proof/ and the visuals, all from committed runs.

Usage::

    python -m battle.publish          # write README.md section, proof/, assets
    python -m battle.publish --check  # fail if any of them is stale

Every number comes from the aggregate ``proof/runs/<run>.json`` of each run (written by
battle.collect); nothing is typed by hand, and no site is named.
The README section is found by its heading, ``## Battle-tested on real sites``, and runs to
the next ``## `` heading.
"""

from __future__ import annotations

import argparse
import csv
import importlib
import io
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from battle.metrics import ci_text, pct
from battle.sitelist import ROOT, TIER_NAMES, TIERS

PROOF = ROOT / "proof"
RUNS = PROOF / "runs"
README = ROOT / "README.md"
HEADING = "## Battle-tested on real sites"
REPO = "https://github.com/siddharthkumarx/scrapeplanner"


def runs() -> list[dict[str, Any]]:
    """Every battle run with its metrics, oldest first."""
    out = []
    for path in RUNS.glob("battle-*.json"):
        data = json.loads(path.read_text("utf-8"))
        data["dir"] = path.relative_to(ROOT).as_posix()
        out.append(data)
    out.sort(key=lambda d: (d["meta"]["finished_at"], d["dir"]))
    return out


def published() -> list[dict[str, Any]]:
    return [r for r in runs() if r["meta"]["status"] == "published"]


def day(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b %Y}"


def _ci_pair(item: dict[str, Any]) -> tuple[str, str]:
    ci = item.get("ci95") or (None, None)
    return tuple("" if v is None else f"{v:.4f}" for v in ci)  # type: ignore[return-value]


COLUMNS = [
    "run",
    "date",
    "status",
    "sites",
    "runnable",
    "reached",
    "requests",
    "plan_worked",
    "plan_worked_k",
    "plan_worked_n",
    "plan_worked_ci_low",
    "plan_worked_ci_high",
    "wrong_claims",
    "wrong_claims_rate",
    "wrong_claims_ci_low",
    "wrong_claims_ci_high",
    *[f"tier{t}_{m}" for t in TIERS for m in ("plan_worked", "plan_worked_n", "wrong_claims")],
    "actions_minutes",
    "results",
]


def history_rows() -> list[dict[str, Any]]:
    rows = []
    for r in runs():
        o = r["overall"]
        row: dict[str, Any] = {
            "run": r["meta"]["run"],
            "date": r["meta"]["finished_at"][:10],
            "status": r["meta"]["status"],
            "sites": o["sites"],
            "runnable": o["runnable"],
            "reached": o["reached"],
            "requests": o["requests"]["total"],
            "plan_worked": o["plan_worked"]["rate"],
            "plan_worked_k": o["plan_worked"]["k"],
            "plan_worked_n": o["plan_worked"]["n"],
            "wrong_claims": o["wrong_claims"]["k"],
            "wrong_claims_rate": o["wrong_claims"]["rate"],
            "actions_minutes": r["meta"].get("actions_minutes"),
            "results": f"{REPO}/blob/main/{r['dir']}",
        }
        row["plan_worked_ci_low"], row["plan_worked_ci_high"] = _ci_pair(o["plan_worked"])
        row["wrong_claims_ci_low"], row["wrong_claims_ci_high"] = _ci_pair(o["wrong_claims"])
        for t in TIERS:
            m = r["tiers"][str(t)]
            row[f"tier{t}_plan_worked"] = m["plan_worked"]["rate"]
            row[f"tier{t}_plan_worked_n"] = m["plan_worked"]["n"]
            row[f"tier{t}_wrong_claims"] = m["wrong_claims"]["k"]
        rows.append(row)
    return rows


def history_csv() -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in history_rows():
        writer.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in COLUMNS})
    return buf.getvalue()


def _visual(name: str, alt: str, width: int, base: str = "assets") -> str:
    return (
        '<p align="center">\n  <picture>\n'
        f'    <source media="(prefers-reduced-motion: reduce)" srcset="{base}/{name}-still.svg">\n'
        f'    <img src="{base}/{name}.svg" width="{width}" alt="{alt}">\n'
        "  </picture>\n</p>"
    )


def battle_alt(r: dict[str, Any]) -> str:
    o = r["overall"]
    tiers = "; ".join(
        f"{TIER_NAMES[t].lower()} {pct(r['tiers'][str(t)]['plan_worked']['rate'])}" for t in TIERS
    )
    return (
        f"Battle run {r['meta']['run']}, {day(r['meta']['finished_at'])}: on "
        f"{o['plan_worked']['n']} sites with a recommended method, the cheapest method in the "
        f"plan delivered matching records on {pct(o['plan_worked']['rate'])} (95% interval "
        f"{ci_text(o['plan_worked'])}); {o['wrong_claims']['k']} wrong claims. Per tier: "
        f"{tiers}."
    )


def trend_alt(rs: list[dict[str, Any]]) -> str:
    points = "; ".join(
        f"{r['meta']['run']} {pct(r['overall']['plan_worked']['rate'])}" for r in rs[-12:]
    )
    return f"Plan worked, run by run (published battle runs): {points}."


def _measure_row(label: str, item: dict[str, Any], note: str = "") -> str:
    value = pct(item["rate"])
    extra = f" ({item['k']:,} of {item['n']:,}{note})" if item["n"] else ""
    return f"| {label} | **{value}**{extra} | {ci_text(item)} |"


def readme_section(rs: list[dict[str, Any]]) -> str:
    r = rs[-1]
    o = r["overall"]
    meta = r["meta"]
    when = day(meta["finished_at"])
    link = f"[`{meta['run']}`]({r['dir']})"
    req = o["requests"]
    lines = [
        HEADING,
        "",
        f"Every Saturday a GitHub Actions run checks scrapeplanner's plan on {o['sites']:,}"
        " public sites in five tiers, from scraping practice sites to sites behind bot"
        " management, and checks every claim by a second method: it runs the cheapest method"
        " in the plan on one listing page and matches a record against a plain browser load"
        " ([how](docs/battle.md)). The latest published run is "
        f"{link} ({when}); every run is in **[proof/](proof/)**.",
        "",
        _visual("battle", battle_alt(r), 760),
        "",
        f"| Measure | Run `{meta['run']}`, {when} | 95% interval |",
        "|---|---|---|",
        _measure_row(
            "Plan worked: the cheapest method delivered matching records", o["plan_worked"]
        ),
        _measure_row("Wrong claims: a feed or method that did not work", o["wrong_claims"]),
        _measure_row("Rendering (raw HTML or browser) right", o["rendering_accuracy"]),
        _measure_row("Platform right", o["platform_accuracy"]),
        _measure_row("Anti-bot vendor right", o["vendor_accuracy"]),
        _measure_row("Request estimate within a factor of 2", o["estimate_accuracy"]),
        _measure_row("Honest stop on protected sites (tier 5)", r["tiers"]["5"]["honest_stop"]),
        "",
        f"Sites: {o['sites']:,} listed, {o['skipped_robots']} skipped because robots.txt"
        f" disallows the page, {o['skipped_terms']} because their Terms forbid automated"
        f" access, {o['reached']:,} reached. Requests: {req['total']:,} in total"
        f" ({req['scrapeplanner_total']:,} by scrapeplanner, at most"
        f" {req['scrapeplanner_max']} on a site; {req['verification_total']:,} to verify),"
        f" {req['per_site_mean']} per site on average, two seconds apart per host."
        " Plan worked counts cases the two readings could not decide as not worked until"
        " they are reviewed.",
        "",
        "| Tier | Sites reached | Plan worked (95% interval) | Wrong claims | Rendering |"
        " Platform | Vendor |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in TIERS:
        m = r["tiers"][str(t)]
        lines.append(
            f"| {t}. {TIER_NAMES[t]} | {m['reached']} of {m['runnable']} | "
            f"{pct(m['plan_worked']['rate'])} ({ci_text(m['plan_worked'])}) | "
            f"{m['wrong_claims']['k']} | {pct(m['rendering_accuracy']['rate'])} | "
            f"{pct(m['platform_accuracy']['rate'])} | {pct(m['vendor_accuracy']['rate'])} |"
        )
    lines += [
        "",
        "The site list and the per-site results are private: the public repository keeps"
        " the aggregates of every run ([proof/](proof/), per tier and per category) and the"
        f" method. {meta.get('review_queue', 0)} cases of this run await review.",
        "",
    ]
    return "\n".join(lines)


LADDER = re.compile(r'(<img src="assets/ladder\.svg" width="\d+" alt=")[^"]*(")')
METHOD_NAMES = {
    "feed_api": "Feed / API",
    "structured_data": "Structured data",
    "embedded_json": "Embedded JSON",
    "html": "HTML",
    "browser": "Browser",
}


def ladder_alt(r: dict[str, Any]) -> str:
    methods = r["methods"]
    counts = ", ".join(f"{label} {methods.get(key, 0)}" for key, label in METHOD_NAMES.items())
    reached = r["overall"]["reached"]
    return (
        "Five methods from cheapest to most expensive: feed or API, structured data, embedded"
        " JSON, HTML, headless browser. The first one that works and reaches every record is"
        f" recommended. Best method per site in battle run {r['meta']['run']} ({reached:,}"
        f" sites reached, {day(r['meta']['finished_at'])}): {counts};"
        f" {methods.get('not_a_fit', 0)} of {reached:,} sites were not a fit."
    )


def replace_section(readme: str, section: str) -> str:
    start = readme.index(HEADING + "\n")
    end = readme.index("\n## ", start + len(HEADING))
    return readme[:start] + section + readme[end + 1 :]


def _notes_file() -> dict[str, Any]:
    path = PROOF / "notes.yml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text("utf-8")) or {}
    return data if isinstance(data, dict) else {}


def notes() -> dict[str, str]:
    return {
        str(k): " ".join(str(v).split())
        for k, v in _notes_file().items()
        if k != "compare" and isinstance(v, str)
    }


COMPARE_ROWS = (
    ("Plan worked", "plan_worked"),
    ("Wrong claims", "wrong_claims"),
    ("Rendering right", "rendering_accuracy"),
    ("Platform right", "platform_accuracy"),
    ("Vendor right", "vendor_accuracy"),
    ("Estimate within a factor of 2", "estimate_accuracy"),
)


def compare_section(rs: list[dict[str, Any]]) -> list[str]:
    """Before and after, from two runs named in notes.yml (compare: before, after, title)."""
    spec = _notes_file().get("compare")
    by_name = {r["meta"]["run"]: r for r in rs}
    if not isinstance(spec, dict) or spec.get("before") not in by_name:
        return []
    if spec.get("after") not in by_name:
        return []
    before, after = by_name[spec["before"]], by_name[spec["after"]]

    def cell(r: dict[str, Any], key: str, tier: str | None = None) -> str:
        item = (r["tiers"][tier] if tier else r["overall"])[key]
        if key == "wrong_claims":
            return f"{item['k']} of {item['n']}"
        return f"{pct(item['rate'])} ({ci_text(item)})"

    b, a = before["meta"]["run"], after["meta"]["run"]
    lines = [
        "",
        f"## Before and after: {spec.get('title', '')}".rstrip(": "),
        "",
        f"`{b}` battled the earlier code, `{a}` the changed code, on the same list with the"
        " same readings.",
        "",
        f"| Measure | Before (`{b}`) | After (`{a}`) |",
        "|---|---|---|",
    ]
    for label, key in COMPARE_ROWS:
        lines.append(f"| {label} | {cell(before, key)} | {cell(after, key)} |")
    for t in TIERS:
        lines.append(
            f"| Tier {t}, plan worked | {cell(before, 'plan_worked', str(t))} | "
            f"{cell(after, 'plan_worked', str(t))} |"
        )
        lines.append(
            f"| Tier {t}, wrong claims | {cell(before, 'wrong_claims', str(t))} | "
            f"{cell(after, 'wrong_claims', str(t))} |"
        )
    return lines


def proof_readme(rs: list[dict[str, Any]], pub: list[dict[str, Any]]) -> str:
    lines = [
        "# Proof: every battle run",
        "",
        "One row per run of the weekly battle (`.github/workflows/battle.yml`, method in"
        " [docs/battle.md](../docs/battle.md)). Generated by `python -m battle.publish` from"
        " the aggregates in [runs/](runs/) (per tier, per category, per recommended method);"
        " nothing here is typed by hand, and no site is named: the site list and the per-site"
        " results are private. The same rows are in [history.csv](history.csv). A held run"
        " reached too few sites and is not published.",
        "",
    ]
    if pub:
        lines += [_visual("trend", trend_alt(pub), 760, base="."), ""]
    lines += [
        "| Run | Date | Status | Sites reached | Requests | Plan worked (95% interval) |"
        " Wrong claims (95% interval) | "
        + " | ".join(f"Tier {t}" for t in TIERS)
        + " | Actions minutes | Note |",
        "|" + "---|" * (9 + len(TIERS)),
    ]
    for r in reversed(rs):
        o = r["overall"]
        tiers = " | ".join(
            f"{pct(r['tiers'][str(t)]['plan_worked']['rate'])}, "
            f"{r['tiers'][str(t)]['wrong_claims']['k']} wrong"
            for t in TIERS
        )
        minutes = r["meta"].get("actions_minutes")
        lines.append(
            f"| [{r['meta']['run']}](runs/{r['meta']['run']}.json) | "
            f"{r['meta']['finished_at'][:10]} | "
            f"{r['meta']['status']} | {o['reached']:,} of {o['sites']:,} | "
            f"{o['requests']['total']:,} | {pct(o['plan_worked']['rate'])} "
            f"({ci_text(o['plan_worked'])}) | {o['wrong_claims']['k']} "
            f"({ci_text(o['wrong_claims'])}) | {tiers} | "
            f"{'-' if minutes is None else f'{minutes:g}'} | "
            f"{notes().get(r['meta']['run'], '')} |"
        )
    lines += compare_section(rs)
    if pub:
        last = pub[-1]
        lines += [
            "",
            f"## By category, run `{last['meta']['run']}`",
            "",
            'Categories describe sites without naming them (such as "Shopify store, audio").',
            "",
            "| Category | Sites | Reached | Skipped | Plan worked (95% interval) | Wrong claims |",
            "|---|---|---|---|---|---|",
        ]
        for category, c in sorted(last.get("categories", {}).items()):
            pw = c["plan_worked"]
            worked = f"{pct(pw['rate'])} of {pw['n']} ({ci_text(pw)})" if pw["n"] else "-"
            lines.append(
                f"| {category} | {c['sites']} | {c['reached']} | {c['skipped']} | {worked} | "
                f"{c['wrong_claims']} |"
            )
    lines += [
        "",
        "Tier columns: plan worked, then wrong claims, per tier (1 practice sites, 2 platform"
        " stores, 3 JavaScript-heavy sites, 4 public data sources, 5 protected sites). The"
        " intervals are 95% Wilson score intervals.",
        "",
    ]
    return "\n".join(lines)


def outputs() -> dict[Path, str]:
    rs = runs()
    pub = published()
    out: dict[Path, str] = {}
    if not rs:
        return out
    out[PROOF / "README.md"] = proof_readme(rs, pub)
    out[PROOF / "history.csv"] = history_csv()
    if pub:
        readme = replace_section(README.read_text("utf-8"), readme_section(pub))
        out[README] = LADDER.sub(lambda m: m.group(1) + ladder_alt(pub[-1]) + m.group(2), readme)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-visuals", action="store_true")
    args = parser.parse_args(argv)
    stale = []
    for path, text in outputs().items():
        if args.check:
            if not path.exists() or path.read_text("utf-8") != text:
                stale.append(path.relative_to(ROOT).as_posix())
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
        print(path.relative_to(ROOT))
    if not args.check and not args.no_visuals:
        sys.path.insert(0, str(ROOT / "scripts" / "visuals"))
        build = importlib.import_module("build")  # the visual group
        media = importlib.import_module("media")
        build.main([])
        print(media.social_png().relative_to(ROOT))
    if stale:
        print("stale: " + ", ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
