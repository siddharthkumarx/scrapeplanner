"""The battle's site list (``sites.yaml`` in the private vault): load, validate, decide
what may run.

Each site is one public page (a host and a path) in one of five difficulty tiers. The
list records, per site, the robots.txt and Terms of Service checks with the date they
were made. A site is skipped when robots.txt disallows its page or its Terms forbid
automated access.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from battle import vault

ROOT = Path(__file__).resolve().parents[1]


def sites_file() -> Path:
    """The site list, in the private vault (battle.vault); fails closed without it."""
    return vault.require() / "sites.yaml"


TIERS = (1, 2, 3, 4, 5)
TIER_NAMES = {
    1: "Practice sites",
    2: "Platform stores",
    3: "JavaScript-heavy sites",
    4: "Public data sources",
    5: "Protected sites",
}
PRACTICE_HOSTS = frozenset(
    {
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
)
"""Scraping practice sites: the only sites a public file may name (tier 1)."""
MIN_PER_TIER = 150
SITE_COUNT = 1000

RobotsResult = Literal["allowed", "disallowed", "unreachable"]
TermsResult = Literal["no_ban", "ban", "none_found", "unreadable"]
Rendering = Literal["raw", "browser"]

# Never in the list, subsidiaries and social networks included (the owner's rule).
DENY_DOMAINS = frozenset(
    {
        # Amazon
        "amazon.com",
        "amazon.co.uk",
        "amazon.de",
        "amazon.fr",
        "amazon.ca",
        "amazon.in",
        "amazon.co.jp",
        "amazon.com.au",
        "amazon.es",
        "amazon.it",
        "amazon.com.mx",
        "amazon.com.br",
        "amzn.to",
        "a.co",
        "aws.amazon.com",
        "zappos.com",
        "imdb.com",
        "twitch.tv",
        "goodreads.com",
        "audible.com",
        "wholefoodsmarket.com",
        "shopbop.com",
        "woot.com",
        "abebooks.com",
        "ring.com",
        "primevideo.com",
        # Walmart
        "walmart.com",
        "walmart.ca",
        "samsclub.com",
        "flipkart.com",
        "jet.com",
        # eBay
        "ebay.com",
        "ebay.co.uk",
        "ebay.de",
        "ebay.fr",
        "ebay.ca",
        "ebay.com.au",
        # Google and its properties
        "google.com",
        "google.co.uk",
        "google.de",
        "youtube.com",
        "youtu.be",
        "android.com",
        "kaggle.com",
        "waze.com",
        "fitbit.com",
        "nest.com",
        "blogger.com",
        "blogspot.com",
        "go.dev",
        "golang.org",
        "angular.dev",
        "angular.io",
        "web.dev",
        "chrome.com",
        "deps.dev",
        "firebase.google.com",
        "lit.dev",
        "polymer-project.org",
        "flutter.dev",
        "dart.dev",
        "tensorflow.org",
        "chromium.org",
        # LinkedIn
        "linkedin.com",
        "lnkd.in",
        # Meta and its open-source sites
        "facebook.com",
        "fb.com",
        "meta.com",
        "instagram.com",
        "whatsapp.com",
        "threads.net",
        "threads.com",
        "messenger.com",
        "oculus.com",
        "react.dev",
        "reactjs.org",
        "reactnative.dev",
        "docusaurus.io",
        # X
        "x.com",
        "twitter.com",
        "t.co",
        # other social networks and user communities
        "reddit.com",
        "pinterest.com",
        "tiktok.com",
        "snapchat.com",
        "tumblr.com",
        "discord.com",
        "discord.gg",
        "telegram.org",
        "t.me",
        "mastodon.social",
        "bsky.app",
        "vk.com",
        "weibo.com",
        "quora.com",
        "nextdoor.com",
        "flickr.com",
        "deviantart.com",
        "medium.com",
        "dev.to",
        "stackoverflow.com",
        "stackexchange.com",
        "producthunt.com",
        "meetup.com",
        "strava.com",
        "letterboxd.com",
        "behance.net",
        "dribbble.com",
        "news.ycombinator.com",
        "lobste.rs",
        "substack.com",
        "patreon.com",
    }
)
# Pages the battle never reads: logins, carts, checkouts, accounts, personal searches.
_PRIVATE_PATH = re.compile(
    r"(?:^|/)(?:log-?in|sign-?in|sign-?up|register|account|my-?account|cart|basket|bag"
    r"|checkout|wishlist|orders?|profile|settings)(?:/|$|\.|\?)|[?&](?:q|query|search|s)=",
    re.IGNORECASE,
)
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CheckResult(_Model):
    result: str
    checked_on: date
    source: str
    """How the check was made: a run of `battle.termscheck` or a named public record."""
    note: str | None = None


class Known(_Model):
    """Answers known before any run (practice sites, the URL of a hosted board)."""

    rendering: Rendering | None = None
    platform: str | None = None
    vendor: str | None = None
    source: str


class Site(_Model):
    id: str
    url: str
    host: str
    tier: int
    category: str
    source: str
    added: date | None = None
    """When the page joined the list; every page added after 23 Dec 2026 has it. A page
    without it counts as known to the rules (battle.unseen)."""
    known: Known | None = None
    robots: CheckResult | None = None
    terms: CheckResult | None = None

    @field_validator("id")
    @classmethod
    def _slug(cls, value: str) -> str:
        if not _SLUG.match(value):
            raise ValueError(f"id {value!r} is not a slug")
        return value

    @field_validator("tier")
    @classmethod
    def _tier(cls, value: int) -> int:
        if value not in TIERS:
            raise ValueError(f"tier {value} is not 1 to 5")
        return value

    @model_validator(mode="after")
    def _url(self) -> Site:
        parts = urlsplit(self.url)
        if parts.scheme != "https" or not parts.hostname:
            raise ValueError(f"{self.id}: only https URLs")
        if parts.hostname != self.host:
            raise ValueError(f"{self.id}: host {self.host} does not match {self.url}")
        if denied(self.host):
            raise ValueError(f"{self.id}: {self.host} is on the never-list")
        if _PRIVATE_PATH.search(parts.path + ("?" + parts.query if parts.query else "")):
            raise ValueError(f"{self.id}: login, cart, account or search page")
        if self.robots and self.robots.result not in ("allowed", "disallowed", "unreachable"):
            raise ValueError(f"{self.id}: robots result {self.robots.result!r}")
        if self.terms and self.terms.result not in ("no_ban", "ban", "none_found", "unreadable"):
            raise ValueError(f"{self.id}: terms result {self.terms.result!r}")
        return self

    @property
    def group(self) -> str:
        """Sites of one registrable domain run one after another (the per-host pace)."""
        return registrable(self.host)


class SiteList(_Model):
    sites: list[Site] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> SiteList:
        seen: set[str] = set()
        urls: set[str] = set()
        for site in self.sites:
            if site.id in seen:
                raise ValueError(f"duplicate id {site.id}")
            if site.url in urls:
                raise ValueError(f"duplicate url {site.url}")
            seen.add(site.id)
            urls.add(site.url)
        return self


_TWO_LEVEL = re.compile(r"\.(?:co|com|org|net|gov|ac|edu)\.[a-z]{2}$")


def registrable(host: str) -> str:
    """example.co.uk for www.example.co.uk, example.com for a.b.example.com (no PSL)."""
    host = host.lower().rstrip(".")
    labels = host.split(".")
    keep = 3 if _TWO_LEVEL.search(host) else 2
    return ".".join(labels[-keep:])


def denied(host: str) -> bool:
    host = host.lower()
    return any(host == d or host.endswith("." + d) for d in DENY_DOMAINS) or bool(
        re.search(r"(?:^|\.)(?:amazon|google|ebay|walmart)\.[a-z.]+$", host)
    )


def skip_reason(site: Site) -> Literal["robots", "terms"] | None:
    """Why the battle leaves this site out, from the recorded checks."""
    if site.robots is not None and site.robots.result == "disallowed":
        return "robots"
    if site.terms is not None and site.terms.result == "ban":
        return "terms"
    return None


def load(path: Path | None = None) -> list[Site]:
    data = yaml.safe_load((path or sites_file()).read_text(encoding="utf-8"))
    return SiteList.model_validate(data).sites


def _flow(value: object) -> str:
    """One YAML flow value (strings quoted when needed)."""
    text = yaml.safe_dump(value, default_flow_style=True, width=10_000, sort_keys=False)
    return text.strip().removesuffix("...").strip()


HEADER = """\
# The battle's site list (docs/battle.md in the public repository scrapeplanner). Private:
# never copy a host, URL or name from here into the public repository. One page per site:
# 1 practice sites, 2 platform stores, 3 JavaScript-heavy sites, 4 public data
# sources, 5 protected sites. `robots` and `terms` record the checks with their date;
# a site whose page robots.txt disallows, or whose Terms forbid automated access, is
# skipped by the battle and counted as skipped. Written by `python -m battle.sitelist`.
"""


def dump(sites: list[Site], path: Path | None = None) -> None:
    path = path or sites_file()
    lines = [HEADER.rstrip("\n"), "sites:"]
    for tier in TIERS:
        lines.append(f"  # tier {tier}: {TIER_NAMES[tier].lower()}")
        for site in (s for s in sites if s.tier == tier):
            data = site.model_dump(mode="json", exclude_none=True)
            for key in ("known", "robots", "terms"):
                if key in data:
                    data[key] = {k: v for k, v in data[key].items() if v is not None}
            lines.append(f"  - {_flow(data)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def apply_checks(sites: list[Site], payload: dict[str, object]) -> list[Site]:
    """Record a `battle.termscheck` run (robots and Terms results, with its date)."""
    checked_on = date.fromisoformat(str(payload["checked_on"]))
    source = f"battle.termscheck run of {checked_on.isoformat()}"
    by_host = {str(h["host"]): h for h in payload["hosts"]}  # type: ignore[attr-defined]
    out = []
    for site in sites:
        row = by_host.get(site.host)
        if row is None:
            out.append(site)
            continue
        update: dict[str, object] = {}
        result = row["urls"].get(site.url)
        if result:
            update["robots"] = CheckResult(
                result=result,
                checked_on=checked_on,
                source=source,
                note=row.get("robots_note") or None,
            )
        terms = row.get("terms")
        if terms:
            note = terms.get("note")
            page = terms.get("page")
            if page:
                note = f"{page}: {note}" if note else page
            update["terms"] = CheckResult(
                result=terms["result"], checked_on=checked_on, source=source, note=note
            )
        out.append(site.model_copy(update=update))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="battle/sites.yaml tools")
    sub = parser.add_subparsers(dest="cmd", required=True)
    apply = sub.add_parser("apply", help="record a termscheck run")
    apply.add_argument("checks", type=Path)
    sub.add_parser("stats", help="sites per tier, runnable and skipped")
    args = parser.parse_args(argv)
    sites = load()
    if args.cmd == "apply":
        sites = apply_checks(sites, json.loads(args.checks.read_text("utf-8")))
        dump(sites)
    for tier in TIERS:
        in_tier = [s for s in sites if s.tier == tier]
        reasons = Counter(skip_reason(s) or "runnable" for s in in_tier)
        print(f"tier {tier}: {len(in_tier)} sites, {dict(reasons)}")  # counts only
    print(f"total {len(sites)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
