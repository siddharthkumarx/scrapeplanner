"""Where the battle's private data lives: the vault (docs/battle.md, "Privacy").

The site list, the per-site results, the labels, the review queue and the earlier
per-site evidence are kept in a private repository, in a folder named after this one.
``BATTLE_VAULT`` names that folder (in Actions: ``$GITHUB_WORKSPACE/vault/scrapeplanner``).
Without it, every command that needs per-site data stops: it fails closed.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV = "BATTLE_VAULT"


class VaultMissing(SystemExit):
    pass


def root() -> Path | None:
    value = os.environ.get(ENV)
    if not value:
        return None
    path = Path(value)
    return path if (path / "sites.yaml").exists() else None


def require() -> Path:
    path = root()
    if path is None:
        raise VaultMissing(
            f"{ENV} is not set to the vault folder (with sites.yaml): the battle's per-site "
            "data is private, so nothing is read, run or published without it"
        )
    return path
