"""Open or update the one GitHub issue labelled ``battle`` when a run brings new
disagreements: checks that are wrong now and were not wrong in the previous published run.

Usage (GitHub Actions, GH_TOKEN, REPO and BATTLE_VAULT set)::

    python -m battle.issue --run battle-2026-12-12

An issue is public: it gives counts per tier and per check only. The cases themselves are
in the private vault (``results/<run>/sites.jsonl``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

from battle import vault
from battle.metrics import status_of
from battle.sitelist import TIER_NAMES

LABEL = "battle"
FOOTER = "\n\n---\n_Opened by the battle workflow (.github/workflows/battle.yml)._"


def wrong_set(run_dir: Path) -> dict[tuple[str, str], int]:
    out = {}
    for line in (run_dir / "sites.jsonl").read_text("utf-8").splitlines():
        row = json.loads(line)
        for check in row.get("checks") or {}:
            if status_of(row, check) == "wrong":
                out[(row["id"], check)] = int(row["tier"])
    return out


def previous_published(results: Path, run: str) -> Path | None:
    mine = json.loads((results / run / "metrics.json").read_text("utf-8"))["meta"]["finished_at"]
    best: tuple[str, Path] | None = None
    for path in results.glob("battle-*/metrics.json"):
        meta: dict[str, Any] = json.loads(path.read_text("utf-8"))["meta"]
        if path.parent.name == run or meta["status"] != "published":
            continue
        if meta["finished_at"] >= mine:
            continue
        # a re-scored stored run shares its run's time and carries the corrected readings
        key = f"{meta['finished_at']} {1 if meta.get('rescore_of') else 0}"
        if best is None or key > best[0]:
            best = (key, path.parent)
    return best[1] if best else None


def new_disagreements(results: Path, run: str) -> Counter[tuple[int, str]]:
    now = wrong_set(results / run)
    before_dir = previous_published(results, run)
    before = wrong_set(before_dir) if before_dir else {}
    return Counter(
        (tier, check) for (sid, check), tier in now.items() if (sid, check) not in before
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    args = parser.parse_args(argv)
    counts = new_disagreements(vault.require() / "results", args.run)
    total = sum(counts.values())
    print(json.dumps({"new_disagreements": total}))
    if not total:
        return 0
    repo, token = os.environ["REPO"], os.environ["GH_TOKEN"]
    api = f"https://api.github.com/repos/{repo}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    lines = [
        f"- tier {tier} ({TIER_NAMES[tier].lower()}), **{check}**: {n}"
        for (tier, check), n in sorted(counts.items())
    ]
    body = (
        f"Run `{args.run}` ([aggregates](../blob/main/proof/runs/{args.run}.json)) found"
        f" {total} new disagreement(s) between a claim of scrapeplanner and the second"
        " reading, per tier and check:\n\n"
        + "\n".join(lines)
        + "\n\nThe cases are in the private battle vault."
        + FOOTER
    )
    with httpx.Client(headers=headers, timeout=30) as client:
        client.post(f"{api}/labels", json={"name": LABEL, "color": "0B7468"})  # 422 if present
        found = client.get(f"{api}/issues", params={"labels": LABEL, "state": "open"}).json()
        if found:
            r = client.post(f"{api}/issues/{found[0]['number']}/comments", json={"body": body})
        else:
            r = client.post(
                f"{api}/issues",
                json={"title": "Battle: new disagreements", "body": body, "labels": [LABEL]},
            )
        r.raise_for_status()
    return 0


if __name__ == "__main__":
    sys.exit(main())
