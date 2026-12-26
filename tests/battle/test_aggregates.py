"""The public aggregate: categories folded to kinds of site, no commit id (audit P-01, P-02)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from battle import metrics, provenance, publish
from battle.metrics import pct


def _row(category: str, i: int, host: str = "") -> dict[str, object]:
    return {"id": f"s{i}", "tier": 2, "category": category, "host": host or f"www.site{i}.org"}


def test_category_is_the_kind_without_detail() -> None:
    assert metrics.public_category("Shopify store, audio (Next.js)") == "Shopify store"
    assert metrics.public_category("framework site, SomeProduct") == "framework site"
    assert metrics.public_category("") == "other"


def test_small_kinds_are_folded_into_other() -> None:
    rows = [_row("store, apparel", i) for i in range(6)]
    rows += [_row("framework site, ProductName", 100 + i) for i in range(2)]
    rows += [_row("airline", 200 + i) for i in range(3)]
    groups = metrics.by_category(rows)
    assert set(groups) == {"store", "other"}
    assert groups["other"]["sites"] == 5
    assert all(not any(c in label for c in ",()") for label in groups)


def test_other_never_stays_under_the_minimum() -> None:
    rows = [_row("store", i) for i in range(6)]
    rows += [_row("news", 10 + i) for i in range(5)]
    rows += [_row("one-off", 99)]  # "other" would hold one site: the smallest kind joins it
    groups = metrics.by_category(rows)
    assert all(v["sites"] >= metrics.MIN_CATEGORY_SITES for v in groups.values())
    assert sum(v["sites"] for v in groups.values()) == len(rows)


def test_a_kind_on_too_few_domains_is_folded() -> None:
    rows = [_row("store", i) for i in range(6)]
    rows += [_row("registry page", 50 + i, host=f"p{i % 2}.registry.org") for i in range(5)]
    rows += [_row("news", 80 + i) for i in range(5)]
    groups = metrics.by_category(rows)
    assert "registry page" not in groups  # five pages, but on one registrable domain
    assert groups["other"]["sites"] >= metrics.MIN_CATEGORY_SITES


def test_public_meta_drops_commit_ids() -> None:
    meta = {"run": "r", "version": "0.2.1", "commit": "a" * 40, "planner_ref": "b" * 7}
    assert provenance.public_meta(meta) == {"run": "r", "version": "0.2.1"}


def test_shards_on_different_code_hold_the_run() -> None:
    assert provenance.shard_code(["sha256:1", "sha256:1", None]) == ("sha256:1", [])
    code, hold = provenance.shard_code(["sha256:1", "sha256:2"])
    assert code is None
    assert hold


def test_code_digest_follows_the_files(tmp_path: Path) -> None:
    (tmp_path / "battle").mkdir()
    (tmp_path / "src" / "scrapeplanner").mkdir(parents=True)
    (tmp_path / "battle" / "a.py").write_text("x = 1\n")
    first = provenance.digest(tmp_path)
    assert first.startswith("sha256:")
    assert provenance.digest(tmp_path) == first
    (tmp_path / "src" / "scrapeplanner" / "b.py").write_text("y = 2\n")
    assert provenance.digest(tmp_path) != first


def test_a_changed_measure_is_said_with_both_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    """FX-1226-01: the estimate was measured on twice the pages, and the page said nothing."""

    def aggregate(name: str, k: int, n: int) -> dict[str, Any]:
        part = {"k": k, "n": n, "rate": k / n}
        return {"meta": {"run": name}, "overall": {"estimate_accuracy": part}}

    spec = {
        "before": "run-a",
        "after": "run-b",
        "metric": "estimate_accuracy",
        "what": "the request estimate",
        "why": "a list counts its pages now",
    }
    monkeypatch.setattr(publish, "_notes_file", lambda: {"measure": [spec]})
    rs = [aggregate("run-a", 205, 208), aggregate("run-b", 314, 427)]
    said = " ".join(publish.measure_lines(rs))
    assert "`run-a`" in said
    assert "205 of 208 (98.6%)" in said
    assert "314 of 427 (73.5%)" in said
    assert "a list counts its pages now" in said
    assert publish.measure_lines(rs[:1]) == []  # a run that is not there is not compared


def test_the_proof_page_names_the_measure_that_changed_on_26_dec() -> None:
    page = " ".join((publish.PROOF / "README.md").read_text("utf-8").split())
    before, after = (
        json.loads((publish.RUNS / f"battle-2026-12-{day}.json").read_text("utf-8"))["overall"][
            "estimate_accuracy"
        ]
        for day in (12, 26)
    )
    for part in (before, after):
        assert f"{part['k']} of {part['n']} ({pct(part['rate'])})" in page
