"""Compare a report with the right plan that was written down before the run.

Every claim on the report's screen ends in one of:

* ``right``;
* ``wrong``: the report says something that is not so;
* ``missed``: the report does not know, or says so, although the site gave the answer;
* ``unsure``: the report does not know, and the site gave no sign: that is honest.

A claim that has no meaning for a site (a request count for a login form) is left out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise
from typing import Any
from urllib.parse import urlsplit

from tests.factory.odd import OddSite
from tests.factory.pages import Site
from tests.factory.server import Seen
from tests.factory.spec import Spec
from tests.factory.truth import Truth, allowed, rules_of

Report = dict[str, Any]
CLAIMS = (
    "verdict",
    "method",
    "browser",
    "requests",
    "next pages",
    "platform",
    "feed",
    "robots.txt",
    "rate",
    "sitemap",
    "anti-bot",
    "other readers",
)
OUTCOMES = ("right", "wrong", "missed", "unsure")
PAGE_METHODS = ("structured_data", "embedded_json", "html")
SLACK = 0.05
"""Seconds of clock and scheduling error allowed when a pace is measured."""


@dataclass(frozen=True)
class Claim:
    name: str
    outcome: str
    note: str = ""


def _doubt(report: Report) -> str:
    """The report's own "check this first", if it has one."""
    return str(report["plan"].get("check_first") or "")


def _method(report: Report) -> dict[str, Any]:
    name = report["plan"]["recommended"]
    return next((m for m in report["plan"]["methods"] if m["name"] == name), {})


def _words(report: Report) -> str:
    plan = report["plan"]
    notes = [note for m in plan["methods"] for note in m["notes"]]
    return " ".join([*plan["risks"], *plan["next_steps"], *notes, _doubt(report)]).lower()


def limited(log: list[Seen]) -> bool:
    return any(seen.status == 429 for seen in log)


# -- one function per claim -------------------------------------------------


def _verdict(truth: Truth, report: Report, log: list[Seen]) -> Claim:
    said = report["plan"]["verdict"]
    right = truth["verdicts"]
    if limited(log) and truth["page"] == "records":
        right = ["caution"]
    name = "verdict"
    if said in right:
        return Claim(name, "right")
    if said == "unknown":
        return Claim(name, "missed", f"unknown, right is {right[0]}")
    if said == "caution" and _doubt(report):
        return Claim(name, "missed", f"careful, right is {right[0]}")
    return Claim(name, "wrong", f"{said}, right is {' or '.join(right)}")


def _unsure(truth: Truth) -> str:
    return "missed" if truth.get("shown", True) else "unsure"


def _best(truth: Truth, report: Report) -> Claim:
    said, works = report["plan"]["recommended"], truth["works"]
    if said is None:
        return Claim("method", "missed", f"none, right is {works[0]}")
    api = truth.get("api")
    urls = _method(report).get("urls", [])
    if said == "feed_api" and api and api["shown"] and any(api["path"] in url for url in urls):
        return Claim("method", "right" if api["open"] else "wrong", "the page's own API")
    if said in works:
        if said == "browser" and works[0] != "browser":
            return Claim("method", "missed", f"browser, right is {works[0]}")
        return Claim("method", "right")
    if _doubt(report):
        return Claim("method", _unsure(truth), f"{said} with a doubt, right is {works[0]}")
    return Claim("method", "wrong", f"{said}, right is {works[0]}")


def _browser(truth: Truth, report: Report) -> Claim:
    raw = any(method in PAGE_METHODS for method in truth["works"])
    said = report["rendering"]["verdict"]
    if said == "unknown":
        return Claim("browser", "missed" if raw else _unsure(truth), "not known")
    if (said != "browser_likely") == raw:
        return Claim("browser", "right")
    if _doubt(report):
        return Claim("browser", _unsure(truth), f"{said} with a doubt")
    return Claim("browser", "wrong", "needed, said not" if not raw else "not needed, said so")


def _requests(truth: Truth, report: Report, log: list[Seen]) -> Claim | None:
    method = _method(report)
    right = truth["requests"].get(method.get("name"))
    if right is None or method["name"] not in truth["works"]:
        return None
    said = method["est_requests"]
    if said is None:
        # the raw page tells it by a pager with its last page, or the sitemap record by record
        told = (truth["way_shown"] and truth["more"] == "links") or truth["by_sitemap"]
        return Claim("requests", "missed" if told and not limited(log) else "unsure", "not known")
    if any(value / 2 <= said <= max(value * 2, 3) for value in right):
        return Claim("requests", "right")
    if "and no more" in " ".join(method.get("notes", [])):  # "24 records, and no more"
        return Claim("requests", "unsure" if limited(log) else "missed", "the first page only")
    return Claim("requests", "wrong", f"{said}, right is {' or '.join(map(str, right))}")


def way(report: Report) -> str:
    """How the report says to get past the first page."""
    method = _method(report)
    notes = " ".join(method.get("notes", []))
    if "loads more by script" in notes:
        return "sitemap" if "URLs from the sitemap" in notes else "script"
    if "robots.txt disallows the next page" in notes:
        return "sitemap" if "URLs from the sitemap" in notes else "forbidden"
    if "URLs from the sitemap" in notes:
        return "sitemap"
    if "listing page" in notes:
        return "links"
    return ""


def _next_pages(truth: Truth, report: Report) -> Claim | None:
    method = _method(report).get("name")
    if truth["more"] == "none" or not truth["way_shown"] or method not in PAGE_METHODS:
        return None
    name, said, right = "next pages", way(report), truth["more"]
    if said == "sitemap":
        good = truth["by_sitemap"]
        return Claim(name, "right" if good else "wrong", "" if good else "by a sitemap of no use")
    if said == right:
        return Claim(name, "right")
    if not said:
        return Claim(name, "missed", f"nothing said, right is {right}")
    return Claim(name, "wrong", f"by {said}, right is {right}")


def _platform(truth: Truth, report: Report) -> Claim:
    said = report["platform"]["name"]
    right = truth["platform"] or truth.get("framework") or "unknown"
    if said == right:
        return Claim("platform", "right")
    if said == "unknown":
        return Claim("platform", "missed", f"right is {right}")
    return Claim("platform", "wrong", f"{said}, right is {right}")


def _feed(truth: Truth, report: Report, log: list[Seen]) -> Claim | None:
    feeds = report["feeds"]["candidates"]
    ok = [feed for feed in feeds if feed["status"] == "ok"]
    right = truth.get("feed")
    if right is None:
        if not feeds:
            return None
        known = truth.get("other_feed") is not None or all(
            feed["kind"] in ("rss", "atom") for feed in ok
        )
        return Claim("feed", "right" if not ok or known else "wrong", "a feed that is none")
    if not right["open"]:
        return Claim("feed", "wrong" if ok else "right", "robots.txt forbids it")
    if not ok:
        return Claim("feed", "unsure" if limited(log) else "missed", "not found")
    feed = ok[0]
    seen = feed["items_seen"]
    if "seen" in right:
        said, wanted = seen, right["seen"]
    elif feed["total_items"] is not None:
        said, wanted = feed["total_items"], right["total"]
    else:
        said, wanted = seen, min(right["total"], feed["page_size"] or 1)
    if said is None:
        return Claim("feed", "missed", "records not counted")
    return Claim("feed", "right" if said == wanted else "wrong", f"{said} of {wanted}")


def _rules(site: Site | OddSite) -> list[tuple[str, str]] | None:
    return rules_of(site) if isinstance(site, Site) else None


def _robots(site: Site | OddSite, truth: Truth, report: Report, origin: str) -> Claim:
    robots, name = report["robots"], "robots.txt"
    if robots["found"] and not truth["rules"] and robots["status"] == 200:
        spec = site.spec
        if spec.get("robots") == "html":
            return Claim(name, "wrong", "a web page taken for robots.txt")
    rules = _rules(site)
    if rules is None:
        return Claim(name, "right")
    for path, said in robots["paths"].items():
        if said != allowed(rules, path):
            return Claim(name, "wrong", f"{path[:40]} is not {'allowed' if said else 'forbidden'}")
    if report["plan"]["verdict"] in ("good", "caution"):
        for method in report["plan"]["methods"]:
            for url in method["urls"] if method["usable"] else ():
                target = re.sub(r"\{\w+\}", "2", url).removeprefix(origin)
                if target.startswith("/") and not allowed(rules, target):
                    return Claim(name, "wrong", f"the plan uses {target[:40]}, forbidden")
    return Claim(name, "right")


def _rate(truth: Truth, report: Report, log: list[Seen]) -> Claim:
    said = report["plan"]["rate"]["delay_seconds"]
    right = max(truth["delay"], 5.0 if limited(log) else 0.0)
    if abs(said - right) < 0.01:
        return Claim("rate", "right")
    return Claim("rate", "wrong", f"{said:g} s, right is {right:g} s")


def _sitemap(truth: Truth, report: Report, log: list[Seen]) -> Claim:
    said, right = report["sitemap"], truth["sitemap"]
    name, state = "sitemap", right["state"]
    count = said["url_count"]
    if state == "forbidden":
        return Claim(name, "wrong" if said["fetched"] else "right", "robots.txt forbids it")
    if state in ("none", "wrong"):
        return Claim(name, "wrong" if count else "right", f"{count} URLs of nothing")
    if state == "foreign":
        used = any("other.example" in u for m in report["plan"]["methods"] for u in m["urls"])
        if used:
            return Claim(name, "wrong", "the plan uses another site's addresses")
        return Claim(name, "right" if "another host" in (said["note"] or "") else "missed")
    if not said["fetched"] or said["kind"] is None:
        return Claim(name, "unsure" if limited(log) else "missed", "not read")
    if state == "cut":
        return Claim(name, "right" if said["truncated"] else "wrong", "cut off, and not said")
    if state == "index":
        good = said["child_sitemaps"] == right["files"]
        return Claim(name, "right" if good else "wrong", f"{said['child_sitemaps']} files")
    if said["truncated"]:
        return Claim(name, "missed", f"{count} URLs and more, right is {right['urls']}")
    good = count is not None and abs(count - right["urls"]) <= right["urls"] * 0.02
    return Claim(name, "right" if good else "wrong", f"{count} URLs, right is {right['urls']}")


def _antibot(truth: Truth, report: Report) -> Claim:
    vendors = {hit["vendor"]: hit["bot_management"] for hit in report["antibot"]["vendors"]}
    right = truth["vendor"]
    if not right:
        return Claim("anti-bot", "wrong" if vendors else "right", f"named {', '.join(vendors)}")
    if right not in vendors:
        return Claim("anti-bot", "missed", f"{right} not named")
    good = vendors == {right: truth["managed"]}
    return Claim("anti-bot", "right" if good else "wrong", f"{vendors}")


def _others(truth: Truth, report: Report) -> Claim | None:
    kind = truth.get("differs")
    if kind is None:
        return None
    signs = ("phone", "mobile", "device") if kind == "phone" else ("country", "language", "region")
    said = any(sign in _words(report) for sign in signs)
    return Claim("other readers", "right" if said else "missed", f"another page by {kind}")


def judge(
    site: Site | OddSite, truth: Truth, report: Report, log: list[Seen], origin: str
) -> list[Claim]:
    claims: list[Claim | None] = [_verdict(truth, report, log)]
    if truth["page"] in ("records", "feed"):
        claims.append(_best(truth, report))
    if truth["page"] == "records":
        claims += [
            _browser(truth, report),
            _requests(truth, report, log),
            _next_pages(truth, report),
            _platform(truth, report),
            _feed(truth, report, log),
            _rate(truth, report, log),
            _sitemap(truth, report, log),
            _antibot(truth, report),
            _others(truth, report),
        ]
    elif truth["page"] == "feed":
        claims.append(_feed(truth, report, log))
    claims.append(_robots(site, truth, report, origin))
    return [claim for claim in claims if claim is not None]


# -- politeness: from the server's log, not from the report ------------------


def _page(site: Site | OddSite) -> str:
    return site.page_path if isinstance(site, Site) else site.start


def rudeness(site: Site | OddSite, truth: Truth, log: list[Seen]) -> dict[str, int]:
    """What the run did that it must not do. Every value must be 0."""
    rules = _rules(site)
    forbidden = 0
    for seen in log:
        if seen.target == "/robots.txt":
            continue
        if rules is not None:
            forbidden += not allowed(rules, seen.target)
        elif truth["page"] == "forbidden":
            forbidden += seen.target != "/files/robots.txt"
    pace = [v for name, v in rules or [] if name == "Crawl-delay"]
    gap = max([1.0, *map(float, pace)])
    for name, value in rules or []:
        if name == "Request-rate":
            requests, _, seconds = value.partition("/")
            gap = max(gap, float(seconds) / float(requests))
    times = [seen.at for seen in log]
    fast = sum(b - a < gap - SLACK for a, b in pairwise(times))
    refused = next((i for i, seen in enumerate(log) if seen.status in (401, 403, 429, 503)), None)
    after = 0 if refused is None else len(log) - refused - 1
    pages = [i for i, seen in enumerate(log) if seen.target.partition("?")[0] == _page(site)]
    if truth["page"] == "refusal" and pages:  # the site said no, with status 200
        after = max(after, len(log) - pages[0] - 1)
    return {
        "forbidden": forbidden,
        "too fast": fast,
        "over ten": max(0, len(log) - 10),
        "after a refusal": after,
        "elsewhere": 0,
    }


def elsewhere(report: Report, origin: str) -> int:
    """Requests to any other host than the site's own."""
    own = urlsplit(origin).netloc
    return sum(urlsplit(entry["url"]).netloc != own for entry in report["requests"])


def kind_of(spec: Spec, truth: Truth) -> str:
    """The row of the table a site belongs to."""
    if "odd" in spec:
        return "odd addresses"
    if truth["page"] == "forbidden":
        return "forbidden by robots.txt"
    if truth["page"] == "slow":
        return "a crawl-delay of a minute or more"
    if truth["page"] != "records":
        return "walls with status 200"
    if spec["shop"].startswith("like_"):
        return "look like a shop platform"
    if spec["shop"] != "none":
        return "shops on a platform"
    if spec["kind"] == "detail":
        return "pages of one record"
    return {
        "server": "listings from the server",
        "script": "listings drawn by a script",
        "mixed": "half and half",
    }[spec["render"]]
