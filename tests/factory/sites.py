"""The 1,000 sites and their right plans, as committed in ``sites.jsonl``.

``python -m tests.factory.sites`` writes the file; a test checks that the generator still
gives the same one, so a right plan cannot be changed quietly after a run.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

from tests.factory import odd, truth
from tests.factory.pages import Site
from tests.factory.spec import SEED, SITES, Spec, matrix

FILE = Path(__file__).with_name("sites.jsonl")
ODD = 150


def specs(count: int = SITES, seed: int = SEED) -> list[Spec]:
    odd_count = count * ODD // SITES
    rng = random.Random(seed + 1)
    return matrix(count - odd_count, seed) + odd.specs(odd_count, lambda: rng.randrange(10**6))


def build(spec: Spec) -> Site | odd.OddSite:
    return odd.OddSite(spec) if "odd" in spec else Site(spec)


def truth_of(spec: Spec) -> dict[str, Any]:
    return odd.OddSite(spec).truth if "odd" in spec else truth.of_matrix(spec)


def rows(count: int = SITES, seed: int = SEED) -> list[dict[str, Any]]:
    return [
        {"id": number, "spec": spec, "truth": truth_of(spec)}
        for number, spec in enumerate(specs(count, seed), 1)
    ]


def dumps(found: list[dict[str, Any]]) -> str:
    return "".join(
        json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n" for row in found
    )


def load(path: Path = FILE) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


if __name__ == "__main__":
    FILE.write_text(dumps(rows()), encoding="utf-8")
    print(f"{FILE.name}: {len(load())} sites, {FILE.stat().st_size:,} bytes", file=sys.stderr)
