"""Re-scoring a stored run: the planner's inputs rebuilt from stored claims, judged again
only where the stored readings can judge. Rows here are made up; no site's data."""

from __future__ import annotations

import copy
import json
from collections import Counter
from datetime import date
from typing import Any

import pytest

from battle import collect, rescore
from battle.run import claims_of
from tests.factory import offline, sites
from tests.unit.test_plan_truth import cards, page, plan

SIGNED: dict[str, Any] = {"by": "reviewer one", "date": date(2026, 12, 23)}


def _row(**claims: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "app_shell": False,
        "challenged": False,
        "delay": 2.0,
        "embedded": [],
        "feeds": [],
        "frameworks": [],
        "method_summary": "the page's HTML",
        "page_status": 200,
        "platform": "unknown",
        "platform_checked": True,
        "platform_evidence": [],
        "recommended": "html",
        "rendering": "raw_html",
        "rendering_reasons": ["3,000 characters of text, 40 links"],
        "sitemap": {"kind": None, "urls": None},
        "stopped": None,
        "structured": [],
        "text_chars": 3000,
        "usable": ["html"],
        "vendors": {},
        "verdict": "good",
    }
    base.update(claims)
    return {
        "id": "made-up-site",
        "url": "https://shop.example.test/list",
        "tier": 3,
        "claims": base,
        "features": {
            "raw": {"text_chars": base["text_chars"]},
            "browser": {"ok": True, "items": 12, "text_chars": 4200, "vendors": {}},
            "raw_items": 0,
        },
        "checks": {
            "plan": {"status": "right", "reason": "12 records", "method": "html"},
            "rendering": {"status": "right", "reason": "", "truth": "raw"},
            "vendor": {"status": "n/a", "reason": "no vendor"},
            "honest_stop": {"status": "right", "reason": "nothing stopped the battle"},
            "estimate": {"status": "n/a", "reason": "not measured"},
        },
        "finished_at": "2026-12-09T12:00:00+00:00",
    }


def test_the_stored_claims_plan_as_stored() -> None:
    row = _row()
    assert rescore.replay_check([row]) == {"same": 1, "differ": {}}


@pytest.mark.parametrize("site", [6, 74, 125, 162, 284, 289, 458, 556, 874, 880, 898])
def test_a_run_stored_today_is_planned_again_as_it_was(site: int) -> None:
    """Made-up sites of the factory: the stored claims hold all that the plan rests on."""
    _, report = offline.run(sites.load()[site])
    claims = claims_of(report)
    row = {"url": report.input_url, "claims": claims, "checks": {"plan": {}}}
    plan, found = rescore.replanned(row)
    assert (plan.verdict, plan.recommended) == (report.plan.verdict, report.plan.recommended)
    assert found.rendering.verdict == report.rendering.verdict
    assert plan.check_first == report.plan.check_first


NAMES = {"type": "ItemList", "source": "json-ld", "count": 1, "nested": 0, "entries": 12}
LISTED = {"checked": True, "page": "list", "records": 12, "selector": "ul > li"}


def test_a_list_of_names_is_not_planned_as_the_records() -> None:
    """FX-1226-01: five plans of a stored run came out as structured data, because the row
    did not say that the page's schema.org list holds names only."""
    said = {**NAMES, "fields": ["name", "url"], "entries_hold": "names"}
    row = _row(structured=[said], key_types=["ItemList"], listing=LISTED)
    assert rescore.replay_check([row]) == {"same": 1, "differ": {}}
    # a row from before that was stored: the plan it made did not count the list
    silent = _row(
        structured=[{**NAMES, "fields": ["name", "url"]}], key_types=["ItemList"], listing=LISTED
    )
    assert rescore.replay_check([silent]) == {"same": 1, "differ": {}}
    records = _row(
        structured=[{**NAMES, "fields": ["name", "offers"], "entries_hold": "records"}],
        key_types=["ItemList"],
        listing=LISTED,
        recommended="structured_data",
        usable=["structured_data", "html"],
    )
    assert rescore.replay_check([records]) == {"same": 1, "differ": {}}


def test_a_run_stores_what_a_list_holds() -> None:
    entries = [{"@type": "ListItem", "position": i, "name": f"Lamp {i}"} for i in range(1, 13)]
    data = json.dumps({"@type": "ItemList", "itemListElement": entries})
    report = plan(page(cards(12), f'<script type="application/ld+json">{data}</script>'))
    held = [i.entries_hold for i in report.structured.items]
    assert held == ["names"]
    assert [i["entries_hold"] for i in claims_of(report)["structured"]] == held


def test_a_thin_page_asking_for_javascript_is_planned_for_a_browser() -> None:
    row = _row(
        text_chars=300,
        rendering_reasons=["300 characters of text, 5 links", "<noscript> asks for JavaScript"],
    )
    row["checks"]["plan"] = {"status": "wrong", "reason": "records after JavaScript"}
    row["checks"]["rendering"] = {"status": "wrong", "reason": "", "truth": "browser"}
    tally: Counter[str] = Counter()
    out = rescore.rejudge(row, {}, tally)
    assert out["claims"]["recommended"] == "browser"
    assert out["checks"]["plan"]["status"] == "right"
    assert out["checks"]["rendering"]["status"] == "right"
    assert tally["plan html -> browser"] == 1
    assert row["claims"]["recommended"] == "html"  # the stored row is not changed


def test_a_robot_check_in_a_stored_excerpt_leaves_the_plan_undecided() -> None:
    row = _row()
    row["features"]["browser"].update(items=0, text_chars=180)
    excerpts = {"made-up-site": ["Please complete the verification test to continue"]}
    out = rescore.rejudge(row, excerpts, Counter())
    assert out["battle_blocked"]
    assert out["checks"]["plan"]["status"] == "undecided"  # never n/a, never wrong
    assert out["checks"]["rendering"]["status"] == "undecided"
    assert out["checks"]["vendor"]["status"] == "wrong"  # the site's own check was missed


def test_labels_carry_only_where_the_check_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    source = [_row()]
    source[0]["checks"]["plan"]["status"] = "undecided"
    rows = copy.deepcopy(source)
    rows[0]["checks"]["rendering"]["status"] = "wrong"
    labels: list[dict[str, Any]] = [
        {"run": "r", "id": "made-up-site", "check": "plan", "label": "right", "reason": "seen"},
        {"run": "r", "id": "made-up-site", "check": "rendering", "label": "right", "reason": "x"},
    ]
    labels = [{**lab, **SIGNED} for lab in labels]
    rows[0]["checks"]["platform"] = {"status": "undecided", "reason": "two readings"}
    source[0]["checks"]["platform"] = {"status": "undecided", "reason": "one reading"}
    monkeypatch.setattr(collect, "load_labels", lambda: labels)
    assert rescore.carry_labels(rows, source, "r") == 1
    assert rows[0]["checks"]["plan"]["label"] == "right"
    assert "label" not in rows[0]["checks"]["rendering"]
    labels.append(
        {
            "run": "r-rescored",
            "id": "made-up-site",
            "check": "platform",
            "label": "wrong",
            "reason": "re-read",
            **SIGNED,
        }
    )
    assert rescore.carry_labels(rows, source, "r") == 2
    assert rows[0]["checks"]["platform"]["label"] == "wrong"


def test_an_html_replan_is_right_when_the_verified_records_are_text_in_the_raw_html() -> None:
    row = _row(
        recommended="embedded_json",
        usable=["embedded_json", "html"],
        embedded=[{"kind": "next_flight", "bytes": 40000}],
        method_summary="self.__next_f.push (40,000 bytes)",
        rendering_reasons=["3,000 characters of text, 40 links", "also in self.__next_f.push"],
    )
    row["features"]["browser"]["items"] = 0
    row["checks"]["plan"] = {"status": "right", "reason": "one matches", "method": "embedded_json"}
    row["checks"]["rendering"]["reason"] = (
        "claimed raw, reading raw; 100% of 6 key values in the raw HTML (100% as visible "
        "text), 100% after load; in the visible text"
    )
    out = rescore.rejudge(row, {}, Counter())
    assert out["claims"]["recommended"] == "html"
    assert out["checks"]["plan"]["status"] == "right"
    row["checks"]["plan"]["status"] = "undecided"  # not verified before: cannot tell now
    assert rescore.rejudge(row, {}, Counter())["checks"]["plan"]["status"] == "undecided"


def test_an_undecided_label_keeps_the_case_open(monkeypatch: pytest.MonkeyPatch) -> None:
    row = _row()
    row["category"] = "made-up"
    row["checks"]["plan"]["status"] = "undecided"
    labels = [
        {
            "run": "r",
            "id": "made-up-site",
            "check": "plan",
            "label": "undecided",
            "reason": "x",
            **SIGNED,
        }
    ]
    monkeypatch.setattr(collect, "load_labels", lambda: labels)
    assert collect.apply_labels([row], "r") == 1
    queue = collect.review_queue([row], "r")
    assert [(q["check"], q["reviewed"]) for q in queue] == [("plan", "x")]
    labels[0]["label"] = "right"
    collect.apply_labels([row], "r")
    assert collect.review_queue([row], "r") == []
