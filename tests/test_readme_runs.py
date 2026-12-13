"""The README's recorded outputs are what the current code prints (audit P-25).

The quick start's report, ``--json`` and ``--profile`` blocks and "A real run" are written by
``scripts/real_run.py`` from the responses recorded on 8 Dec 2026. Each test here replays
those responses through ``src/`` and fails when the README shows anything else, so a change
to the planner cannot leave the PyPI page describing an older version.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("real_run", ROOT / "scripts" / "real_run.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


real_run = _load()


@pytest.mark.parametrize("anchor", [anchor for anchor, _, _ in real_run.BLOCKS])
def test_the_readme_block_is_the_replay(anchor: str) -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert anchor not in real_run.stale(text), (
        f"the README block after {anchor!r} is not what the current code prints; "
        "run `uv run python scripts/real_run.py`"
    )


def test_the_real_run_shows_the_version_in_the_repository() -> None:
    from scrapeplanner import __version__

    assert f"scrapeplanner {__version__}  ·  https://web-scraping.dev/product/1" in (
        real_run.real_run()
    )


def _decided(data: dict[str, object]) -> dict[str, object]:
    """A report without what differs between a live run and its replay."""
    data = dict(data)
    for key in ("tool", "duration_seconds", "requests"):
        data.pop(key)
    return data


def _as_recorded(replayed: object, recorded: object) -> object:
    """``replayed`` with only the keys the recording has: a field added to the report since
    8 Dec 2026 (``rendering.external_scripts``) is not a change in what the code decides."""
    if isinstance(replayed, dict) and isinstance(recorded, dict):
        return {k: _as_recorded(v, recorded[k]) for k, v in replayed.items() if k in recorded}
    if isinstance(replayed, list) and isinstance(recorded, list) and len(replayed) == len(recorded):
        return [_as_recorded(a, b) for a, b in zip(replayed, recorded, strict=True)]
    return replayed


@pytest.mark.parametrize("site", ["webscraper-io-static", "web-scraping-dev-product"])
def test_a_readme_recording_replays_without_misses(site: str) -> None:
    report = real_run.replay(site)
    assert report.requests, site


def test_the_hero_recording_is_what_the_current_code_decides() -> None:
    """The hero visual and its caption are drawn from the committed report.json of this
    recording; the current code must still reach the same report from its responses."""
    site = "webscraper-io-static"
    recorded = json.loads((real_run.RUNS / site / "report.json").read_text(encoding="utf-8"))
    replayed = _decided(real_run.replay(site).model_dump(mode="json"))
    assert _as_recorded(replayed, _decided(recorded)) == _decided(recorded)
