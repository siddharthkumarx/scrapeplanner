"""The committed sites: the generator still gives them, and no pair of properties is left out."""

from __future__ import annotations

from tests.factory import sites, spec


def test_the_committed_plans_are_the_generators() -> None:
    """A right plan changed by hand after a run, or a new generator without a new file, fails."""
    assert sites.FILE.read_text("utf-8") == sites.dumps(sites.rows())


def test_every_pair_of_two_properties_is_there() -> None:
    rows = sites.load()
    assert len(rows) == spec.SITES
    seen = set()
    for row in rows:
        if "odd" not in row["spec"]:
            seen |= spec.pairs_of(row["spec"])
    possible = {pair for pair in spec._pairs() if pair not in spec.IMPOSSIBLE}
    assert possible <= seen
    assert not seen & set(spec.IMPOSSIBLE)


def test_the_truth_does_not_know_the_tool() -> None:
    for name in ("words", "spec", "pages", "truth", "odd", "sites", "server", "judge"):
        text = sites.FILE.with_name(f"{name}.py").read_text("utf-8")
        assert "from scrapeplanner" not in text, name
        assert "import scrapeplanner" not in text, name
