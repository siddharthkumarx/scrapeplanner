"""Which pages of a run the tool's rules had not seen before (audit P-03).

A rate on the pages the rules were written from says how well the rules fit that list. The
rate that matters to a new user is the one on pages nobody looked at while writing a rule.
Whether a page is one of those is computed here, never typed:

* the page has an ``added`` date in the vault's ``sites.yaml`` (the first list has none, so
  its pages are known for good);
* no earlier stored run showed its result while the tool's code was another one: from the
  day a result is stored, a rule can have been written from it;
* ``cited.yaml`` in the vault does not name it. A page that somebody looked at while changing
  a detector (by hand, from a bug report) goes there: ``pages: [{id, date, why}]``.

A re-scored stored run has no unseen pages: its rules came after the readings.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from battle.sitelist import Site


def cited(vault_dir: Path) -> set[str]:
    """The pages a detector change was written from, by the vault's ``cited.yaml``."""
    path = vault_dir / "cited.yaml"
    if not path.exists():
        return set()
    pages = (yaml.safe_load(path.read_text("utf-8")) or {}).get("pages") or []
    out = set()
    for number, page in enumerate(pages, 1):
        if not (page.get("id") and isinstance(page.get("date"), date) and page.get("why")):
            raise ValueError(f"cited.yaml: entry {number} needs id, date and why")
        out.add(str(page["id"]))
    return out


def _rows(run_dir: Path) -> Iterable[dict[str, Any]]:
    merged = run_dir / "sites.jsonl"
    files = [merged] if merged.exists() else sorted(run_dir.glob("shards/*/sites.jsonl"))
    for path in files:
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                yield json.loads(line)


def shown_before(results: Path, run: str, tool_code: str | None) -> set[str]:
    """Pages whose result an earlier run stored while the tool's code was another one."""
    known: set[str] = set()
    for run_dir in sorted(p for p in results.iterdir() if p.is_dir() and p.name != run):
        meta: dict[str, Any] = {}
        if (run_dir / "metrics.json").exists():
            meta = json.loads((run_dir / "metrics.json").read_text("utf-8"))["meta"]
        if meta.get("rescore_of") == run:
            continue
        if tool_code is None or meta.get("tool_code") != tool_code:
            known |= {str(row["id"]) for row in _rows(run_dir) if "claims" in row}
    return known


def mark(
    rows: list[dict[str, Any]], sites: Iterable[Site], known: set[str], named: set[str]
) -> int:
    """Set ``unseen`` on the rows of pages the rules had not seen; how many there are."""
    added = {site.id for site in sites if site.added is not None}
    count = 0
    for row in rows:
        row.pop("unseen", None)
        if "claims" in row and row["id"] in added and row["id"] not in known | named:
            row["unseen"] = True
            count += 1
    return count
