"""Which code produced a run, without naming a git commit in a public file.

A public aggregate (``proof/runs/<run>.json``) names the scrapeplanner version and a content
digest of the code that ran: sha256 over the path and bytes of every ``.py`` file under
``src/scrapeplanner/`` and ``battle/``. Anyone can recompute it from a checkout, a tag or the
sdist (``python -m battle.provenance``), and it stays true when git history is rewritten. A
commit id would not: after a rewrite an old id can still be fetched from the host and lead to
whatever its tree held (audit P-01). Commit ids stay in the vault's private ``metrics.json``.
"""

from __future__ import annotations

import hashlib
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CODE_DIRS = ("src/scrapeplanner", "battle")
TOOL_DIRS = ("src/scrapeplanner",)
"""The tool alone: its rules can be the same while the battle's own code changes."""
PRIVATE_META = ("commit", "planner_ref")
"""Meta keys that the vault keeps and a public aggregate never carries."""


def code_files(root: Path = ROOT, dirs: Iterable[str] = CODE_DIRS) -> list[Path]:
    files: list[Path] = []
    for top in dirs:
        files += [p for p in (root / top).rglob("*.py") if "__pycache__" not in p.parts]
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def digest(root: Path = ROOT, files: Iterable[Path] | None = None) -> str:
    """sha256 of the code, as ``sha256:<first 16 hex digits>``."""
    h = hashlib.sha256()
    for path in files if files is not None else code_files(root):
        h.update(path.relative_to(root).as_posix().encode() + b"\0")
        h.update(path.read_bytes() + b"\0")
    return "sha256:" + h.hexdigest()[:16]


def tool_digest(root: Path = ROOT) -> str:
    """The digest of scrapeplanner's own code, without the battle's."""
    return digest(root, code_files(root, TOOL_DIRS))


def public_meta(meta: Mapping[str, Any]) -> dict[str, Any]:
    """The run's meta for a public file: no commit id of any kind."""
    return {k: v for k, v in meta.items() if k not in PRIVATE_META}


def shard_code(digests: Iterable[str | None]) -> tuple[str | None, list[str]]:
    """The code of a run from its shards' digests, and a hold reason when they differ."""
    seen = sorted({d for d in digests if d})
    if len(seen) > 1:
        return None, [f"shards ran {len(seen)} different versions of the code"]
    return (seen[0] if seen else None), []


def main() -> int:
    print(digest())
    return 0


if __name__ == "__main__":
    sys.exit(main())
