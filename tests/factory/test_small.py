"""The factory's small, fixed part, in every test run: about a hundred of the 1,000 sites.

Chosen so that every kind of claim that was wrong or missed on the first run (0.2.1, in
``results/before.json``) comes up at least once for every kind of site it was found on, and so
does every value of every property and every odd site. ``late.jsonl`` adds the sites that were
wrong on a seed the rules had not seen.

A site runs in this process, without a socket or a pause (``offline.py``). A failure here
means that a claim got worse than it is in ``results/after.json``: look at the site with
``python -m tests.factory.run --only ID --keep DIR``.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any

import pytest

from tests.factory import judge, offline, sites

RESULTS = sites.FILE.parent / "results"
_PARTS_THAT_VARY = re.compile(r"/\S+|[\d,.]+")


def _not_right(name: str) -> list[dict[str, Any]]:
    notes = json.loads((RESULTS / f"{name}.json").read_text("utf-8"))["not_right"]
    return [note for note in notes if note["outcome"] != "unsure"]


def chosen() -> list[int]:
    """The fewest sites (found greedily) that bring up everything there is to bring up."""
    rows = {row["id"]: row for row in sites.load()}
    shows: dict[int, set[tuple[str, ...]]] = defaultdict(set)
    for note in _not_right("before"):
        row = rows[note["id"]]
        what = _PARTS_THAT_VARY.sub("*", str(note.get("note", "")))
        kind = judge.kind_of(row["spec"], row["truth"])
        shows[row["id"]].add((note["claim"], note["outcome"], what, kind))
    for row in rows.values():
        spec = row["spec"]
        named = {"odd": spec["odd"]} if spec.get("odd") else spec
        for name, value in named.items():
            if isinstance(value, (str, bool)):
                shows[row["id"]].add((name, str(value)))
    left = set().union(*shows.values())
    out = []
    while left:
        best = max(shows, key=lambda i: (len(shows[i] & left), -i))
        out.append(best)
        left -= shows[best]
    return sorted(out)


ROWS = {row["id"]: row for row in sites.load()}
CHOSEN = chosen()
LATE = [json.loads(line) for line in sites.FILE.with_name("late.jsonl").open(encoding="utf-8")]
MISSED = {(note["id"], note["claim"]) for note in _not_right("after")}


def _run(row: dict[str, Any]) -> tuple[list[judge.Claim], dict[str, int], int]:
    served, report = offline.run(row)
    said = report.model_dump(mode="json")
    claims = judge.judge(served.site, row["truth"], said, served.log, served.origin)
    manners = judge.rudeness(served.site, row["truth"], served.log)
    return claims, manners, judge.elsewhere(said, served.origin)


@pytest.mark.parametrize("number", CHOSEN)
def test_no_claim_is_wrong_and_no_request_is_rude(number: int) -> None:
    claims, manners, elsewhere = _run(ROWS[number])
    assert [c for c in claims if c.outcome == "wrong"] == []
    assert [c for c in claims if c.outcome == "missed" and (number, c.name) not in MISSED] == []
    assert not any(manners.values()), manners
    assert elsewhere == 0


@pytest.mark.parametrize("row", LATE, ids=lambda row: str(row["id"]))
def test_the_sites_that_were_wrong_on_an_unseen_seed(row: dict[str, Any]) -> None:
    claims, manners, elsewhere = _run(row)
    assert [c for c in claims if c.outcome == "wrong"] == []
    assert not any(manners.values()), manners
    assert elsewhere == 0


def test_the_part_is_small_and_stays_the_same() -> None:
    """The committed sites and the committed baseline choose it: a change of either shows."""
    assert 90 <= len(CHOSEN) <= 120
    assert max(CHOSEN) <= len(ROWS)
