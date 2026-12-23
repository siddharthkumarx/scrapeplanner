"""README visuals: current, and the final frame under reduced motion (Chromium needed).

Run with ``uv run --group visual pytest -m visual``. Set ``SCRAPEPLANNER_CHROMIUM`` to a
Chromium binary to use a preinstalled browser; otherwise Playwright's own is used
(``uv run playwright install chromium``). The canvas, text and loop rules that need no
browser are in tests/test_canvas.py.
"""

from __future__ import annotations

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("playwright")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "visuals"))

import browser as chromium_tools  # noqa: E402
import build  # noqa: E402

pytestmark = pytest.mark.visual
ASSETS = ROOT / "assets"
ANIMATED = [ASSETS / "hero.svg", ASSETS / "ladder.svg"]
# The battle visual (README) and the trend (proof/), once a battle run is published.
ANIMATED += [p for p in (ASSETS / "battle.svg", ROOT / "proof" / "trend.svg") if p.exists()]

# Computed state of every element: what a reader sees, independent of antialiasing (I-010).
STATE_JS = """() => [...document.querySelectorAll('svg *')].map(el => {
  const cs = getComputedStyle(el);
  return [el.tagName, el.getAttribute('class') || '', cs.opacity, cs.transform, cs.visibility];
})"""


def test_assets_are_up_to_date() -> None:
    for path, text in build.build().items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale: run build.py"


def test_the_build_script_runs_as_the_docs_say() -> None:
    """From a clean checkout, by its path: only ``src/`` is installed, ``battle/`` is not."""
    command = [sys.executable, "scripts/visuals/build.py", "--check"]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


def _states(browser: Any, svg: Path, *, motion: str, at: float | None) -> tuple[int, list[Any]]:
    """Animation count and per-element state of ``svg`` inlined in a page.

    ``at`` (seconds) pauses every animation at that point of the loop first.
    """
    page = browser.new_page(viewport={"width": 1000, "height": 800}, reduced_motion=motion)
    page.set_content(
        "<!doctype html><html><body style='margin:0'>" + svg.read_text("utf-8") + "</body></html>"
    )
    count = int(page.evaluate("document.getAnimations().length"))
    if at is not None:
        page.evaluate(
            "(t) => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t; })",
            at * 1000,
        )
    states = page.evaluate(STATE_JS)
    page.close()
    return count, states


@pytest.mark.parametrize("svg", ANIMATED, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_reduced_motion_and_the_still_show_the_final_frame(svg: Path) -> None:
    """Under reduced motion nothing moves and every element looks as at the end of the loop;
    the -still.svg (the README's reduced-motion source) looks the same. Compared element by
    element (computed opacity, transform and visibility), not by pixels."""
    loop = float(ET.parse(svg).getroot().get("data-loop-seconds", "0"))
    with chromium_tools.chromium() as browser:
        moving, final = _states(browser, svg, motion="no-preference", at=loop - 0.05)
        _, early = _states(browser, svg, motion="no-preference", at=0.05)
        reduced_count, reduced = _states(browser, svg, motion="reduce", at=None)
        still_count, still = _states(
            browser, svg.with_name(f"{svg.stem}-still.svg"), motion="reduce", at=None
        )
    assert moving > 0
    assert reduced_count == 0
    assert still_count == 0
    assert early != final, "the loop should start from a different frame"
    differ = [(a, b) for a, b in zip(reduced, final, strict=True) if a != b]
    assert not differ, f"reduced motion differs from the final frame: {differ[:3]}"
    differ = [(a, b) for a, b in zip(still, final, strict=True) if a != b]
    assert not differ, f"the still differs from the final frame: {differ[:3]}"
    assert any(float(s[2]) == 1.0 for s in reduced if s[1])
