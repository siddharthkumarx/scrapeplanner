"""The default terminal report (rich)."""

from __future__ import annotations

import re
from typing import Any

from rich import box
from rich.console import Console, Group, RenderableType
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from scrapeplanner.models import METHOD_LABELS, METHOD_SHORT, MethodPlan, Report, vendor_label
from scrapeplanner.planner import describe

VERDICT_STYLE = {
    "good": ("GOOD FIT", "bold green"),
    "caution": ("POSSIBLE, WITH CARE", "bold yellow"),
    "not_a_fit": ("NOT A FIT", "bold red"),
    "unknown": ("UNKNOWN", "bold magenta"),
}
BROWSER_LABELS = {
    "raw_html": "no: the data is in the page's HTML",
    "embedded_json": "no: the data is in the page's scripts",
    "browser_likely": "yes: a script draws the records",
    "unknown": "not known",
}
PAGE_METHODS = ("structured_data", "embedded_json", "html")
HOW = {
    "feed_api": "Read the public feed",
    "structured_data": "Read the schema.org data in the pages",
    "embedded_json": "Read the JSON inside the pages",
    "html": "Read the pages' HTML",
    "browser": "Open the pages in a browser",
}
"""The recommended method as something to do."""


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
"""Control characters (escape sequences, bells) that text from a site must never send to
the terminal. Line breaks and tabs stay."""


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return _CONTROL.sub("?", value)
    if isinstance(value, dict):
        return {_clean(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def sanitized(report: Report) -> Report:
    """The report with every control character replaced: page text, URLs and headers come
    from the site, and the input URL from the command line."""
    return Report.model_validate(_clean(report.model_dump()))


def _plain(value: RenderableType | str) -> RenderableType:
    """A string cell as literal text: rich would read ``[...]`` in it as markup."""
    return Text(value) if isinstance(value, str) else value


def _kv(rows: list[tuple[str, RenderableType | str]]) -> Table:
    table = Table.grid(padding=(0, 2))
    table.add_column(style="dim", no_wrap=True, max_width=28, overflow="ellipsis")
    table.add_column(overflow="fold", min_width=12)
    for key, value in rows:
        table.add_row(_plain(key), _plain(value))
    return table


def _yes(value: bool) -> Text:
    return Text("allowed", style="green") if value else Text("disallowed", style="red")


def _fmt_hours(hours: float | None) -> str:
    if hours is None:
        return "-"
    minutes = hours * 60
    if minutes < 1:
        return "< 1 min"
    if minutes < 90:
        return f"{minutes:.0f} min"
    return f"{hours:.1f} h"


def _browser(report: Report) -> str:
    verdict, best = report.rendering.verdict, report.plan.recommended
    if verdict == "unknown" and report.plan.check_first:
        return "not known: no records seen in the page's HTML"
    if verdict == "raw_html" and report.plan.check_first:
        return "not known: the page has records, and an empty place for a longer list"
    if verdict == "browser_likely" and best not in (None, "browser"):
        return "no: a script draws the page, but the best method does not need it"
    return BROWSER_LABELS[verdict]


def _sentence(text: str) -> str:
    if not text.startswith("robots.txt"):
        text = text[:1].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else f"{text}."


def _held(report: Report, best: MethodPlan) -> int | None:
    """How many records the recommended feed holds, where its answer says so."""
    if best.name != "feed_api" or not best.urls:
        return None
    base = best.urls[0].split("?")[0]
    for feed in report.feeds.candidates:
        if feed.status == "ok" and feed.url.split("?")[0] == base:
            whole = feed.total_items
            if whole is None and (feed.items_seen or 0) < (feed.page_size or 0):
                whole = feed.items_seen  # one answer, and not a full one
            return whole
    return None


def in_short(report: Report) -> str:
    """The whole answer in a sentence or two, for someone who reads nothing else."""
    plan = report.plan
    best = next((m for m in plan.methods if m.name == plan.recommended), None)
    if best is None or plan.verdict in ("not_a_fit", "unknown"):
        return _sentence(plan.risks[0]) if plan.risks else "Nothing to plan from."
    cost = ""
    alone = best.urls == [report.page.final_url or report.page.url]
    if best.name in PAGE_METHODS and alone and report.listing.page == "list":
        cost = f"{report.listing.records} records on this one"
        if best.partial:
            cost += ", only a part of the list: the plan says why"
        else:
            cost += ", and no link to more was seen: they may be all of them"
    elif best.partial:
        cost = "it holds a part of the records only"
    elif best.est_requests is not None:
        time = _fmt_hours(best.est_hours).replace("< 1 min", "under a minute")
        held = _held(report, best)
        reach = f"up to {plan.items:,} records"
        if held is not None and held < plan.items:
            reach = f"all {held:,} records" if held != 1 else "the one record"
        cost = (
            f"{best.est_requests:,} {_plural(best.est_requests, 'request')} for "
            f"{reach}, {time} at the polite rate"
        )
    if plan.check_first:
        return f"Not settled: do the check first. If plain requests get the records: {cost}."
    said = f"{HOW[best.name]}: {cost}." if cost else f"{HOW[best.name]}."
    said += " A script draws the records." if best.name == "browser" else " No browser needed."
    if any(hit.bot_management for hit in report.antibot.vendors):
        said += " Bot management watches the site: stop at the first refusal."
    if report.stopped:
        said += " The site refused one request of this run: see Stopped."
    return said


def _first_step(report: Report) -> list[tuple[str, RenderableType | str]]:
    """What to do now, where the answer is not simply the plan."""
    plan = report.plan
    if plan.check_first:
        return [("Check first", _sentence(plan.check_first))]
    if plan.recommended == "browser" and plan.next_steps:
        return [("Do next", _sentence(plan.next_steps[0]))]
    if plan.verdict in ("not_a_fit", "unknown") and plan.next_steps:
        return [("Do next", _sentence(plan.next_steps[0]))]
    return []


def _summary(report: Report) -> Table:
    plan = report.plan
    label, style = VERDICT_STYLE[plan.verdict]
    antibot = ", ".join(
        vendor_label(hit.vendor, hit.status, hit.bot_management) for hit in report.antibot.vendors
    )
    rows: list[tuple[str, RenderableType | str]] = [
        ("Verdict", Text(label, style=style)),
        ("In short", in_short(report)),
        *_first_step(report),
        ("Best method", METHOD_LABELS[plan.recommended] if plan.recommended else "none"),
        ("Platform", describe(report.platform)),
        ("Anti-bot", antibot or "none seen"),
        ("Browser", _browser(report)),
        (
            "Polite rate",
            f"1 request every {plan.rate.delay_seconds:g}s"
            + (
                f", max {plan.rate.max_requests_per_day:,}/day"
                if plan.rate.max_requests_per_day
                else ""
            ),
        ),
        (
            "This run",
            f"{report.requests_used} of at most {report.max_requests} requests, "
            f"{report.duration_seconds:.1f}s",
        ),
    ]
    if report.stopped and plan.verdict in ("good", "caution"):  # else "In short" says why
        rows.append(("Stopped", Text(f"{report.stopped.detail}", style="red")))
    return _kv(rows)


def _methods(report: Report) -> Table:
    plan = report.plan
    table = Table(box=box.SIMPLE_HEAD, expand=True, pad_edge=False)
    table.add_column("#", justify="right", width=2)
    table.add_column("Method", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    table.add_column(f"Req. for {plan.items:,}", justify="right", no_wrap=True)
    table.add_column("Time", justify="right", no_wrap=True)
    table.add_column("Details", overflow="fold", ratio=1)
    for index, method in enumerate(plan.methods, 1):
        if method.name == plan.recommended:
            status = Text("recommended", style="bold green")
        elif method.usable:
            status = Text("usable", style="green")
        else:
            status = Text("no", style="dim")
        details = method.summary
        if method.notes:
            details += "\n" + "\n".join(f"- {note}" for note in method.notes)
        table.add_row(
            str(index),
            METHOD_SHORT[method.name],
            status,
            f"{method.est_requests:,}" if method.est_requests is not None else "-",
            _fmt_hours(method.est_hours),
            Text(details),
        )
    return table


def _methods_compact(report: Report) -> Group:
    """The plan as a list, for terminals narrower than ``NARROW`` columns."""
    plan = report.plan
    lines: list[RenderableType] = []
    for index, method in enumerate(plan.methods, 1):
        if method.name == plan.recommended:
            status = Text("recommended", style="bold green")
        elif method.usable:
            status = Text("usable", style="green")
        else:
            status = Text("no", style="dim")
        head = Text.assemble(
            (f"{index} ", "dim"), (METHOD_SHORT[method.name], "bold"), "  ", status
        )
        lines.append(head)
        if method.est_requests is not None:
            lines.append(
                _indent(
                    f"{method.est_requests:,} {_plural(method.est_requests, 'request')} "
                    f"for up to {plan.items:,} · "
                    f"{_fmt_hours(method.est_hours)}"
                )
            )
        lines.append(_indent(method.summary, "" if method.usable else "dim"))
        for note in method.notes:
            lines.append(_indent(f"- {note}", "dim"))
    return Group(*lines)


def _plural(count: int, word: str) -> str:
    return word if count == 1 else f"{word}s"


def _indent(text: str, style: str = "", left: int = 2) -> Padding:
    return Padding(Text(text, style=style, overflow="fold"), (0, 0, 0, left))


def _robots(report: Report) -> Table:
    robots = report.robots
    if not robots.fetched:
        status = "not fetched"
    elif robots.found:
        status = f"found (HTTP {robots.status})"
    else:
        status = robots.note or f"HTTP {robots.status}"
    rows: list[tuple[str, RenderableType | str]] = [("robots.txt", status)]
    if robots.crawl_delay is not None:
        rows.append(("crawl-delay", f"{robots.crawl_delay:g}s"))
    if robots.request_rate:
        rows.append(("request-rate", robots.request_rate))
    for path, allowed in list(robots.paths.items())[:8]:
        rows.append((f"  {path[:60]}", _yes(allowed)))
    sitemap = report.sitemap
    if sitemap.url:
        if sitemap.kind == "urlset":
            what = f"{sitemap.url_count:,} URLs" + (
                " (truncated)" if sitemap.truncated and not sitemap.broken else ""
            )
            if sitemap.note:
                what += f" ({sitemap.note})"
        elif sitemap.kind == "sitemapindex":
            what = f"index of {sitemap.child_sitemaps:,} sitemaps"
        else:
            what = sitemap.note or (f"HTTP {sitemap.status}" if sitemap.status else "not read")
        if sitemap.newest_lastmod:
            what += f", newest lastmod {sitemap.newest_lastmod}"
        rows.append(("Sitemap", f"{what}\n{sitemap.url}"))
        child = sitemap.child
        if child is not None:
            if child.url_count is not None:
                child_text = f"{child.url_count:,} URLs"
                if child.note:
                    child_text += f" ({child.note})"
                if child.newest_lastmod:
                    child_text += f", newest lastmod {child.newest_lastmod}"
            else:
                child_text = child.note or "not read"
            rows.append(("  child", f"{child_text}\n{child.url}"))
    return _kv(rows)


def _data(report: Report) -> Table:
    rows: list[tuple[str, RenderableType | str]] = []
    s = report.structured
    if s.items:
        for item in s.items[:6]:
            fields = ", ".join(item.fields[:8]) or "-"
            rows.append((f"{item.type} x{item.count}", f"{item.source}: {fields}"))
    elif s.types:
        rows.append(("Structured", "no record types (" + ", ".join(sorted(s.types)[:6]) + ")"))
    else:
        rows.append(("Structured", "none"))
    for blob in report.embedded.blobs[:4]:
        keys = ", ".join(blob.keys[:6])
        rows.append((blob.locator, f"{blob.bytes:,} bytes" + (f": {keys}" if keys else "")))
    for candidate in report.feeds.candidates[:6]:
        status = candidate.status.replace("_", " ")
        if candidate.items_seen is not None:
            noun = "item" if candidate.items_seen == 1 else "items"
            status += f", {candidate.items_seen} {noun}"
        if candidate.total_items is not None:
            status += f" of {candidate.total_items:,}"
        style = "green" if candidate.status == "ok" else "dim"
        rows.append((candidate.kind, Text(f"{status}\n{candidate.url}", style=style)))
    if report.rendering.reasons:
        rows.append(("In the page", "; ".join(report.rendering.reasons[:3])))
    return _kv(rows)


def _list(items: list[str], style: str) -> RenderableType:
    if not items:
        return Text("none", style="dim")
    return Group(*(_hanging(f"- {item}", style) for item in items))


def _hanging(text: str, style: str) -> Text:
    """A list item whose wrapped lines start under the first word."""
    return Text(text, style=style, overflow="fold")


NARROW = 100
"""Below this many columns the report switches to a stacked layout: at 80, the usual width
of a terminal, the table left 12 characters a line for its details."""


def renderables(report: Report, width: int) -> dict[str, RenderableType]:
    """The report's sections in print order, laid out for a terminal ``width`` wide."""
    narrow = width < NARROW
    report = sanitized(report)
    if narrow:
        title = Text.assemble(("scrapeplanner", "bold"), f" · {report.site}")
    else:
        title = Text.assemble(
            ("scrapeplanner", "bold"), f" {report.tool.version}  ·  {report.input_url}"
        )
    plan_view: RenderableType = _methods_compact(report) if narrow else _methods(report)
    return {
        "summary": Panel(_summary(report), title=title, title_align="left", box=box.ROUNDED),
        "plan": Panel(
            plan_view, title="Plan (cheapest first)", title_align="left", box=box.ROUNDED
        ),
        "risks": Panel(
            Group(
                Text("Next steps", style="bold"),
                _list(report.plan.next_steps, ""),
                Text(""),
                Text("Risks", style="bold"),
                _list(report.plan.risks, "yellow"),
            ),
            box=box.ROUNDED,
        ),
        "rules": Panel(_robots(report), title="Rules", title_align="left", box=box.ROUNDED),
        "data": Panel(_data(report), title="Data found", title_align="left", box=box.ROUNDED),
        "requests": _requests_compact(report) if narrow else _requests(report),
        "answer": _answer(report),
    }


def _answer(report: Report) -> Text:
    """The verdict again as the last line: a long report leaves its end on the screen."""
    label, style = VERDICT_STYLE[report.plan.verdict]
    return Text.assemble("\n", (label, style), f"  {in_short(report)}", overflow="fold")


def _requests_compact(report: Report) -> Group:
    lines: list[RenderableType] = [Text("Requests", style="bold")]
    for index, entry in enumerate(report.requests, 1):
        status = str(entry.status) if entry.status is not None else "error"
        lines.append(
            Text.assemble((f"{index:>2} ", "dim"), (f"{status} ", ""), (entry.purpose, "dim"))
        )
        lines.append(_indent(entry.url, "dim", left=3))
    return Group(*lines)


def _requests(report: Report) -> Table:
    log = Table(box=box.SIMPLE, pad_edge=False, show_header=True, header_style="dim")
    log.add_column("#", justify="right", style="dim")
    log.add_column("Status", justify="right")
    log.add_column("Purpose", no_wrap=True)
    log.add_column("ms", justify="right", style="dim")
    log.add_column("URL", overflow="fold")
    for index, entry in enumerate(report.requests, 1):
        log.add_row(
            str(index),
            Text(str(entry.status) if entry.status is not None else (entry.error or "error")[:20]),
            Text(entry.purpose),
            str(entry.elapsed_ms),
            Text(entry.url),
        )
    return log


def render(report: Report, console: Console) -> None:
    for section in renderables(report, console.width).values():
        console.print(section)
