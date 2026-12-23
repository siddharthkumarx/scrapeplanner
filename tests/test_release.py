"""What a release must agree on (docs/publish-checklist.md, section 5)."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from scrapeplanner import __version__

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = (ROOT / "CHANGELOG.md").read_text("utf-8")
RELEASES = re.findall(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", CHANGELOG, re.MULTILINE)


def test_the_citation_names_the_newest_release() -> None:
    """It still said 0.2.0 after 0.2.1 was out."""
    citation = yaml.safe_load((ROOT / "CITATION.cff").read_text("utf-8"))
    assert (citation["version"], str(citation["date-released"])) == RELEASES[0]


def test_a_released_version_has_its_section() -> None:
    if ".dev" not in __version__:
        assert __version__ == RELEASES[0][0]


def test_every_release_has_a_link() -> None:
    for version, _ in RELEASES:
        assert f"\n[{version}]: https://github.com/siddharthkumarx/scrapeplanner/" in CHANGELOG
    assert f"/compare/v{RELEASES[0][0]}...HEAD" in CHANGELOG
