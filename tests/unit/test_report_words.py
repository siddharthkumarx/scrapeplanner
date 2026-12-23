"""The terminal report as someone reads it who has never collected data from a site: the first
panel is the answer, it says what to do next, and it claims nothing about a page not seen."""

from __future__ import annotations

import io
from typing import Any

import pytest
from rich.console import Console

from scrapeplanner.models import Report
from scrapeplanner.output.terminal import in_short, render
from tests.factory import offline, sites

ROWS = sites.load()


def _first(**wanted: Any) -> dict[str, Any]:
    for row in ROWS:
        if all((row["spec"] | row["truth"]).get(k) == v for k, v in wanted.items()):
            return row
    raise AssertionError(wanted)


def _shown(report: Report, width: int = 80) -> str:
    out = io.StringIO()
    render(report, Console(file=out, width=width, color_system=None))
    return out.getvalue()


KINDS: list[dict[str, Any]] = [
    *({"page": page} for page in ("login", "refusal", "soft404", "slow", "consent", "gate")),
    *({"odd": odd} for odd in ("pdf", "empty", "gone", "redirect_loop", "age_gate", "login_401")),
    *({"odd": odd} for odd in ("robots_forbidden", "robots_down", "no_results", "meta_refresh")),
]


@pytest.mark.parametrize("wanted", KINDS, ids=lambda w: str(next(iter(w.values()))))
def test_without_a_plan_the_first_panel_says_why_and_what_to_do(wanted: dict[str, Any]) -> None:
    _, report = offline.run(_first(**wanted))
    assert report.plan.verdict in ("not_a_fit", "unknown")
    assert report.plan.risks
    assert report.plan.next_steps
    first = _shown(report, 200).split("╰")[0]
    assert "In short" in first
    assert "Do next" in first
    assert "Browser      not known" in first
    assert "Stopped" not in first  # said once, by "In short"
    assert "data is in" not in _shown(report, 200)


def test_an_unread_page_is_not_described() -> None:
    _, report = offline.run(_first(page="forbidden"))
    assert {method.summary for method in report.plan.methods} == {"the page was not read"}


def test_the_answer_is_the_first_and_the_last_thing_on_the_screen() -> None:
    _, report = offline.run(_first(page="records", trap="none", render="server"))
    lines = _shown(report, 200).strip().splitlines()
    assert "Verdict" in lines[1]
    assert "In short" in lines[2]
    assert lines[-1].endswith(in_short(report))
    assert "No browser needed." in lines[-1]


def test_a_list_that_ends_does_not_promise_a_thousand_records() -> None:
    """14 pages of 20 are 280 records, whatever ``--items`` asks for."""
    for row in ROWS:
        if row["spec"].get("paging") == "single" and row["spec"].get("trap") == "none":
            _, report = offline.run(row)
            best = next((m for m in report.plan.methods if m.name == report.plan.recommended), None)
            if best is not None and best.urls == [report.page.final_url]:
                break
    assert "records on this one, and no link to more was seen" in in_short(report)
    _, report = offline.run(_first(paging="pages", trap="none", data="html", render="server"))
    assert "for all" in in_short(report)
    assert "pages of the list" in in_short(report)
    assert "requests for 1,000" not in _shown(report)


def test_the_page_s_own_api_is_the_first_thing_to_try() -> None:
    for row in ROWS:
        if row["spec"].get("data") == "api" and row["spec"].get("render") == "script":
            _, report = offline.run(row)
            if report.plan.recommended == "browser" and report.listing.api:
                break
    assert report.plan.next_steps[0].startswith(f"Try {report.listing.api} first")
