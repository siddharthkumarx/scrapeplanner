#!/usr/bin/env python3
"""Check that no commit of any ref holds the battle's private data (audit P-01).

Run it in a full clone (``git clone --mirror`` or ``git fetch --tags --unshallow``), before
a history goes public and after a clean-up (docs/maintainers-leak-cleanup.md)::

    python3 scripts/check_history.py                     # private paths in any commit
    BATTLE_VAULT=<vault>/scrapeplanner python3 scripts/check_history.py
        # also any host of the site list or of the earlier live checks, in any file of
        # any commit and in any commit message

Every branch, tag and other ref is read (``git rev-list --all``). It prints counts only, so
its output may be pasted anywhere; ``--verbose`` lists the files it found (keep that output
private). Exit status 1 when anything is found. With ``--expressions`` (and the vault) it
prints, instead, a ``git filter-repo --replace-text`` file for those hosts: private output,
never commit it. Standard library only; run it with ``uv run`` so that it also knows the
battle's never-list.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

PRACTICE_FIXTURES = ("books-toscrape", "quotes-toscrape", "scrapethissite", "webscraper-io")
PRIVATE_PATHS = (
    re.compile(r"^checks/results/(?!009-practice/|\.gitkeep$)[^/]+/"),
    re.compile(r"^battle/(sites|labels|review)\.ya?ml$"),
    re.compile(r"^tests/fixtures/(?!(?:" + "|".join(PRACTICE_FIXTURES) + r")/)[^/]+/"),
    re.compile(r"^tests/golden/expected/(?!(?:" + "|".join(PRACTICE_FIXTURES) + r")\.json$)"),
    re.compile(r"^scripts/results_notes\.yml$"),
)
"""Per-site files: live-check results other than the public practice run, the battle's site
list, labels and review queue, recordings and golden files of non-practice sites."""
PRACTICE_HOSTS = {
    "books.toscrape.com",
    "quotes.toscrape.com",
    "toscrape.com",
    "webscraper.io",
    "www.scrapethissite.com",
    "web-scraping.dev",
    "www.scrapingcourse.com",
    "scrapingclub.com",
    "sandbox.oxylabs.io",
    "scrapeme.live",
    "crawler-test.com",
    "practicesoftwaretesting.com",
    "www.demoblaze.com",
    "automationexercise.com",
    "tutorialsninja.com",
    "the-internet.herokuapp.com",
}
SHARED_HOSTS = {"job-boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com"}
"""Hosted job boards: the provider's host is public; the board path names the company."""
PUBLIC_HOSTS = {"example.com", "example.org", "example.net"}
"""Reserved for documentation (RFC 2606). The battle's never-list (battle/sitelist.py,
DENY_DOMAINS) is added when the checkout has it: those hosts are named to be refused."""
try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from battle.sitelist import DENY_DOMAINS

    PUBLIC_HOSTS |= set(DENY_DOMAINS)
except ImportError:  # outside the repository's environment (uv run): reserved names only
    pass
TOKEN = re.compile(rb"(?<![a-z0-9.-])[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)+")


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], input=data, capture_output=True, check=True).stdout


def private_hosts(vault: Path) -> set[bytes]:
    """Hosts of the battle's site list and of the live checks 001 to 008, lower case."""
    hosts: set[str] = set()
    sites = vault / "sites.yaml"
    if sites.exists():
        hosts |= set(re.findall(r"\bhost:\s*['\"]?([A-Za-z0-9.-]+)", sites.read_text()))
    for report in (vault / "legacy").rglob("report.json"):
        try:
            url = json.loads(report.read_text("utf-8")).get("input_url") or ""
        except (OSError, ValueError):
            continue
        if "://" in url:
            hosts.add(url.split("/")[2])
    out: set[bytes] = set()
    for host in hosts:
        h = host.lower().rstrip(".")
        if h in PRACTICE_HOSTS or h in SHARED_HOSTS or h in PUBLIC_HOSTS:
            continue
        out.add(h.encode())
        out.add(re.sub(r"^www\d?\.", "", h).encode())
    return out


def main(argv: list[str]) -> int:
    verbose = "--verbose" in argv
    if "--expressions" in argv:
        vault_dir = os.environ.get("BATTLE_VAULT")
        if not vault_dir:
            print("--expressions needs BATTLE_VAULT", file=sys.stderr)
            return 2
        for host in sorted(private_hosts(Path(vault_dir))):
            name = re.escape(host.decode())
            print(f"regex:(?i)(?<![a-z0-9.-]){name}(?![a-z0-9-])==>site.invalid")
        return 0
    if git("rev-parse", "--is-shallow-repository").strip() == b"true":
        print("a shallow clone: run this in a full clone (git fetch --unshallow --tags)")
        return 2
    commits = git("rev-list", "--all").split()
    paths: dict[str, set[str]] = {}
    blobs: dict[bytes, str] = {}
    for line in git("rev-list", "--all", "--objects").splitlines():
        sha, _, path = line.partition(b" ")
        name = path.decode("utf-8", "replace")
        if name and any(p.search(name) for p in PRIVATE_PATHS):
            paths.setdefault(name.split("/")[0] + "/" + name.split("/")[1], set()).add(name)
        if name:
            blobs.setdefault(sha, name)
    found = 0
    n_paths = sum(len(v) for v in paths.values())
    print(f"{len(commits)} commits on {len(git('show-ref').splitlines())} refs read")
    print(f"private paths in some commit: {n_paths}")
    if verbose:
        for top, names in sorted(paths.items()):
            print(f"  {top}: {len(names)}")
    found += n_paths

    vault = os.environ.get("BATTLE_VAULT")
    if vault:
        hosts = private_hosts(Path(vault))
        hit_files: dict[str, set[str]] = {}
        types = git("cat-file", "--batch-check", data=b"\n".join(blobs) + b"\n")
        wanted = [ln.split()[0] for ln in types.splitlines() if b" blob " in ln]
        batch = git("cat-file", "--batch", data=b"\n".join(wanted) + b"\n")
        pos = 0
        while pos < len(batch):
            header_end = batch.index(b"\n", pos)
            sha, _, size = batch[pos:header_end].split(b" ")
            start = header_end + 1
            body = batch[start : start + int(size)].lower()
            pos = start + int(size) + 1
            hits = {t for t in TOKEN.findall(body) if t in hosts}
            if hits:
                hit_files.setdefault(blobs[sha], set()).update(h.decode() for h in hits)
        messages = git("log", "--all", "--format=%B").lower()
        msg_hits = {t.decode() for t in TOKEN.findall(messages) if t in hosts}
        print(f"site-list hosts named in file versions: {len(hit_files)}")
        print(f"site-list hosts named in commit messages: {len(msg_hits)}")
        if verbose:
            for name, hs in sorted(hit_files.items()):
                print(f"  {name}: {len(hs)}")
        found += len(hit_files) + len(msg_hits)
    else:
        print("BATTLE_VAULT not set: hostnames not checked")
    print("clean" if not found else "NOT CLEAN")
    return 0 if not found else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
