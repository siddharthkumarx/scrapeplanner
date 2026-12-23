"""Merge a battle run's shards, apply the owner's labels, measure, decide publish or hold.

Usage::

    python -m battle.collect --run battle-2026-12-12 --expected 16   # after a run (Actions)
    python -m battle.collect --relabel battle-2026-12-12             # after editing labels

A relabelled run reaches proof/ only from the workflow (battle.yml, mode: relabel); on a
computer the command writes the vault's files alone, to look at them.

Private, in the vault (battle.vault): ``results/<run>/`` (``sites.jsonl`` with the per-site
claims, features and checks, ``metrics.json``, ``summary.md``) and the review queue
``review/<run>.yaml``. Public: only the aggregate ``proof/runs/<run>.json`` and, for a
published run, the README section, proof/ and the visuals (battle.publish). The log prints
counts only.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from battle import metrics, net, provenance, unseen, vault
from battle.sitelist import ROOT, TIER_NAMES, load, skip_reason

PROOF_RUNS = ROOT / "proof" / "runs"


def results_dir() -> Path:
    return vault.require() / "results"


def read_shards(directory: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The shards' rows, each with the commit its shard ran (private, audit P-13), and the
    meta of every shard."""
    rows: list[dict[str, Any]] = []
    metas: list[dict[str, Any]] = []
    for path in sorted(directory.glob("shard-*/sites.jsonl")):
        meta = path.parent / "meta.json"
        metas.append(json.loads(meta.read_text("utf-8")) if meta.exists() else {})
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                rows.append({**json.loads(line), "commit": metas[-1].get("commit")})
    return rows, metas


def complete(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every listed site has a row; a site of a lost shard is 'not reached'."""
    by_id = {r["id"]: r for r in rows}
    out = []
    for site in load():
        row = by_id.get(site.id)
        if row is None:
            row = {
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
                row["not_reached"] = "no result (shard lost)"
        out.append(row)
    return out


LABELS = ("right", "wrong", "undecided")
"""A label is the reviewer's verdict on scrapeplanner's claim. ``undecided`` records a review
whose readings cannot decide the case: it keeps the case open and counted as not worked."""


LABEL_KEYS = ("label", "label_reason", "label_by", "label_on")
_FROM_THE_TOOL = re.compile(
    r"\b(?:scrapeplanner|the (?:tool|planner|detectors?|claim)|decisive signal)\b", re.IGNORECASE
)
"""A reason that rests on the tool's own word: the claim under test cannot prove itself."""


def load_labels() -> list[dict[str, Any]]:
    """The labels, each with its place in the file (``entry``): an error names the place and
    never the page, because the log of a run is public."""
    path = vault.require() / "labels.yaml"
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text("utf-8")) or {}
    labels = [{**lab, "entry": n} for n, lab in enumerate(data.get("labels") or [], 1)]
    for lab in labels:
        if lab.get("label") not in LABELS or not str(lab.get("reason") or "").strip():
            raise ValueError(
                f"labels.yaml, entry {lab['entry']}: a label is one of {', '.join(LABELS)},"
                " with a reason"
            )
    return labels


def label_fault(lab: dict[str, Any], status: str) -> str | None:
    """Why a label may not be applied to a check with this ``status`` (audit P-12)."""
    if not str(lab.get("by") or "").strip() or not isinstance(lab.get("date"), date):
        return "say who labelled it and when (by, date: 2026-12-27)"
    if status != "undecided":
        return "the check is decided: if it is wrong, correct the check and score the run again"
    if _FROM_THE_TOOL.search(str(lab["reason"])):
        return "the reason rests on the tool's own claim: say what the page or the feed shows"
    return None


def set_label(item: dict[str, Any], lab: dict[str, Any]) -> None:
    item["label"] = lab["label"]
    item["label_reason"] = lab["reason"]
    item["label_by"] = str(lab["by"])
    item["label_on"] = lab["date"].isoformat()


def refuse(faults: list[tuple[Any, str]]) -> None:
    if faults:
        listed = "; ".join(f"entry {entry}: {why}" for entry, why in faults[:20])
        raise ValueError(f"labels.yaml, {len(faults)} labels not applied: {listed}")


def apply_labels(rows: list[dict[str, Any]], run: str) -> int:
    """The review decides what the two readings could not: a signed label replaces the
    status of an undecided check, and of no other. One faulty label stops the run."""
    labels = {(lab["id"], lab["check"]): lab for lab in load_labels() if lab.get("run") == run}
    applied = 0
    faults: list[tuple[Any, str]] = []
    for row in rows:
        for check, item in (row.get("checks") or {}).items():
            for key in LABEL_KEYS:
                item.pop(key, None)
            lab = labels.get((row["id"], check))
            if lab is None:
                continue
            if fault := label_fault(lab, item["status"]):
                faults.append((lab.get("entry"), fault))
                continue
            set_label(item, lab)
            applied += 1
    refuse(faults)
    return applied


def review_queue(rows: list[dict[str, Any]], run: str) -> list[dict[str, Any]]:
    queue = []
    for row in rows:
        for check, item in (row.get("checks") or {}).items():
            if (item.get("label") or item["status"]) != "undecided":
                continue
            claims = row.get("claims") or {}
            queue.append(
                {
                    "run": run,
                    "id": row["id"],
                    "url": row.get("url"),
                    "tier": row["tier"],
                    "category": row["category"],
                    "check": check,
                    "reason": item["reason"],
                    **({"reviewed": item["label_reason"]} if item.get("label") else {}),
                    "claim": _claim_for(check, claims),
                    "features": _features_for(check, row),
                }
            )
    return queue


def _claim_for(check: str, claims: dict[str, Any]) -> Any:
    return {
        "plan": {
            "verdict": claims.get("verdict"),
            "method": claims.get("recommended"),
            "summary": claims.get("method_summary"),
        },
        "rendering": claims.get("rendering"),
        "platform": claims.get("platform"),
        "vendor": {v: c.get("status") for v, c in (claims.get("vendors") or {}).items()},
        "honest_stop": {"verdict": claims.get("verdict"), "delay": claims.get("delay")},
        "estimate": claims.get("est_requests"),
    }.get(check)


def _features_for(check: str, row: dict[str, Any]) -> dict[str, Any]:
    f = row.get("features") or {}
    b = f.get("browser") or {}
    raw = f.get("raw") or {}
    if check == "vendor":
        return {
            "raw_headers": raw.get("header_names"),
            "raw_cookies": raw.get("cookie_names"),
            "browser_cookies": b.get("site_cookie_names"),
            "browser_vendors": b.get("vendors"),
        }
    if check == "platform":
        return {
            "browser_globals": b.get("globals"),
            "browser_platforms": b.get("platforms"),
            "raw_script_hosts": raw.get("script_hosts"),
        }
    return {
        "raw_text_chars": raw.get("text_chars"),
        "browser_text_chars": b.get("text_chars"),
        "raw_items": f.get("raw_items"),
        "browser_items": b.get("items"),
        "check": (row.get("checks") or {}).get(check),
    }


def actions_minutes(run_ids: str | None) -> float | None:
    """Billable minutes of these workflow runs so far (comma-separated ids; each job rounded
    up to a minute): the run itself, and the run whose shards it collects again."""
    token = os.environ.get("GH_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo and run_ids):
        return None
    jobs: list[dict[str, Any]] = []
    for run_id in filter(None, (r.strip() for r in run_ids.split(","))):
        url = f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"
        try:
            r = httpx.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=20)
            jobs += r.json().get("jobs", [])
        except (httpx.HTTPError, ValueError):
            return None
    total = 0
    now = datetime.now(UTC)
    for job in jobs:
        if not job.get("started_at"):
            continue
        start = datetime.fromisoformat(job["started_at"].replace("Z", "+00:00"))
        end_s = job.get("completed_at")
        end = datetime.fromisoformat(end_s.replace("Z", "+00:00")) if end_s else now
        total += max(1, math.ceil((end - start).total_seconds() / 60))
    return float(total)


def run_name(day: str) -> str:
    """battle-<date>, with -2, -3... for a second run the same day (vault and public)."""
    name = f"battle-{day}"
    n = 2
    while (results_dir() / name / "metrics.json").exists() or (
        PROOF_RUNS / f"{name}.json"
    ).exists():
        name = f"battle-{day}-{n}"
        n += 1
    return name


def summary_md(name: str, meta: dict[str, Any], m: dict[str, Any]) -> str:
    o = m["overall"]
    lines = [
        f"# Battle run {name}",
        "",
        f"- status: **{meta['status']}**"
        + (f" ({'; '.join(meta['hold'])})" if meta["hold"] else ""),
        f"- scrapeplanner {meta['version']}, code {meta.get('code') or '-'}"
        + (f", commit `{str(meta['commit'])[:12]}`" if meta.get("commit") else "")
        + (f", planner code of `{meta['planner_ref']}`" if meta.get("planner_ref") else ""),
        f"- {meta['started_at']} to {meta['finished_at']} (UTC); Actions minutes: "
        f"{meta.get('actions_minutes') or '-'}",
        f"- {o['sites']} sites listed, {o['runnable']} runnable, {o['reached']} reached;"
        f" skipped by robots.txt {o['skipped_robots']}, by Terms {o['skipped_terms']}",
        f"- requests: {o['requests']['total']:,} ({o['requests']['scrapeplanner_total']:,} by"
        f" scrapeplanner, {o['requests']['verification_total']:,} to verify)",
        "",
        "| Tier | Reached | Plan worked (95% CI) | Wrong claims | Rendering | Platform |"
        " Vendor | Honest stop | Estimate |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key, t in [("all", o), *m["tiers"].items()]:
        label = "All tiers" if key == "all" else f"{key}. {TIER_NAMES[int(key)]}"
        lines.append(
            f"| {label} | {t['reached']} of {t['runnable']} | "
            f"{metrics.pct(t['plan_worked']['rate'])} ({metrics.ci_text(t['plan_worked'])}) | "
            f"{t['wrong_claims']['k']} | {metrics.pct(t['rendering_accuracy']['rate'])} | "
            f"{metrics.pct(t['platform_accuracy']['rate'])} | "
            f"{metrics.pct(t['vendor_accuracy']['rate'])} | "
            f"{metrics.pct(t['honest_stop']['rate'])} | "
            f"{metrics.pct(t['estimate_accuracy']['rate'])} |"
        )
    return "\n".join(lines) + "\n"


def in_workflow() -> bool:
    return os.environ.get("GITHUB_ACTIONS") == "true"


def measure(
    rows: list[dict[str, Any]], meta: dict[str, Any], run: str, public_file: bool = True
) -> dict[str, Any]:
    """Write the private run files and the public aggregate; return the aggregate."""
    m = metrics.compute(rows)
    meta["hold"] = metrics.hold_reasons(m, meta["shards_seen"], meta["shards_expected"])
    meta["hold"] += meta.pop("code_hold", [])
    meta["status"] = "held" if meta["hold"] else "published"
    out = results_dir() / run
    out.mkdir(parents=True, exist_ok=True)
    with (out / "sites.jsonl").open("w", encoding="utf-8") as fh:
        for row in sorted(rows, key=lambda r: (r["tier"], r["id"])):
            row.pop("traceback", None)
            fh.write(json.dumps(row, sort_keys=True) + "\n")
    queue = review_queue(rows, run)
    meta["review_queue"] = len(queue)
    review = vault.require() / "review" / f"{run}.yaml"
    review.parent.mkdir(parents=True, exist_ok=True)
    review.write_text(
        "# Review queue of one battle run: the checks the two readings could not decide.\n"
        "# Label each case in ../labels.yaml: run, id, check, label (right, wrong or undecided),\n"
        "# reason (what the page shows, not what the tool said), by (who) and date.\n"
        + yaml.safe_dump(
            {"run": run, "cases": queue}, sort_keys=False, width=100, allow_unicode=True
        ),
        "utf-8",
    )
    payload = {"meta": meta, **m}
    (out / "metrics.json").write_text(json.dumps(payload, indent=1) + "\n", "utf-8")
    (out / "summary.md").write_text(summary_md(run, meta, m), "utf-8")
    # the public aggregate names no commit (provenance.PRIVATE_META) and no site
    public = {"meta": provenance.public_meta(meta), **m}
    if not public_file:
        return public
    PROOF_RUNS.mkdir(parents=True, exist_ok=True)
    (PROOF_RUNS / f"{run}.json").write_text(json.dumps(public, indent=1) + "\n", "utf-8")
    return public


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", help="the run's name (its shards are in results/<run>/)")
    parser.add_argument("--expected", type=int, default=1)
    parser.add_argument("--relabel", help="a run name to recompute from its sites.jsonl")
    parser.add_argument("--no-publish", action="store_true")
    args = parser.parse_args(argv)
    # a published number comes from a workflow run that anyone can look up (audit P-12, P-13)
    public_file = in_workflow() or not args.relabel
    if args.relabel:
        run = args.relabel
        out = results_dir() / run
        old = json.loads((out / "metrics.json").read_text("utf-8"))
        rows = [json.loads(x) for x in (out / "sites.jsonl").read_text("utf-8").splitlines() if x]
        meta = old["meta"]
        meta["relabelled_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        meta["relabelled_by_run"] = os.environ.get("RUN_URL")
    else:
        run = args.run or run_name(datetime.now(UTC).date().isoformat())
        raw, shards = read_shards(results_dir() / run / "shards")
        rows = complete(raw)
        now = datetime.now(UTC)
        started = min((s["started_at"] for s in shards if s.get("started_at")), default=None)
        code, code_hold = provenance.shard_code(s.get("code") for s in shards)
        tool_code, _ = provenance.shard_code(s.get("tool_code") for s in shards)
        known = unseen.shown_before(results_dir(), run, tool_code)
        unseen.mark(rows, load(), known, unseen.cited(vault.require()))
        meta = {
            "run": run,
            "version": __import__("scrapeplanner").__version__,
            "code": code,
            "tool_code": tool_code,
            "code_hold": code_hold,
            "commit": os.environ.get("GITHUB_SHA", "local"),
            "planner_ref": os.environ.get("PLANNER_REF") or None,
            "workflow_run": os.environ.get("RUN_URL"),
            "started_at": started or now.isoformat(timespec="seconds"),
            "finished_at": now.isoformat(timespec="seconds"),
            "user_agent": net.USER_AGENT,
            "shards_seen": len(shards),
            "shards_expected": args.expected,
            "actions_minutes": actions_minutes(os.environ.get("RUN_ID")),
        }
    meta["labels_applied"] = apply_labels(rows, run)
    payload = measure(rows, meta, run, public_file)
    o = payload["overall"]
    print(
        json.dumps(
            {
                "run": run,
                "status": meta["status"],
                "hold": meta["hold"],
                "reached": o["reached"],
                "review_queue": meta["review_queue"],
                "plan_worked": o["plan_worked"]["rate"],
                "wrong": o["wrong_claims"]["k"],
            }
        )
    )
    if not public_file:
        print("the vault's files are written; proof/ is written by the workflow (mode: relabel)")
    elif meta["status"] == "published" and not args.no_publish:
        from battle import publish  # noqa: PLC0415 (needs the visual group)

        publish.main([])
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with Path(gh_out).open("a", encoding="utf-8") as fh:
            fh.write(f"run={run}\nstatus={meta['status']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
