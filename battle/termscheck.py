"""The site-list check: robots.txt and Terms of Service of every site (GitHub Actions only).

Usage::

    python -m battle.termscheck --out DIR            # the sites never checked
    python -m battle.termscheck --out DIR --all      # every site again
    python -m battle.sitelist apply DIR/checks.json  # record the results in sites.yaml

DIR is in the private vault (the Terms sentences it keeps are never published).

Per host, at most four requests, two seconds apart: robots.txt, the home page (to find
the Terms link), and up to two Terms pages. Sites whose Terms were read elsewhere (a
named public record in ``terms.source``) get the robots.txt check only. A block or
challenge stops the host: its Terms are recorded as ``unreadable``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from selectolax.lexbor import LexborHTMLParser

from battle import net, sitelist, terms
from battle.sitelist import Site, registrable

TERMS_TEXT = re.compile(
    r"\bterms\b|conditions|\btos\b|nutzungsbedingungen|\bagb\b|mentions l[ée]gales|\bcgu\b"
    r"|\bcgv\b|aviso legal|condiciones|termini|voorwaarden",
    re.IGNORECASE,
)
DEFAULT_PATHS = (
    "/terms",
    "/terms-of-service",
    "/terms-of-use",
    "/policies/terms-of-service",
    "/terms-and-conditions",
    "/legal/terms",
)
REQUESTS_PER_HOST = 4


def terms_links(html: str, base: str) -> list[str]:
    """Links to a Terms page on the same site, best first."""
    tree = LexborHTMLParser(html)
    found: list[tuple[int, str]] = []
    site = registrable(urlsplit(base).hostname or "")
    for a in tree.css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        text = a.text(strip=True)[:80]
        if not href or href.startswith(("mailto:", "javascript:", "#", "tel:")):
            continue
        url = urljoin(base, href).split("#")[0]
        host = urlsplit(url).hostname or ""
        if registrable(host) != site or urlsplit(url).scheme != "https":
            continue
        path = urlsplit(url).path.lower()
        score = 0
        if TERMS_TEXT.search(text):
            score += 2
        if re.search(r"terms|conditions|/tos\b|/legal", path):
            score += 1
        if re.search(r"privacy|cookie|shipping|refund|return", text + " " + path, re.I):
            score -= 3
        if score > 0 and all(url != u for _, u in found):
            found.append((score, url))
    found.sort(key=lambda item: -item[0])
    return [url for _, url in found]


def check_host(
    host: str,
    sites: list[Site],
    gate: net.HostGate,
    hosts: net.HostState,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    budget = net.SiteBudget(limit=REQUESTS_PER_HOST)
    origin = f"https://{host}"
    client = net.Client(gate, hosts, budget, transport=transport)
    out: dict[str, Any] = {"host": host, "urls": {}, "terms": None, "requests": 0}
    try:
        # robots.txt: fetched directly (it is the rule itself, so it needs no rule).
        hosts.robots[host] = net.Robots(None, None, False)  # allow this one fetch
        got = client.get(f"{origin}/robots.txt", "robots")
        if isinstance(got, net.Refused):
            robots = net.Robots(None, None, True, f"robots.txt: {got.reason} {got.detail}")
            reachable = False
        else:
            robots = net.Robots.from_response(got.status, got.text, got.content_type)
            reachable = True
            if got.status >= 400 and got.status not in (404, 410):
                hosts.stopped.pop(host, None)  # a refused robots.txt is a rule, not a page
        hosts.robots[host] = robots
        out["robots_status"] = robots.status
        out["robots_note"] = robots.note
        for site in sites:
            if not reachable:
                out["urls"][site.url] = "unreachable"
            else:
                out["urls"][site.url] = "allowed" if robots.allowed(site.url) else "disallowed"
        if all(
            s.terms is not None and not s.terms.source.startswith("battle.termscheck")
            for s in sites
        ):
            out["terms"] = None  # read elsewhere: kept as recorded
            return out
        if not reachable or robots.disallow_all:
            out["terms"] = {"result": "unreadable", "note": robots.note or "robots.txt unread"}
            return out
        candidates: list[str] = []
        home = client.get(f"{origin}/", "home")
        if isinstance(home, net.Response) and 200 <= home.status < 300:
            candidates = terms_links(home.text, home.final_url)[:2]
        stop = hosts.stopped_for(host)
        if stop:
            out["terms"] = {"result": "unreadable", "note": f"stopped: {stop}"}
            return out
        if not candidates:
            candidates = [origin + p for p in DEFAULT_PATHS[:2]]
        tried = []
        for url in candidates:
            page = client.get(url, "terms")
            if isinstance(page, net.Refused):
                tried.append(f"{urlsplit(url).path}: {page.reason}")
                continue
            if page.status != 200:
                tried.append(f"{urlsplit(url).path}: HTTP {page.status}")
                if hosts.stopped_for(host):
                    break
                continue
            result = terms.classify(page.text)
            if result.terms == "none_found":
                tried.append(f"{urlsplit(url).path}: no policy text")
                continue
            word = ""
            if result.sentence:
                m = terms.automation(result.sentence) or terms.reuse_ban(result.sentence)
                word = m.group(0) if m else ""
            out["terms"] = {
                "result": result.terms,
                "page": urlsplit(page.final_url).path,
                "note": f"names '{word}'" if word else None,
                "sentence": result.sentence,  # artifact only
            }
            return out
        stop = hosts.stopped_for(host)
        result_name = "unreadable" if stop else "none_found"
        out["terms"] = {"result": result_name, "note": "; ".join(tried)[:200] or None}
        return out
    finally:
        out["requests"] = budget.used
        client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--only", nargs="*", help="site ids")
    parser.add_argument("--all", action="store_true", help="every site, checked or not")
    args = parser.parse_args(argv)
    sites = sitelist.load()
    if args.only:
        sites = [s for s in sites if s.id in set(args.only)]
    elif not args.all:
        sites = [s for s in sites if s.robots is None]  # the sites never checked
    by_host: dict[str, list[Site]] = {}
    for site in sites:
        by_host.setdefault(site.host, []).append(site)
    # one worker per registrable domain, so hosts of one site run one after another
    groups: dict[str, list[str]] = {}
    for host in by_host:
        groups.setdefault(registrable(host), []).append(host)
    gate, hosts = net.HostGate(), net.HostState()
    started = datetime.now(UTC)

    def run_group(names: list[str]) -> list[dict[str, Any]]:
        return [check_host(h, by_host[h], gate, hosts) for h in names]

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for chunk in pool.map(run_group, groups.values()):
            results.extend(chunk)
    # The log of a public repository's run is public: counts only, never a host.
    found = Counter(str((r["terms"] or {}).get("result", "kept")) for r in results)
    print(
        json.dumps(
            {
                "hosts": len(results),
                "terms": dict(found),
                "requests": sum(r["requests"] for r in results),
            }
        )
    )
    args.out.mkdir(parents=True, exist_ok=True)
    payload = {
        "checked_on": started.date().isoformat(),
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "user_agent": net.USER_AGENT,
        "requests": sum(r["requests"] for r in results),
        "hosts": results,
    }
    (args.out / "checks.json").write_text(json.dumps(payload, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
