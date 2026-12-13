"""Publish a battle: the README section, proof/ and the visuals, all from committed runs.

Usage::

    python -m battle.publish          # write README.md section, proof/, assets
    python -m battle.publish --check  # fail if any of them is stale

Every number comes from the aggregate ``proof/runs/<run>.json`` of each run (written by
battle.collect); nothing is typed by hand, and no site is named.
The README section is found by its heading, ``## Battle-tested on real sites``, and runs to
the next ``## `` heading; so is the section ``## Re-scored stored runs`` of docs/battle.md.
A run named ``<run>-rescored`` (``python -m battle.rescore``) is a re-scored stored run: the
readings of a battle run judged again with later code, without a new request. It is named so
wherever it is shown, and the trend of measured runs leaves it out.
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

from battle.metrics import MIN_CATEGORY_SITES, ci_text, pct
from battle.sitelist import ROOT, TIER_NAMES, TIERS

PROOF = ROOT / "proof"
RUNS = PROOF / "runs"
README = ROOT / "README.md"
BATTLE_DOC = ROOT / "docs" / "battle.md"
HEADING = "## Battle-tested on real sites"
RESCORED_HEADING = "## Re-scored stored runs"
REPO = "https://github.com/siddharthkumarx/scrapeplanner"


def runs() -> list[dict[str, Any]]:
    """Every battle run with its metrics, oldest first."""
    out = []
    for path in RUNS.glob("battle-*.json"):
        data = json.loads(path.read_text("utf-8"))
        data["dir"] = path.relative_to(ROOT).as_posix()
        out.append(data)
    # a re-scored stored run keeps its run's time and comes right after it
    out.sort(key=lambda d: (d["meta"]["finished_at"], bool(d["meta"].get("rescore_of")), d["dir"]))
    return out


def published() -> list[dict[str, Any]]:
    return [r for r in runs() if r["meta"]["status"] == "published"]


def rescored(r: dict[str, Any]) -> bool:
    return bool(r["meta"].get("rescore_of"))


def measured(rs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Runs that made their own requests: the trend leaves re-scored stored runs out."""
    return [r for r in rs if not rescored(r)]


def status(r: dict[str, Any]) -> str:
    return "re-scored" if rescored(r) else str(r["meta"]["status"])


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
            "status": status(r),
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
    name = (
        f"Re-scored stored run {r['meta']['run']} (the readings of {r['meta']['rescore_of']},"
        f" {day(r['meta']['finished_at'])}, judged again without a new request)"
        if rescored(r)
        else f"Battle run {r['meta']['run']}, {day(r['meta']['finished_at'])}"
    )
    return (
        f"{name}: on "
        f"{o['plan_worked']['n']} sites with a recommended method, the cheapest method in the "
        f"plan delivered matching records on {pct(o['plan_worked']['rate'])} (95% interval "
        f"{ci_text(o['plan_worked'])}); {o['wrong_claims']['k']} wrong claims. Per tier: "
        f"{tiers}."
    )


def trend_alt(rs: list[dict[str, Any]]) -> str:
    points = "; ".join(
        f"{r['meta']['run']} {pct(r['overall']['plan_worked']['rate'])}" for r in rs[-12:]
    )
    return f"Plan worked, run by run (published battle runs, re-scores left out): {points}."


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
    if rescored(r):
        src = meta["rescore_of"]
        latest = (
            f"The figures below are the re-scored stored run {link}: the readings that the run"
            f" [`{src}`](proof/runs/{src}.json) stored on {when}, judged again with the planner"
            " and readings corrected since and with the reviewed labels, without a new request"
            " ([re-scored stored runs](docs/battle.md#re-scored-stored-runs)). The next"
            " Saturday run measures afresh"
        )
        column = f"Re-scored stored run `{meta['run']}`"
        made = (
            f"{req['per_site_mean']} per site on average, two seconds apart per host, all made"
            f" by `{src}` on {when}; the re-score made none"
        )
    else:
        latest = f"The latest published run is {link} ({when})"
        column = f"Run `{meta['run']}`, {when}"
        made = f"{req['per_site_mean']} per site on average, two seconds apart per host"
    lines = [
        HEADING,
        "",
        f"Every Saturday a GitHub Actions run checks scrapeplanner's plan on {o['sites']:,}"
        " public sites in five tiers, from scraping practice sites to sites behind bot"
        " management, and checks every claim by a second method: it runs the cheapest method"
        " in the plan on one listing page and matches a record against a plain browser load"
        f" ([how](docs/battle.md)). {latest}; every run is in **[proof/](proof/)**.",
        "",
        _visual("battle", battle_alt(r), 760),
        "",
        f"| Measure | {column} | 95% interval |",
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
        f" {made}."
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
        f" method. {meta.get('review_queue', 0)} cases of this run are open: neither the two"
        " readings nor a review has decided them.",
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


def _compares() -> list[dict[str, Any]]:
    spec = _notes_file().get("compare")
    specs = spec if isinstance(spec, list) else [spec]
    return [c for c in specs if isinstance(c, dict)]


def _cell(r: dict[str, Any], key: str, tier: str | None = None) -> str:
    item = (r["tiers"][tier] if tier else r["overall"])[key]
    if not item["n"]:
        return "-"
    if key == "wrong_claims":
        return f"{item['k']} of {item['n']} ({ci_text(item)})"
    return f"{pct(item['rate'])} ({ci_text(item)})"


def compare_section(rs: list[dict[str, Any]]) -> list[str]:
    """Before and after, from pairs of runs named in notes.yml (compare: before, after,
    title; one pair or a list of them)."""
    by_name = {r["meta"]["run"]: r for r in rs}
    lines: list[str] = []
    for spec in _compares():
        if spec.get("before") not in by_name or spec.get("after") not in by_name:
            continue
        before, after = by_name[spec["before"]], by_name[spec["after"]]
        b, a = before["meta"]["run"], after["meta"]["run"]
        how = (
            f"`{a}` re-scores the readings `{b}` stored, with the changed code and readings and"
            " the reviewed labels, without a new request."
            if after["meta"].get("rescore_of") == b
            else f"`{b}` battled the earlier code, `{a}` the changed code, on the same list"
            " with the same readings."
        )
        lines += [
            "",
            f"## Before and after: {spec.get('title', '')}".rstrip(": "),
            "",
            how,
            "",
            f"| Measure | Before (`{b}`) | After (`{a}`) |",
            "|---|---|---|",
        ]
        for label, key in COMPARE_ROWS:
            lines.append(f"| {label} | {_cell(before, key)} | {_cell(after, key)} |")
        lines.append(
            f"| Honest stop on protected sites (tier 5) | {_cell(before, 'honest_stop', '5')} |"
            f" {_cell(after, 'honest_stop', '5')} |"
        )
        for t in TIERS:
            for label, key in (("plan worked", "plan_worked"), ("wrong claims", "wrong_claims")):
                lines.append(
                    f"| Tier {t}, {label} | {_cell(before, key, str(t))} | "
                    f"{_cell(after, key, str(t))} |"
                )
    return lines


def rescored_section(rs: list[dict[str, Any]]) -> str:
    """docs/battle.md, ``## Re-scored stored runs``: every re-score beside its stored run."""
    by_name = {r["meta"]["run"]: r for r in rs}
    lines = [
        RESCORED_HEADING,
        "",
        "`python -m battle.rescore --run <run>` (with `BATTLE_VAULT` set) judges a stored run"
        " again with the current planner and readings, without a request: it rebuilds the"
        " planner's inputs from the stored claims, plans every reached site again (a replay"
        " with the stored rendering verdict gives back every stored plan), and judges again"
        " only what the stored readings can judge. A changed plan that the stored readings"
        " cannot judge is undecided, never right; a fix whose effect needs a request the"
        " stored run did not make (a probe in another order) is left to the next run. The"
        " re-score applies the labels of its own review queue (`<run>-rescored` in"
        " `labels.yaml`). It is named as a re-scored stored run wherever it is shown, never as"
        " a battle run. Generated by `python -m battle.publish` from `proof/runs/`.",
    ]
    for r in rs:
        src = by_name.get(str(r["meta"].get("rescore_of")))
        if src is None:
            continue
        b, a = src["meta"]["run"], r["meta"]["run"]
        rescore = r["meta"].get("rescore") or {}
        changes = rescore.get("changes") or {}
        judged = rescore.get("judged_only") or {"overall": r["overall"], "tiers": r["tiers"]}
        lines += [
            "",
            f"### `{a}`, re-scored on {day(str(r['meta']['rescored_at']))}",
            "",
            f"The readings of `{b}` ({day(src['meta']['finished_at'])}), judged again:"
            f" {sum(changes.values())} judgements changed by the fixed code and readings"
            " (re-judged), then the labels of the re-score's review queue applied"
            f" ({rescore.get('own_labels', 0)} cases, each right, wrong or undecided with its"
            " reason; undecided stays open and counts as not worked). Per tier, with 95%"
            " intervals:",
            "",
            "| Tier | Plan worked: before | re-judged | with labels | Wrong claims: before |"
            " re-judged | with labels |",
            "|---|---|---|---|---|---|---|",
        ]
        for t in [None, *TIERS]:
            key = None if t is None else str(t)
            name = "All tiers" if t is None else f"{t}. {TIER_NAMES[t]}"
            mid = {"overall": judged["overall"], "tiers": judged["tiers"]}
            lines.append(
                f"| {name} | {_cell(src, 'plan_worked', key)} | {_cell(mid, 'plan_worked', key)}"
                f" | {_cell(r, 'plan_worked', key)} | {_cell(src, 'wrong_claims', key)} |"
                f" {_cell(mid, 'wrong_claims', key)} | {_cell(r, 'wrong_claims', key)} |"
            )
        lines += [
            "",
            "| Measure | Before | After, with labels |",
            "|---|---|---|",
        ]
        for label, key in COMPARE_ROWS[2:]:
            lines.append(f"| {label} | {_cell(src, key)} | {_cell(r, key)} |")
        lines.append(
            f"| Honest stop on protected sites (tier 5) | {_cell(src, 'honest_stop', '5')} |"
            f" {_cell(r, 'honest_stop', '5')} |"
        )
        lines += [
            "",
            "Judgements the fixed code and readings changed: "
            + "; ".join(f"{k} ({v})" for k, v in sorted(changes.items()))
            + ".",
        ]
    lines.append("")
    return "\n".join(lines)


def replace_doc_section(doc: str, section: str) -> str:
    if RESCORED_HEADING + "\n" not in doc:
        at = doc.index("## Review and labels\n")
        return doc[:at] + section + "\n" + doc[at:]
    start = doc.index(RESCORED_HEADING + "\n")
    end = doc.index("\n## ", start + len(RESCORED_HEADING))
    return doc[:start] + section + "\n" + doc[end + 1 :]


def proof_readme(rs: list[dict[str, Any]], pub: list[dict[str, Any]]) -> str:
    lines = [
        "# Proof: every battle run",
        "",
        "One row per run of the weekly battle (`.github/workflows/battle.yml`, method in"
        " [docs/battle.md](../docs/battle.md)). Generated by `python -m battle.publish` from"
        " the aggregates in [runs/](runs/) (per tier, per category, per recommended method);"
        " nothing here is typed by hand, and no site is named: the site list and the per-site"
        " results are private. The same rows are in [history.csv](history.csv). A held run"
        " reached too few sites and is not published. A run named `<run>-rescored` is a"
        " re-scored stored run: the readings that battle run stored, judged again with later"
        " code and the reviewed labels, without a new request"
        " ([how](../docs/battle.md#re-scored-stored-runs)); its requests are the stored run's,"
        " and the trend leaves it out.",
        "",
    ]
    if measured(pub):
        lines += [_visual("trend", trend_alt(measured(pub)), 760, base="."), ""]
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
            f"{status(r)} | {o['reached']:,} of {o['sites']:,} | "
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
            "A category is a kind of site, never a name. A kind with fewer than"
            f' {MIN_CATEGORY_SITES} listed sites is counted in "other", so that no row'
            " narrows to one site.",
            "",
            "| Category | Sites | Reached | Skipped | Plan worked (95% interval) | Wrong claims |",
            "|---|---|---|---|---|---|",
        ]
        for category, c in last.get("categories", {}).items():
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
    if any(rescored(r) for r in rs):
        out[BATTLE_DOC] = replace_doc_section(BATTLE_DOC.read_text("utf-8"), rescored_section(rs))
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
