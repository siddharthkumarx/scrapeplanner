#!/usr/bin/env python3
"""Write the README's recorded outputs by replaying the recorded runs with the current code.

Usage::

    uv run python scripts/real_run.py           # rewrite the blocks in README.md
    uv run python scripts/real_run.py --check   # exit 1 if a block is out of date

Two runs of the practice sites, recorded on 8 Dec 2026 under
``checks/results/009-practice/``, feed four blocks: the quick start's report panel, its
``--json`` fields and its ``--profile`` file (webscraper.io), and "A real run"
(web-scraping.dev). The analyzer is the one in ``src/``, so the version printed is the
version the repository carries now. The timings (when the run started, how long it took,
how long each request took) are the recorded ones: a replay is instant, and printing its own
timings would show numbers no network ever gave.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import datetime
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rich.console import Console, RenderableType  # noqa: E402

from scrapeplanner.analyze import Options, analyze  # noqa: E402
from scrapeplanner.models import Report  # noqa: E402
from scrapeplanner.output.profile import to_yaml  # noqa: E402
from scrapeplanner.output.terminal import renderables  # noqa: E402
from scrapeplanner.record import ReplayTransport  # noqa: E402

RUNS = ROOT / "checks" / "results" / "009-practice"
README = ROOT / "README.md"
WIDTH = 100


def replay(site: str) -> Report:
    """The recorded run of ``site`` through the current analyzer, with the recorded timings."""
    run = RUNS / site
    recorded = json.loads((run / "report.json").read_text(encoding="utf-8"))
    transport = ReplayTransport(run / "exchanges")
    report = analyze(
        recorded["input_url"],
        Options(),
        transport=transport,
        sleep=lambda _: None,
        now=datetime.fromisoformat(recorded["started_at"]),
    )
    if transport.misses:
        raise SystemExit(f"{site}: the current code asks for responses never recorded")
    elapsed = {(r["method"], r["url"]): r["elapsed_ms"] for r in recorded["requests"]}
    requests = [
        entry.model_copy(update={"elapsed_ms": elapsed[(entry.method, entry.url)]})
        for entry in report.requests
    ]
    return report.model_copy(
        update={"duration_seconds": recorded["duration_seconds"], "requests": requests}
    )


def _printed(*items: RenderableType) -> str:
    """What a 100-column terminal without colour shows, without trailing blanks."""
    out = StringIO()
    console = Console(
        file=out, width=WIDTH, color_system=None, force_terminal=False, legacy_windows=False
    )
    for item in items:
        console.print(item)
    return "\n".join(line.rstrip() for line in out.getvalue().splitlines()).rstrip("\n")


def quick_start_panel() -> str:
    return _printed(renderables(replay("webscraper-io-static"), WIDTH)["summary"])


def quick_start_json() -> str:
    """The README's jq filter, applied to the replayed ``--json`` report."""
    data = replay("webscraper-io-static").model_dump(mode="json")
    item = data["structured"]["items"][0]
    picked = {
        "platform": data["platform"]["name"],
        "verdict": data["plan"]["verdict"],
        "recommended": data["plan"]["recommended"],
        "requests_used": data["requests_used"],
        "records": {key: item[key] for key in ("type", "source", "count", "fields")},
    }
    return json.dumps(picked, indent=2, ensure_ascii=False)


def quick_start_profile() -> str:
    return to_yaml(replay("webscraper-io-static")).rstrip("\n")


def real_run() -> str:
    """Every section, as ``scrapeplanner URL`` prints it."""
    return _printed(*renderables(replay("web-scraping-dev-product"), WIDTH).values())


BLOCKS: tuple[tuple[str, str, Callable[[], str]], ...] = (
    ("**Report** (first panel", "```text\n", quick_start_panel),
    ("**`--json`**, a few of the fields", "```json\n", quick_start_json),
    ("**`--profile profile.yaml`**", "```yaml\n", quick_start_profile),
    ("## A real run", "```text\n", real_run),
)
"""(text just before the block, its opening fence, what fills it)."""


def _span(text: str, anchor: str, fence: str) -> tuple[int, int]:
    """Start and end of the first ``fence`` block after ``anchor``."""
    start = text.index(fence, text.index(anchor)) + len(fence)
    return start, text.index("\n```\n", start)


def stale(text: str) -> list[str]:
    """The anchors of the blocks whose text differs from the replay."""
    out = []
    for anchor, fence, make in BLOCKS:
        start, end = _span(text, anchor, fence)
        if text[start:end] != make():
            out.append(anchor)
    return out


def written(text: str) -> str:
    for anchor, fence, make in BLOCKS:
        start, end = _span(text, anchor, fence)
        text = text[:start] + make() + text[end:]
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a block is stale")
    args = parser.parse_args()
    text = README.read_text(encoding="utf-8")
    if args.check:
        old = stale(text)
        for anchor in old:
            print(f"README.md: the block after {anchor!r} is stale; run scripts/real_run.py")
        return 1 if old else 0
    README.write_text(written(text), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
