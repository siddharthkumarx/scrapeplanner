"""The battle's per-site data stays private (docs/battle.md, "Privacy").

The public repository keeps aggregates only. These tests fail when a public file
(every file git tracks here, the commit messages too) holds:

* a hostname of the private site list (or, for a hosted job board, its board URL), other
  than a scraping practice site: checked when the vault is present (``BATTLE_VAULT``), as
  in the battle workflow before anything is published;
* a URL whose host is neither a practice site, nor a reserved test domain, nor the
  project's own infrastructure and references, nor an endpoint a detector names;
* a per-site file of the battle: the site list, labels, review queue, per-site results.

A failure prints counts only, because a public repository's CI log is public; set
``BATTLE_PRIVACY_VERBOSE=1`` locally to see what was found.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
import yaml

from battle import vault
from battle.sitelist import PRACTICE_HOSTS

ROOT = Path(__file__).resolve().parents[2]
BINARY = (".gz", ".png", ".mp4", ".woff2", ".ttf", ".otf", ".ico", ".jpg", ".pyc")
MULTI_TENANT = frozenset({"job-boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com"})
"""Hosted boards: the host is the provider's; the board path names the company."""
PRACTICE_RECORDINGS = (
    "tests/fixtures/books-toscrape/",
    "tests/fixtures/quotes-toscrape/",
    "tests/fixtures/scrapethissite/",
    "tests/fixtures/webscraper-io/",
    "checks/results/009-practice/",
)
"""Recordings of practice pages: the hosts their bodies reference are practice data."""
ALLOWED_HOSTS = frozenset(
    {
        # the project, its packaging and its references
        "github.com",
        "api.github.com",
        "raw.githubusercontent.com",
        "pypi.org",
        "test.pypi.org",
        "files.pythonhosted.org",
        "img.shields.io",
        "keepachangelog.com",
        "semver.org",
        "steadydata.co",
        "www.contributor-covenant.org",
        "json-schema.org",
        "schema.org",
        "www.sitemaps.org",
        "www.w3.org",
        "creativecommons.org",
        "fontsource.org",
        "scripts.sil.org",
        "simpleicons.org",
        # endpoints and asset hosts that the detectors name as signals
        "api.w.org",
        "boards-api.greenhouse.io",
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
        "api.lever.co",
        "jobs.lever.co",
        "api.ashbyhq.com",
        "jobs.ashbyhq.com",
        "cdn.shopify.com",
        "cdn11.bigcommerce.com",
        "static.parastorage.com",
        "images.squarespace-cdn.com",
        "js.datadome.co",
        "ct.captcha-delivery.com",
        "errors.edgesuite.net",
        "cdn.jsdelivr.net",
        "wpvip.com",
        # reserved for documentation and tests (RFC 2606, RFC 6761)
        "example.com",
    }
)
ALLOWED_SUFFIXES = (".awswaf.com",)
"""Vendor sensor hosts the detectors name, with per-customer subdomains."""
ALLOWED_PREFIXES = ("www.google.com/schemas/",)
"""XML namespace URLs, not sites."""
RESERVED_TLD = re.compile(r"\.(?:test|example|invalid|localhost)$")
URL = re.compile(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,})(/[^\s\"'<>)\]]*)?")
TOKEN = re.compile(r"(?<![a-z0-9.-])[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)+(?:/[a-z0-9._%-]+)?")


def _public_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return [ROOT / f for f in out if not f.endswith(BINARY) and (ROOT / f).is_file()]


def _read(path: Path) -> str | None:
    try:
        return path.read_text("utf-8")
    except UnicodeDecodeError:
        return None


def _report(what: str, found: dict[str, set[str]]) -> str:
    if os.environ.get("BATTLE_PRIVACY_VERBOSE") == "1":
        return f"{what}: " + "; ".join(f"{k}: {sorted(v)[:5]}" for k, v in found.items())
    hits = sum(len(v) for v in found.values())
    return f"{what}: {hits} in {len(found)} public files (BATTLE_PRIVACY_VERBOSE=1 to list)"


def test_no_battle_per_site_file_is_public() -> None:
    for name in ("battle/sites.yaml", "battle/labels.yaml", "battle/review.yaml"):
        assert not (ROOT / name).exists(), "a per-site battle file is in the public tree"
    assert not list((ROOT / "checks" / "results").glob("battle-*")), "per-site battle results"
    for run in (ROOT / "checks" / "results").iterdir():
        for report in run.glob("*/report.json"):
            host = urlsplit(json.loads(report.read_text("utf-8"))["input_url"]).hostname
            assert host in PRACTICE_HOSTS, "a public live-check run of a non-practice site"


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


def test_proof_holds_aggregates_only() -> None:
    for path in (ROOT / "proof" / "runs").glob("*.json"):
        keys = _keys(json.loads(path.read_text("utf-8")))
        assert not keys & {"id", "url", "host", "hosts", "sites_list", "features", "claims"}


def test_every_public_url_is_a_practice_site_or_infrastructure() -> None:
    found: dict[str, set[str]] = {}
    for path in _public_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(PRACTICE_RECORDINGS):
            continue
        text = _read(path)
        if text is None:
            continue
        for m in URL.finditer(text):
            host = m.group(1).lower().rstrip(".")
            full = host + (m.group(2) or "")
            if (
                host in PRACTICE_HOSTS
                or host in ALLOWED_HOSTS
                or host.endswith(ALLOWED_SUFFIXES)
                or RESERVED_TLD.search(host)
                or full.startswith(ALLOWED_PREFIXES)
            ):
                continue
            found.setdefault(rel, set()).add(host)
    assert not found, _report("URLs of sites that are not practice sites", found)


def _vault_identifiers() -> set[str]:
    root = vault.root()
    if root is None:
        pytest.skip("the site list is private: set BATTLE_VAULT to check it")
    sites = yaml.safe_load((root / "sites.yaml").read_text("utf-8"))["sites"]
    ids: set[str] = set()
    for site in sites:
        host = str(site["host"]).lower()
        if host in PRACTICE_HOSTS:
            continue
        if host in MULTI_TENANT:
            ids.add((host + urlsplit(site["url"]).path).lower().rstrip("/"))
        else:
            ids.add(host)
            ids.add(re.sub(r"^www\d?\.", "", host))
    return ids


def _hits(text: str, ids: set[str]) -> set[str]:
    found = set()
    for m in TOKEN.finditer(text.lower()):
        token = m.group(0)
        host = token.split("/")[0].rstrip(".")
        for candidate in (host, token.rstrip("/")):
            if candidate in ids:
                found.add(candidate)
    return found


def test_no_vault_hostname_in_a_public_file() -> None:
    ids = _vault_identifiers()
    found: dict[str, set[str]] = {}
    for path in _public_files():
        text = _read(path)
        if text is None:
            continue
        hits = _hits(text, ids)
        if hits:
            found[path.relative_to(ROOT).as_posix()] = hits
    assert not found, _report("hostnames of the private site list", found)


def test_no_vault_hostname_in_a_commit_message() -> None:
    ids = _vault_identifiers()
    log = subprocess.run(
        ["git", "log", "--format=%B"], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout
    hits = _hits(log, ids)
    assert not hits, _report("hostnames of the private site list", {"commit messages": hits})
