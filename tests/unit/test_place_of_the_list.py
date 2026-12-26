"""An empty element that is not the list's place (FX-1226-01, cause b, rendering).

In battle-2026-12-26 pages with all their text in the raw HTML were sent to a browser, because
of an empty entry of a news ticker, and of the spinner inside the search field.
"""

from __future__ import annotations

import pytest

from tests.unit.test_plan_truth import RUN, WORDS, page, plan

BOOK = f"<h1>The book of lamps</h1><p>{WORDS * 6}</p>"
FIELD = (
    '<form id="searchbar"><div class="search-wrapper"><input type="search" name="q">'
    '<div class="spinner-wrapper"><i class="fa fa-spinner"></i></div></div></form>'
)
TICKER = '<ul class="ticker"><li class="ticker-item"></li><li class="ticker-item"></li></ul>'


@pytest.mark.parametrize("other", [FIELD, TICKER])
def test_the_page_is_not_sent_to_a_browser(other: str) -> None:
    report = plan(page(other + BOOK, RUN))
    assert report.listing.empty is None
    assert report.rendering.verdict != "browser_likely"
    assert report.plan.recommended == "html"


@pytest.mark.parametrize(
    "place",
    [
        '<ul class="results"></ul>',
        '<ul><li class="skeleton"></li><li class="skeleton"></li></ul>',
        '<input type="search"><div class="spinner"></div>',
        '<form><input type="hidden" name="state"><div class="spinner"></div></form>',
    ],
)
def test_the_place_of_a_list_is_still_seen(place: str) -> None:
    report = plan(page("<h1>Our lamps</h1>" + place, RUN))
    assert report.listing.empty is not None
    assert report.plan.recommended == "browser"
