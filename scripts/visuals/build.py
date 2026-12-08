#!/usr/bin/env python3
"""Build the README visuals from committed live runs (light system v1, docs/decisions.md D-019).

Usage::

    uv run --group visual python scripts/visuals/build.py           # write the SVGs
    uv run --group visual python scripts/visuals/build.py --check   # fail if they are stale

* ``assets/hero.svg`` and ``assets/hero-still.svg``: a recorded run on a scraping practice
  site (run ``HERO_RUN``); every terminal line is produced by the real report renderer
  (``scrapeplanner.output.terminal``) from the committed ``report.json``.
* ``assets/ladder.svg`` and ``assets/ladder-still.svg``: the method ladder with the best
  method per site of the 30-site results run (``RESULTS_RUN``).
* ``assets/src/social-preview.svg`` and ``assets/src/linkedin-demo.svg``: rendered to
  ``assets/social-preview.png`` and ``media/linkedin-demo.mp4`` by ``media.py``.

Every count comes from those runs' files. Nothing is typed in by hand.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import svgkit as k
from rich.segment import Segment

from scrapeplanner.models import MethodPlan, Report
from scrapeplanner.output.terminal import renderables

ROOT = k.ROOT
HERO_RUN = "009-practice"
HERO_SITE = "webscraper-io-static"
RESULTS_RUN = "008-sites"
ASSETS = ROOT / "assets"
W = 1000
PAD = 40


def load_report(site: str, run: str = HERO_RUN) -> Report:
    path = ROOT / "checks" / "results" / run / site / "report.json"
    return Report.model_validate_json(path.read_text(encoding="utf-8"))


def results_rows(run: str = RESULTS_RUN) -> list[Report]:
    summary = json.loads((ROOT / "checks" / "results" / run / "summary.json").read_text("utf-8"))
    reports = []
    for row in summary["rows"]:
        path = ROOT / "checks" / "results" / run / row["name"] / "report.json"
        if path.exists():
            reports.append(Report.model_validate_json(path.read_text(encoding="utf-8")))
    return reports


def day(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"


def _plain(line: list[Segment]) -> str:
    return "".join(seg.text for seg in line)


def _trim(lines: list[list[Segment]]) -> list[list[Segment]]:
    """Without trailing blank lines (the gap between panels is drawn once)."""
    while lines and not _plain(lines[-1]).strip():
        lines = lines[:-1]
    return lines


def method_estimates(report: Report) -> tuple[str, int, int]:
    """(label of the recommended method, its requests for N items, HTML's requests)."""
    by_name: dict[str, MethodPlan] = {m.name: m for m in report.plan.methods}
    assert report.plan.recommended is not None
    rec = by_name[report.plan.recommended]
    html = by_name["html"]
    assert rec.est_requests is not None
    assert html.est_requests is not None
    labels = {"feed_api": "Feed / API", "structured_data": "Structured data"}
    labels |= {"embedded_json": "Embedded JSON", "html": "HTML", "browser": "Browser"}
    return labels[rec.name], rec.est_requests, html.est_requests


def hero_caption(report: Report) -> str:
    label, rec, html = method_estimates(report)
    return f"{label}: {rec:,} requests for {report.plan.items:,} records, not {html:,}"


# -- the terminal scene: command typed, summary panel, then the plan -----------------------


def terminal_scene(
    report: Report,
    *,
    width: int,
    term: k.Term,
    visible: int,
    heading_size: int,
    text_size: int,
    height: int | None = None,
) -> k.Canvas:
    """A heading, then a terminal card that types the command and prints the summary panel
    and the plan panel, scrolling like a real terminal; the last frame shows the plan with
    the recommended method highlighted, and a caption with the request estimate."""
    sections = renderables(report, term.columns)
    command = f"scrapeplanner {report.input_url}"
    summary = _trim(k.rich_lines(sections["summary"], term.columns))
    plan = _trim(k.rich_lines(sections["plan"], term.columns))
    cmd_rows = -(-(2 + len(command)) // term.columns)  # a long command wraps, as in a terminal
    lines: list[list[Segment]] = [*([[]] * cmd_rows), [], *summary, [], *plan]
    when = day(report.started_at)

    canvas = k.Canvas(width=width, height=0, title="", desc="", duration=10.0, term=term)
    head = f"A real run on {report.site}"
    sub = f"Scraping practice site · {when} · run {HERO_RUN}"
    canvas.add(
        canvas.text(
            PAD,
            PAD + heading_size,
            head,
            size=heading_size,
            weight=800,
            fill=k.HEAD,
            bg=k.CANVAS,
            heading=True,
        )
    )
    canvas.add(
        canvas.text(
            PAD,
            PAD + heading_size + text_size * 1.6,
            sub,
            size=text_size,
            fill=k.MUTED,
            bg=k.CANVAS,
        )
    )
    for content, size, weight in ((head, heading_size, 800), (sub, text_size, 500)):
        assert k.measure(content, size, weight=weight) <= width - 2 * PAD, content

    win_x, win_y = 20, round(PAD + heading_size + text_size * 2.4)
    win_w = width - 2 * win_x
    bar = 76
    # Whole-pixel positions: text in an animated (composited) layer is snapped to the pixel
    # grid, static text is not, so fractional positions would render differently.
    text_x = round(win_x + (win_w - term.columns * term.char) / 2)
    first = round(win_y + bar + term.size * 1.55)
    win_h = round(bar + term.size * 0.55 + visible * term.line + term.size * 0.6)
    caption = hero_caption(report)
    cap_y = win_y + win_h + text_size * 1.7
    canvas.height = height or int(cap_y + text_size * 1.3)
    assert cap_y + text_size * 0.6 <= canvas.height, "the caption must fit"
    assert k.measure(caption, text_size, weight=700) <= width - 2 * PAD, caption

    # Window chrome: card, three dots, title, divider.
    canvas.add(canvas.card(win_x, win_y, win_w, win_h))
    for i in range(3):
        canvas.add(
            f'<circle cx="{win_x + 36 + i * 30}" cy="{win_y + 38}" r="9" fill="{k.BORDER}"/>'
        )
    canvas.add(
        canvas.text(
            win_x + win_w / 2,
            win_y + 49,
            "scrapeplanner · recorded run",
            size=text_size,
            weight=700,
            fill=k.MUTED,
            anchor="middle",
        )
    )
    canvas.add(
        f'<path d="M{win_x} {win_y + bar}H{win_x + win_w}" stroke="{k.BORDER}" stroke-width="2"/>'
    )

    # Timeline (seconds). Everything settles at least 2 s before the loop restarts.
    t_type, per_char = 0.3, min(0.03, 1.8 / len(command))
    t_typed = t_type + len(command) * per_char
    times = [0.0] * cmd_rows + [t_typed + 0.2]
    t = t_typed + 0.3
    for _ in summary:
        times.append(t)
        t += 0.1
    t += 0.3
    times.append(t)  # blank line before the plan
    # The plan prints in the time left before the scroll back, the highlight and the hold.
    plan_step = min(0.09, (canvas.duration - k.HOLD - 1.6 - t) / len(plan))
    for _ in plan:
        times.append(t)
        t += plan_step
    # Scrolling: once more lines are printed than fit, the content moves up. When all is
    # printed, the view scrolls back to the top of the plan and the recommended method is
    # highlighted.
    max_shift = max(0, len(lines) - visible) * term.line
    plan_top = cmd_rows + 1 + len(summary) + 1
    final_shift = min(max_shift, plan_top * term.line)
    t_back = t + 0.3
    t_highlight = t_back + (0.7 if final_shift < max_shift else 0.0)
    frames = []
    for i, at in enumerate(times):
        shift = max(0, i + 1 - visible) * term.line
        frames.append((at, f"transform:translateY(-{shift:.1f}px)"))
    if final_shift < max_shift:
        frames.append((t_back, f"transform:translateY(-{max_shift:.1f}px)"))
        frames.append((t_back + 0.6, f"transform:translateY(-{final_shift:.1f}px)"))
    else:
        frames.append((t_back, f"transform:translateY(-{final_shift:.1f}px)"))
    scroll = canvas.anim(frames, easing="step-end")

    clip_top = win_y + bar + 3
    clip_h = (first - clip_top) + (visible - 1) * term.line + term.size * 0.4
    canvas.add(
        f'<clipPath id="view"><rect x="{win_x}" y="{clip_top}" width="{win_w}" '
        f'height="{clip_h:.1f}"/></clipPath>'
    )
    canvas.add(f'<g clip-path="url(#view)"><g class="{scroll}">')

    def cell(index: int) -> tuple[float, float]:
        """Offset (x, y) of character cell ``index`` of the prompt line, wrapping."""
        return (index % term.columns) * term.char, (index // term.columns) * term.line

    # Line 0: the prompt and the typed command.
    canvas.used[(k.MONO, 600)] = canvas.used.get((k.MONO, 600), "") + "$"
    canvas.used[(k.MONO, 400)] = canvas.used.get((k.MONO, 400), "") + command
    chars = []
    for i, ch in enumerate(command):
        cls = canvas.appear(t_type + i * per_char, fade=0.01)
        dx, dy = cell(2 + i)
        chars.append(
            f'<tspan class="{cls}" x="{text_x + dx:.1f}" y="{first + dy:.1f}">{k.esc(ch)}</tspan>'
        )
    canvas.add(
        f'<text class="m" y="{first:.1f}" font-size="{term.size}" fill="{k.HEAD}" '
        f'data-bg="{k.CARD}" xml:space="preserve"><tspan x="{text_x:.1f}" fill="{k.ACCENT}" '
        f'font-weight="600">$</tspan><tspan fill="{k.HEAD}">{"".join(chars)}</tspan></text>'
    )

    def move(index: int) -> str:
        dx, dy = cell(index)
        dx0, _ = cell(2)
        return f"transform:translate({dx - dx0:.1f}px,{dy:.1f}px)"

    end = move(2 + len(command))
    cursor_frames = [(0.0, f"opacity:1;{move(2)}")]
    for i in range(len(command) + 1):
        cursor_frames.append((t_type + i * per_char, f"opacity:1;{move(2 + i)}"))
    cursor_frames.append((t_typed + 0.3, f"opacity:0;{end}"))
    cursor = canvas.anim(cursor_frames, easing="step-end")
    canvas.add(
        f'<rect class="{cursor}" x="{text_x + 2 * term.char:.1f}" '
        f'y="{first - term.size * 0.86:.1f}" width="{term.char * 0.9:.1f}" '
        f'height="{term.size * 1.12:.1f}" fill="{k.ACCENT}"/>'
    )

    # The report, line by line; the recommended method is highlighted last.
    rec_index = next((i for i, line in enumerate(lines) if "recommended" in _plain(line)), None)
    for i, line in enumerate(lines[cmd_rows + 1 :], start=cmd_rows + 1):
        y = first + i * term.line
        tinted: tuple[str, ...] = ()
        if i == rec_index:
            hl = canvas.appear(t_highlight, fade=0.4)
            # Inside the panel's borders, so the border characters stay on white.
            canvas.add(
                f'<rect class="{hl}" x="{text_x + term.char * 0.5:.1f}" '
                f'y="{y - term.size * 1.02:.1f}" width="{(term.columns - 1) * term.char:.1f}" '
                f'height="{term.line:.1f}" rx="8" fill="{k.GOOD_TINT}" stroke="{k.GOOD}" '
                f'stroke-width="2"/>'
            )
            tinted = (k.GOOD_TINT,)
        if line:
            cls = canvas.appear(times[i], fade=0.15)
            canvas.add(canvas.term_line(line, text_x, y, also_on=tinted, cls=cls))
    canvas.add("</g></g>")

    cap = canvas.appear(t_highlight, fade=0.4)
    canvas.group(
        [canvas.text(PAD, cap_y, caption, size=text_size, weight=700, fill=k.HEAD, bg=k.CANVAS)],
        cap,
    )
    assert t_highlight + 0.4 <= canvas.duration - k.HOLD, "the last frame must hold 2 s"

    label, rec, html = method_estimates(report)
    canvas.title = f"scrapeplanner on {report.site}: a recorded run"
    canvas.desc = (
        f"Recorded run {HERO_RUN} on the scraping practice site {report.site}, {when}. A "
        f"terminal types '{command}'; the report says verdict GOOD FIT, best method "
        f"{label}, platform {report.platform.name}, {report.requests_used} of "
        f"{report.max_requests} requests used. The plan lists five methods cheapest first and "
        f"highlights {label}: about {rec:,} requests for {report.plan.items:,} records, "
        f"against {html:,} for HTML parsing."
    )
    return canvas


def hero(report: Report) -> k.Canvas:
    return terminal_scene(
        report, width=W, term=k.Term(30, 50), visible=17, heading_size=40, text_size=30
    )


def video_scene(report: Report) -> k.Canvas:
    """1080 x 1080 with 40 px terminal text, for media/linkedin-demo.mp4."""
    return terminal_scene(
        report,
        width=1080,
        term=k.Term(40, 40),
        visible=12,
        heading_size=52,
        text_size=32,
        height=1080,
    )


# -- method ladder ----------------------------------------------------------------------

RUNGS = [
    (
        "feed_api",
        "Feed / API",
        "products.json, job-board APIs, RSS",
        ["shopify", "woocommerce", "wordpress", "rss"],
    ),
    ("structured_data", "Structured data", "JSON-LD and microdata", ["json"]),
    ("embedded_json", "Embedded JSON", "__NEXT_DATA__, Nuxt state", ["nextdotjs", "nuxt"]),
    ("html", "HTML", "CSS selectors on the raw page", ["html5", "python"]),
    ("browser", "Browser", "headless, last resort", ["googlechrome"]),
]


def method_counts(reports: list[Report]) -> tuple[Counter[str], int]:
    counts: Counter[str] = Counter(r.plan.recommended for r in reports if r.plan.recommended)
    not_fit = sum(1 for r in reports if r.plan.verdict == "not_a_fit")
    return counts, not_fit


def ladder(reports: list[Report]) -> k.Canvas:
    counts, not_fit = method_counts(reports)
    total = len(reports)
    when = day(reports[0].started_at)
    row_h, gap, top = 150, 22, 168
    canvas = k.Canvas(width=W, height=0, title="", desc="", duration=8.0)
    heading = "Cheapest method first"
    canvas.add(
        canvas.text(PAD, 82, heading, size=44, weight=800, fill=k.HEAD, bg=k.CANVAS, heading=True)
    )
    canvas.add(
        canvas.text(
            PAD,
            130,
            "The first rung that works and reaches every record wins.",
            size=30,
            fill=k.BODY,
            bg=k.CANVAS,
        )
    )
    for i, (key, label, sub, icons) in enumerate(RUNGS):
        y = top + i * (row_h + gap)
        t = 0.4 + i * 0.7
        canvas.add(canvas.card(PAD, y, W - 2 * PAD, row_h))
        lit = canvas.anim(
            [
                (0, "opacity:0"),
                (t, "opacity:0"),
                (t + 0.2, "opacity:1"),
                (t + 0.9, "opacity:1"),
                (t + 1.2, "opacity:0"),
            ]
        )
        canvas.add(
            f'<rect class="{lit}" x="{PAD}" y="{y}" width="{W - 2 * PAD}" height="{row_h}" '
            f'rx="{k.RADIUS}" fill="none" stroke="{k.ACCENT}" stroke-width="4"/>'
        )
        cx, cy = PAD + 62, y + row_h / 2
        canvas.add(
            f'<circle cx="{cx}" cy="{cy}" r="32" fill="{k.GOOD_TINT}" stroke="{k.GOOD}" '
            f'stroke-width="3"/>'
        )
        canvas.add(
            canvas.text(
                cx,
                cy + 11,
                str(i + 1),
                size=32,
                weight=600,
                fill=k.ACCENT,
                bg=k.GOOD_TINT,
                mono=True,
                anchor="middle",
            )
        )
        n = counts.get(key, 0)
        stat = f"best on {n} of {total}"
        canvas.add(
            canvas.text(PAD + 128, y + 62, label, size=36, weight=800, fill=k.HEAD, heading=True)
        )
        canvas.add(canvas.text(PAD + 128, y + 112, sub, size=30, fill=k.BODY))
        stat_cls = canvas.appear(4.4 + i * 0.25)
        canvas.group(
            [
                canvas.text(
                    W - PAD - 28,
                    y + 62,
                    stat,
                    size=30,
                    weight=700,
                    fill=k.ACCENT if n else k.MUTED,
                    anchor="end",
                )
            ],
            stat_cls,
        )
        icon_size, step = 36, 48
        right = W - PAD - 28
        sub_end = PAD + 128 + k.measure(sub, 30)
        icons_start = right - len(icons) * step + (step - icon_size)
        assert sub_end + 16 <= icons_start, (sub, sub_end, icons_start)
        label_end = PAD + 128 + k.measure(label, 36, weight=800)
        assert label_end + 24 <= right - k.measure(stat, 30, weight=700), label
        for j, name in enumerate(icons):
            x = right - (len(icons) - j) * step + (step - icon_size)
            canvas.add(k.icon(name, x, y + 84, icon_size, k.MUTED))
    foot_y = top + len(RUNGS) * (row_h + gap)
    foot = f"{not_fit} of {total} sites not a fit: blocked, challenged or disallowed"
    canvas.add(canvas.card(PAD, foot_y, W - 2 * PAD, 96))
    canvas.add(f'<rect x="{PAD}" y="{foot_y}" width="10" height="96" rx="5" fill="{k.CHANGE}"/>')
    canvas.add(canvas.text(PAD + 36, foot_y + 59, foot, size=30, weight=700, fill=k.HEAD))
    assert PAD + 36 + k.measure(foot, 30, weight=700) <= W - PAD - 20, foot
    source = f"Best method per site: run {RESULTS_RUN}, {total} public sites, {when}"
    canvas.add(canvas.text(PAD, foot_y + 156, source, size=30, fill=k.MUTED, bg=k.CANVAS))
    assert PAD + k.measure(source, 30) <= W - PAD, source
    canvas.height = foot_y + 196
    canvas.title = "How scrapeplanner decides: the method ladder"
    canvas.desc = (
        "Five methods from cheapest to most expensive: feed or API, structured data, "
        "embedded JSON, HTML, headless browser. The first one that works and reaches every "
        f"record is recommended. Best method per site in run {RESULTS_RUN} ({total} public "
        f"sites, {when}): "
        + ", ".join(f"{label} {counts.get(key, 0)}" for key, label, _, _ in RUNGS)
        + f"; {not_fit} of {total} sites were not a fit."
    )
    return canvas


# -- social preview (rendered to PNG by media.py) ---------------------------------------


def social(report: Report, reports: list[Report]) -> k.Canvas:
    total = len(reports)
    good = sum(1 for r in reports if r.plan.verdict == "good")
    _, rec, html = method_estimates(report)
    canvas = k.Canvas(width=1280, height=640, title="scrapeplanner", desc="")
    canvas.add(
        canvas.text(
            80, 168, "scrapeplanner", size=96, weight=800, fill=k.HEAD, bg=k.CANVAS, heading=True
        )
    )
    for i, line in enumerate(
        ("Point it at a URL. It tells you the cheapest", "polite way to collect the data.")
    ):
        canvas.add(
            canvas.text(80, 252 + i * 56, line, size=40, weight=500, fill=k.BODY, bg=k.CANVAS)
        )
    cards = [
        (
            f"{report.site}, {day(report.started_at)}",
            f"{rec:,} requests for {report.plan.items:,}, not {html:,}",
        ),
        (
            f"{total} public sites, {day(reports[0].started_at)}",
            f"{good} good fit, {max(r.requests_used for r in reports)} requests at most",
        ),
    ]
    for i, (line1, line2) in enumerate(cards):
        x = 80 + i * 568
        canvas.add(canvas.card(x, 400, 552, 150))
        canvas.add(f'<rect x="{x}" y="400" width="10" height="150" rx="5" fill="{k.GOOD}"/>')
        canvas.add(canvas.text(x + 34, 460, line1, size=30, weight=700, fill=k.HEAD))
        canvas.add(canvas.text(x + 34, 510, line2, size=30, weight=500, fill=k.BODY))
        for content, weight in ((line1, 700), (line2, 500)):
            assert k.measure(content, 30, weight=weight) <= 552 - 54, content
    canvas.desc = (
        "scrapeplanner: point it at a URL and it tells you the cheapest polite way to collect "
        "the data."
    )
    return canvas


# -- main -------------------------------------------------------------------------------


def build() -> dict[Path, str]:
    report = load_report(HERO_SITE)
    reports = results_rows()
    out: dict[Path, str] = {}
    for name, canvas in (("hero", hero(report)), ("ladder", ladder(reports))):
        out[ASSETS / f"{name}.svg"] = canvas.render(animated=True)
        out[ASSETS / f"{name}-still.svg"] = canvas.render(animated=False)
    out[ASSETS / "src" / "linkedin-demo.svg"] = video_scene(report).render(animated=True)
    out[ASSETS / "src" / "social-preview.svg"] = social(report, reports).render(animated=False)
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the SVGs are stale")
    args = parser.parse_args(argv)
    stale = []
    for path, text in build().items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(str(path.relative_to(ROOT)))
            continue
        path.write_text(text, encoding="utf-8")
        print(f"{path.relative_to(ROOT)}  {len(text.encode('utf-8')) / 1024:.0f} KB")
    if stale:
        print("stale: " + ", ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
