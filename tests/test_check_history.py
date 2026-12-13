"""scripts/check_history.py finds per-site files in any commit of any ref (audit P-01)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_history.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _check(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin"},
    )


def test_a_private_file_in_an_old_commit_or_tag_fails(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "checks" / "results" / "002-sites" / "a-store").mkdir(parents=True)
    (tmp_path / "checks" / "results" / "002-sites" / "a-store" / "report.json").write_text("{}")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "old")
    _git(tmp_path, "tag", "v0.0.1")
    _git(tmp_path, "rm", "-rq", "checks")
    (tmp_path / "README.md").write_text("clean now\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "removed")
    result = _check(tmp_path)
    assert result.returncode == 1, result.stdout
    assert "private paths in some commit: 0" not in result.stdout
    assert "a-store" not in result.stdout  # counts only


def test_practice_results_and_fixtures_are_public(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    for rel in (
        "checks/results/009-practice/books-toscrape/report.json",
        "tests/fixtures/books-toscrape/meta.json",
        "tests/golden/expected/books-toscrape.json",
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("{}")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "practice")
    result = _check(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "clean" in result.stdout
