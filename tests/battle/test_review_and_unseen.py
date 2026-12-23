"""Who labelled a case, which pages a rule had not seen, and the code behind a run (audit
P-03, P-12, P-13). The vault here is a folder with made-up rows."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from battle import collect, metrics, publish, unseen
from battle.sitelist import Site

LABEL: dict[str, Any] = {
    "run": "battle-2026-12-26",
    "id": "s1",
    "check": "plan",
    "label": "right",
    "reason": "the feed lists the 12 lamps of the page",
    "by": "reviewer one",
    "date": date(2026, 12, 27),
    "entry": 7,
}


def _row(i: int, status: str = "right", **more: Any) -> dict[str, Any]:
    return {
        "id": f"s{i}",
        "tier": 2,
        "category": "store",
        "host": f"site{i}.test",
        "claims": {"platform": "unknown", "recommended": "html", "verdict": "good"},
        "checks": {"plan": {"status": status, "reason": "made up"}},
        **more,
    }


def _site(i: int, added: date | None = None) -> Site:
    return Site(
        id=f"s{i}",
        url=f"https://s{i}.example.com/list",
        host=f"s{i}.example.com",
        tier=2,
        category="store",
        source="x",
        added=added,
    )


def _apply(monkeypatch: pytest.MonkeyPatch, status: str = "undecided", **changed: Any) -> Any:
    row = _row(1, status)
    label = {k: v for k, v in {**LABEL, **changed}.items() if v is not None}
    monkeypatch.setattr(collect, "load_labels", lambda: [label])
    collect.apply_labels([row], "battle-2026-12-26")
    return row["checks"]["plan"]


def test_a_signed_label_decides_an_undecided_case(monkeypatch: pytest.MonkeyPatch) -> None:
    item = _apply(monkeypatch)
    assert item["label"] == "right"
    assert (item["label_by"], item["label_on"]) == ("reviewer one", "2026-12-27")


@pytest.mark.parametrize(
    ("changed", "status", "why"),
    [
        ({"by": None}, "undecided", "who labelled it"),
        ({"date": None}, "undecided", "who labelled it"),
        ({"date": "yesterday"}, "undecided", "who labelled it"),
        ({}, "wrong", "correct the check"),
        ({}, "right", "correct the check"),
        ({"reason": "the tool saw a decisive signal"}, "undecided", "own claim"),
        ({"reason": "scrapeplanner counted 12"}, "undecided", "own claim"),
    ],
)
def test_other_labels_stop_the_run(
    monkeypatch: pytest.MonkeyPatch, changed: dict[str, Any], status: str, why: str
) -> None:
    with pytest.raises(ValueError, match=why) as error:
        _apply(monkeypatch, status, **changed)
    assert "entry 7" in str(error.value)
    assert "s1" not in str(error.value)  # the log of a run is public: no page is named


def test_a_faulty_labels_file_names_the_entry_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BATTLE_VAULT", str(tmp_path))
    text = "labels:\n- {run: r, id: private-name, check: plan, label: maybe, reason: x}\n"
    (tmp_path / "labels.yaml").write_text(text, "utf-8")
    (tmp_path / "sites.yaml").write_text("sites: []\n", "utf-8")
    with pytest.raises(ValueError, match="entry 1") as error:
        collect.load_labels()
    assert "private-name" not in str(error.value)


def _store(vault: Path, run: str, tool_code: str | None, ids: list[int]) -> None:
    out = vault / "results" / run
    out.mkdir(parents=True)
    (out / "sites.jsonl").write_text("".join(json.dumps(_row(i)) + "\n" for i in ids), "utf-8")
    (out / "metrics.json").write_text(json.dumps({"meta": {"tool_code": tool_code}}), "utf-8")


def test_a_page_is_unseen_until_a_rule_can_have_been_written_from_it(tmp_path: Path) -> None:
    _store(tmp_path, "battle-1", None, [1, 2])  # before the tool's digest was stored
    _store(tmp_path, "battle-2", "sha256:old", [1, 2, 3])
    _store(tmp_path, "battle-3", "sha256:now", [1, 2, 3, 4])
    (tmp_path / "cited.yaml").write_text(
        "pages:\n- {id: s6, date: 2026-12-28, why: a bug report}\n", "utf-8"
    )
    joined = date(2026, 12, 24)
    sites = [_site(1), *(_site(i, joined) for i in range(2, 7)), _site(7)]
    rows = [_row(i) for i in range(1, 8)]
    known = unseen.shown_before(tmp_path / "results", "battle-4", "sha256:now")
    assert unseen.mark(rows, sites, known, unseen.cited(tmp_path)) == 2
    # 2 and 3 were shown under older code, 6 is named by a change, 1 and 7 have no date;
    # 4 was shown, but the code is still the one that had not seen it
    assert [r["id"] for r in rows if r.get("unseen")] == ["s4", "s5"]
    assert unseen.shown_before(tmp_path / "results", "battle-4", None) == {"s1", "s2", "s3", "s4"}


def test_a_citation_needs_a_date_and_a_reason(tmp_path: Path) -> None:
    (tmp_path / "cited.yaml").write_text("pages:\n- {id: private-name}\n", "utf-8")
    with pytest.raises(ValueError, match="entry 1") as error:
        unseen.cited(tmp_path)
    assert "private-name" not in str(error.value)


def test_few_unseen_pages_give_no_rate() -> None:
    few = [_row(i, unseen=True) for i in range(metrics.MIN_UNSEEN - 1)]
    assert metrics.compute(few)["unseen"] == {"pages": 29, "enough": False}
    one_domain = [_row(i, unseen=True, host=f"a{i}.shop.example") for i in range(40)]
    assert not metrics.compute(one_domain)["unseen"]["enough"]
    enough = [_row(i, unseen=i < 40) for i in range(60)]
    got = metrics.compute(enough)["unseen"]
    assert got["enough"]
    assert got["plan_worked"]["n"] == 40


def test_an_unseen_rate_is_published_only_with_the_code_it_rests_on() -> None:
    block = metrics.compute([_row(i, unseen=True) for i in range(40)])["unseen"]
    meta = {"run": "battle-4", "tool_code": "sha256:now"}
    assert "40 pages that no rule had seen" in publish.unseen_text({"meta": meta, "unseen": block})
    assert publish.unseen_text({"meta": {"run": "battle-1"}}) == ""
    for bad in ({"run": "battle-4"}, {**meta, "rescore_of": "battle-3"}):
        with pytest.raises(ValueError, match="battle-4"):
            publish.unseen_text({"meta": bad, "unseen": block})


def test_every_row_keeps_the_commit_of_its_shard(tmp_path: Path) -> None:
    for shard, commit in enumerate(("a" * 40, "b" * 40)):
        out = tmp_path / f"shard-{shard}"
        out.mkdir()
        (out / "sites.jsonl").write_text(json.dumps(_row(shard)) + "\n", "utf-8")
        (out / "meta.json").write_text(json.dumps({"commit": commit, "code": "c"}), "utf-8")
    rows, metas = collect.read_shards(tmp_path)
    assert [r["commit"] for r in rows] == ["a" * 40, "b" * 40]
    assert len(metas) == 2


def test_relabelling_on_a_computer_leaves_proof_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A published number comes from a workflow run; the vault's files are written anywhere."""
    vault, proof = tmp_path / "vault", tmp_path / "proof"
    monkeypatch.setenv("BATTLE_VAULT", str(vault))
    monkeypatch.setattr(collect, "PROOF_RUNS", proof)
    run = "battle-2026-12-26"
    out = vault / "results" / run
    out.mkdir(parents=True)
    rows = [_row(1, "undecided"), _row(2)]
    (out / "sites.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    meta = {"run": run, "version": "0.2.2", "started_at": "x", "finished_at": "2026-12-26"}
    meta |= {"shards_seen": 1, "shards_expected": 1}  # type: ignore[dict-item]
    (out / "metrics.json").write_text(json.dumps({"meta": meta}), "utf-8")
    signed = {k: v for k, v in LABEL.items() if k not in ("entry", "date")}
    text = "labels:\n- " + json.dumps(signed)[:-1] + ", date: 2026-12-27}\n"
    (vault / "labels.yaml").write_text(text, "utf-8")
    (vault / "sites.yaml").write_text("sites: []\n", "utf-8")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    assert collect.main(["--relabel", run]) == 0
    assert not proof.exists()
    stored = json.loads((out / "metrics.json").read_text("utf-8"))
    assert stored["meta"]["relabelled_at"]
    assert stored["overall"]["plan_worked"]["k"] == 2
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RUN_URL", "https://example.com/runs/1")
    assert collect.main(["--relabel", run, "--no-publish"]) == 0
    public = json.loads((proof / f"{run}.json").read_text("utf-8"))
    assert public["meta"]["relabelled_by_run"] == "https://example.com/runs/1"
    assert "reviewer one" not in json.dumps(public)
