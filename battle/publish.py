"""Publish a battle: the README section, proof/ and the visuals, all from committed runs.

Usage::

    python -m battle.publish          # write README.md section, proof/, assets
    python -m battle.publish --check  # fail if any of them is stale

Every number comes from the aggregate ``proof/runs/<run>.json`` of each run (written by
battle.collect); nothing is typed by hand, and no site is named.
The README section is found by its heading, ``## Battle-tested on real pages``, and runs to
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
HEADING = "## Battle-tested on real pages"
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
    sc = o.get("scope") or {}
    pw = o["plan_worked"]
    tiers = "; ".join(
        f"{TIER_NAMES[t].lower()} {pct(r['tiers'][str(t)]['plan_worked']['rate'])}" for t in TIERS
    )
    name = (
        f"Re-scored stored run {r['meta']['run']} (the readings of {r['meta']['rescore_of']},"
        f" {day(r['meta']['finished_at'])}, judged again without a new request)"
        if rescored(r)
        else f"Battle run {r['meta']['run']}, {day(r['meta']['finished_at'])}"
    )
    known = " Measured on the pages the rules were written from." if list_note() else ""
    return (
        f"{name}: on {pw['n']} judged pages on {sc.get('judged_hosts', '-')} hosts, the"
        f" recommended method returned records with one shown in the browser on"
        f" {pct(pw['rate'])} (95% interval {ci_text(pw)} over pages,"
        f" {_domains_text(sc.get('plan_worked_ci95_domains'))} over domains);"
        f" {o['wrong_claims']['k']} wrong claims and {pw.get('undecided', 0)} undecided"
        f" cases.{known} Per tier: {tiers}."
    )


def trend_alt(rs: list[dict[str, Any]]) -> str:
    points = "; ".join(
        f"{r['meta']['run']} {pct(r['overall']['plan_worked']['rate'])}" for r in rs[-12:]
    )
    return f"Plan worked, run by run (published battle runs, re-scores left out): {points}."


def _n(value: int) -> str:
    return f"{value:,}"


def _interval(item: dict[str, Any] | None) -> str:
    return ci_text(item) if item else "-"


def _domains_text(ci: list[float] | None) -> str:
    return "-" if not ci else f"{ci[0] * 100:.1f} to {ci[1] * 100:.1f}%"


def _platform_text(platforms: list[list[Any]] | None) -> str:
    """The most common platform among judged pages: its pages share one reading path."""
    if not platforms:
        return ""
    name, n = platforms[0]
    return f", and {_n(int(n))} are pages on one platform ({name}) that the tool reads alike"


def list_note() -> str:
    """How the site list relates to the code it measures (proof/notes.yml, ``list``)."""
    spec = _notes_file().get("list")
    return " ".join(str(spec.get("note", "")).split()) if isinstance(spec, dict) else ""


def first_weekly() -> str | None:
    spec = _notes_file().get("list")
    run = spec.get("first_weekly_run") if isinstance(spec, dict) else None
    return str(run) if run else None


def unseen_text(r: dict[str, Any]) -> str:
    """The rate on pages the rules had not seen, where the run has enough of them. The
    number comes from the aggregate alone; one that the tool's digest does not back is
    refused, and a re-scored run never has one."""
    got = r.get("unseen") or {}
    if not got.get("enough"):
        return ""
    if rescored(r) or not r["meta"].get("tool_code"):
        raise ValueError(f"{r['meta']['run']}: unseen pages without the code they were unseen by")
    pw, wc = got["plan_worked"], got["wrong_claims"]
    return (
        f"On the {_n(got['pages'])} pages that no rule had seen before this run, the plan"
        f" worked on {pct(pw['rate'])} ({_n(pw['k'])} of {_n(pw['n'])}, 95% interval"
        f" {ci_text(pw)}), with {_n(wc['k'])} wrong claims. Every other rate is measured on all"
        " pages."
    )


def readme_section(rs: list[dict[str, Any]]) -> str:
    r = rs[-1]
    o = r["overall"]
    sc = o.get("scope") or {}
    meta = r["meta"]
    when = day(meta["finished_at"])
    link = f"[`{meta['run']}`]({r['dir']})"
    req = o["requests"]
    pw, wc = o["plan_worked"], o["wrong_claims"]
    if rescored(r):
        src = meta["rescore_of"]
        latest = (
            f"The figures below are the re-scored stored run {link}: the readings that the run"
            f" [`{src}`](proof/runs/{src}.json) stored on {when}, judged again with the planner"
            " and readings corrected since and with the reviewed labels, without a new request"
            " ([re-scored stored runs](docs/battle.md#re-scored-stored-runs)). The next"
            " weekly run measures afresh"
        )
        column = f"Re-scored stored run `{meta['run']}`"
        made = (
            f"{req['per_site_mean']} per page on average, two seconds apart per host, all made"
            f" by `{src}` on {when}; the re-score made none"
        )
    else:
        latest = f"The latest published run is {link} ({when})"
        column = f"Run `{meta['run']}`, {when}"
        made = f"{req['per_site_mean']} per page on average, two seconds apart per host"
    weekly = first_weekly()
    since = (
        f" It runs every Saturday; the first scheduled run is"
        f" [`{weekly}`](proof/runs/{weekly}.json)."
        if weekly
        else ""
    )
    upper = sc.get("wrong_claims_if_undecided_wrong") or {}
    needs = sc.get("rendering_needs_browser") or {"k": 0, "n": 0, "rate": None}
    always_raw = sc.get("rendering_always_raw") or {"rate": None}
    plat = sc.get("platform_present") or {"k": 0, "n": 0, "rate": None}
    vend = sc.get("vendor_present") or {"k": 0, "n": 0, "rate": None}
    largest = sc.get("largest_domains") or []
    lines = [
        HEADING,
        "",
        f"A GitHub Actions workflow runs scrapeplanner on {_n(o['sites'])} public pages on"
        f" {_n(sc.get('listed_hosts', 0))} hosts, sorted into five tiers that are kinds of site"
        " (from scraping practice sites to sites behind bot management), and checks each claim by a"
        " second method: it runs the recommended method on one listing page and looks for one"
        " of its records in a plain browser load of the same page"
        f" ([how](docs/battle.md)).{since} {latest}; every run is in **[proof/](proof/)**.",
        "",
        _visual("battle", battle_alt(r), 760),
        "",
        "**Read these numbers with care.**",
        "",
        f"- **Measured on known pages.** {list_note()}" if list_note() else "",
        *([f"- **Pages the rules had not seen.** {unseen_text(r)}"] if unseen_text(r) else []),
        f"- **Pages are not independent.** The {_n(pw['n'])} judged pages sit on"
        f" {_n(sc.get('judged_hosts', 0))} hosts and {_n(sc.get('domains_judged', 0))}"
        f" registrable domains; the {len(largest)} largest domains hold {_n(sum(largest))} of"
        f" them{_platform_text(sc.get('largest_platforms'))}. The Wilson interval treats every"
        " page as independent; resampling whole domains gives"
        f" {_domains_text(sc.get('plan_worked_ci95_domains'))} for the first row.",
        f"- **Undecided cases are shown, never counted as right.** {_n(pw.get('undecided', 0))}"
        " cases could not be decided by the two readings or a review: the first row counts"
        f" them as not worked, and wrong claims are {_n(wc['k'])} of {_n(wc['n'])}"
        f" ({pct(wc['rate'])}) if none of them is wrong and"
        f" {_n(upper.get('k', wc['k']))} ({pct(upper.get('rate'))}) if every one is.",
        "",
        f"| Measure | {column} | Undecided | 95% interval |",
        "|---|---|---|---|",
        f"| Plan worked: the recommended method returned records, and one of them is shown in"
        f" the browser load | **{pct(pw['rate'])}** ({_n(pw['k'])} of {_n(pw['n'])}) |"
        f" {_n(pw.get('undecided', 0))} | {ci_text(pw)} (pages);"
        f" {_domains_text(sc.get('plan_worked_ci95_domains'))} (domains) |",
        f"| Wrong claims: the method returned nothing or no matching records while the page"
        f" shows some | **{_n(wc['k'])} of {_n(wc['n'])}** ({pct(wc['rate'])}) |"
        f" {_n(pw.get('undecided', 0))} | {ci_text(wc)}; up to {pct(upper.get('rate'))} if"
        " every undecided case is wrong |",
        f"| Rendering: pages that need a browser, found as such | **{pct(needs['rate'])}**"
        f" ({_n(needs['k'])} of {_n(needs['n'])}) |"
        f" {_n(o['rendering_accuracy'].get('undecided', 0))} | {_interval(needs)} |",
        f"| Platform right, on pages where either reading names one | **{pct(plat['rate'])}**"
        f" ({_n(plat['k'])} of {_n(plat['n'])}) |"
        f" {_n(o['platform_accuracy'].get('undecided', 0))} | {_interval(plat)} |",
        f"| Anti-bot vendor right, on pages where the browser load saw one |"
        f" **{pct(vend['rate'])}** ({_n(vend['k'])} of {_n(vend['n'])}) |"
        f" {_n(sc.get('vendor_named_not_seen', 0))} named but not seen | {_interval(vend)} |",
        "",
        f"All rendering answers together are right on"
        f' {pct(o["rendering_accuracy"]["rate"])}, but always answering "raw HTML" would'
        f" score {pct(always_raw.get('rate'))}: the row above is the part that tells them"
        " apart. Two checks are not shown as rates because most of their cases compare the"
        " tool with itself: the request estimate (the battle reuses the tool's page sizes and"
        " formula) and the honest stop on protected sites (most cases are the tool's own stop"
        " or its own delay). Their counts stay in proof/runs/.",
        "",
        f"Pages: {_n(o['sites'])} listed, {o['skipped_robots']} skipped because robots.txt"
        f" disallows the page, {o['skipped_terms']} because their Terms forbid automated"
        f" access, {_n(o['reached'])} reached on {_n(sc.get('reached_hosts', 0))} hosts."
        f" Requests: {_n(req['total'])} in total ({_n(req['scrapeplanner_total'])} by"
        f" scrapeplanner, at most {req['scrapeplanner_max']} on a page;"
        f" {_n(req['verification_total'])} to verify), {made}. The battle's browser loads also"
        f" made {_n(req.get('browser_subrequests', 0))} requests of their own (the scripts and"
        " data the pages load), which are counted but not paced.",
        "",
        "| Tier (a kind of site) | Pages reached | Hosts reached | Judged | Plan worked (95%"
        " interval) | Undecided | Wrong claims |",
        "|---|---|---|---|---|---|---|",
    ]
    lines = [line for i, line in enumerate(lines) if line or not (i and lines[i - 1] == "")]
    for t in TIERS:
        m = r["tiers"][str(t)]
        ts = m.get("scope") or {}
        lines.append(
            f"| {t}. {TIER_NAMES[t]} | {m['reached']} of {m['runnable']} |"
            f" {ts.get('reached_hosts', '-')} | {m['plan_worked']['n']} |"
            f" {pct(m['plan_worked']['rate'])} ({ci_text(m['plan_worked'])}) |"
            f" {m['plan_worked'].get('undecided', 0)} | {m['wrong_claims']['k']} |"
        )
    lines += [
        "",
        "The site list and the per-site results are kept in a private repository"
        " ([privacy](docs/battle.md#privacy)): this repository keeps the aggregates of every"
        " run ([proof/](proof/), per tier and per kind of site) and the method."
        f" {meta.get('review_queue', 0)} cases of this run are open: neither the two readings"
        " nor a review has decided them.",
        "",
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
        f" recommended. Best method per page in battle run {r['meta']['run']} ({reached:,}"
        f" pages reached, {day(r['meta']['finished_at'])}): {counts};"
        f" {methods.get('not_a_fit', 0)} of {reached:,} pages were not a fit."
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
    ("Rendering: pages that need a browser, found", "rendering_needs_browser"),
    ("Platform right, where either reading names one", "platform_present"),
    ("Vendor right, where the browser load saw one", "vendor_present"),
)
"""The request estimate and the honest stop are left out: most of their cases compare the
tool with itself (audit P-05, P-06). Their counts stay in proof/runs/."""


def _compares() -> list[dict[str, Any]]:
    spec = _notes_file().get("compare")
    specs = spec if isinstance(spec, list) else [spec]
    return [c for c in specs if isinstance(c, dict)]


def _cell(r: dict[str, Any], key: str, tier: str | None = None) -> str:
    part = r["tiers"][tier] if tier else r["overall"]
    item = part.get(key) or (part.get("scope") or {}).get(key)
    if not item or not item["n"]:
        return "-"
    if key == "wrong_claims":
        return f"{item['k']} of {item['n']} ({ci_text(item)})"
    return f"{pct(item['rate'])} ({ci_text(item)})"


def measure_lines(rs: list[dict[str, Any]]) -> list[str]:
    """Where a rate moved because the measure did, not the tool alone: one sentence with both
    numbers per entry of notes.yml (measure: before, after, metric, what, why)."""
    by_name = {r["meta"]["run"]: r for r in rs}
    lines: list[str] = []
    for spec in _notes_file().get("measure") or []:
        if spec["before"] not in by_name or spec["after"] not in by_name:
            continue
        was, now = (
            "{k:,} of {n:,} ({rate})".format(k=part["k"], n=part["n"], rate=pct(part["rate"]))
            for part in (
                by_name[spec[side]]["overall"][spec["metric"]] for side in ("before", "after")
            )
        )
        lines += [
            "",
            f"From `{spec['before']}` to `{spec['after']}`, {spec['what']} went from {was} to"
            f" {now}, and part of that is the measure, not the tool:"
            f" {' '.join(str(spec['why']).split())}.",
        ]
    return lines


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
            else f"`{b}` battled the earlier code, `{a}` the changed code, on the same list."
        )
        caveat = " ".join(str(spec.get("caveat", "")).split())
        lines += [
            "",
            f"## Before and after: {spec.get('title', '')}".rstrip(": "),
            "",
            how + (f" {caveat}" if caveat else ""),
            "",
            f"| Measure | Before (`{b}`) | After (`{a}`) |",
            "|---|---|---|",
        ]
        for label, key in COMPARE_ROWS:
            lines.append(f"| {label} | {_cell(before, key)} | {_cell(after, key)} |")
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
    known = list_note()
    latest = (rs[-1]["overall"].get("scope") or {}).get("listed_hosts", "-")
    lines = [
        "# Proof: every battle run",
        "",
        "One row per run of the weekly battle (`.github/workflows/battle.yml`, method in"
        " [docs/battle.md](../docs/battle.md)). Generated by `python -m battle.publish` from"
        " the aggregates in [runs/](runs/) (per tier, per kind of site, per recommended"
        " method); nothing here is typed by hand, and no site is named: the site list and the"
        " per-site results are kept in a private repository. The same rows are in"
        " [history.csv](history.csv). A held run reached too few pages and is not published."
        " A run named `<run>-rescored` is a re-scored stored run: the readings that battle run"
        " stored, judged again with later code and the reviewed labels, without a new request"
        " ([how](../docs/battle.md#re-scored-stored-runs)); its requests are the stored run's,"
        " and the trend leaves it out.",
        "",
        f"Every run so far uses one list of {_n(rs[-1]['overall']['sites'])} pages on"
        f" {latest} hosts."
        + (f" {known}" if known else "")
        + " The intervals treat pages as independent; each run's file also gives an interval"
        " that resamples whole registrable domains (`plan_worked_ci95_domains`), which is"
        " wider. Undecided cases count as not worked.",
        "",
    ]
    if measured(pub) and (text := unseen_text(measured(pub)[-1])):
        lines += [f"`{measured(pub)[-1]['meta']['run']}`: {text}", ""]
    if measured(pub):
        lines += [_visual("trend", trend_alt(measured(pub)), 760, base="."), ""]
    lines += [
        "| Run | Date | Status | Pages reached | Requests | Plan worked (95% interval) |"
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
    lines += measure_lines(rs)
    lines += compare_section(rs)
    if pub:
        last = pub[-1]
        lines += [
            "",
            f"## By category, run `{last['meta']['run']}`",
            "",
            "A category is a kind of site, never a name. A kind with fewer than"
            f" {MIN_CATEGORY_SITES} listed pages, or on fewer than {MIN_CATEGORY_SITES}"
            ' registrable domains, is counted in "other", so that no row'
            " narrows to one site.",
            "",
            "| Category | Pages | Reached | Skipped | Plan worked (95% interval) | Wrong claims |",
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
