"""The battle visuals: assets/battle.svg (README) and proof/trend.svg (proof/README.md).

Every number comes from a committed run's ``metrics.json`` (battle.publish); nothing is
typed by hand. Light system v1: canvas #F3F8F7, white cards, reduced motion and the
``-still.svg`` twin show the final frame.
"""

from __future__ import annotations

import itertools
from typing import Any

import svgkit as k

from battle.metrics import pct
from battle.publish import day
from battle.sitelist import TIER_NAMES, TIERS

W = 1000
PAD = 40


def _ci(item: dict[str, Any]) -> str:
    ci = item.get("ci95")
    if not ci:
        return "no interval"
    return f"95% interval {ci[0] * 100:.0f} to {ci[1] * 100:.0f}%"


def _hosts(o: dict[str, Any]) -> str:
    hosts = (o.get("scope") or {}).get("listed_hosts")
    return f" on {hosts:,} hosts" if hosts else ""


def _domains(o: dict[str, Any]) -> str:
    ci = (o.get("scope") or {}).get("plan_worked_ci95_domains")
    return f"{ci[0] * 100:.0f} to {ci[1] * 100:.0f}% by domain" if ci else "no domain interval"


def _undecided(o: dict[str, Any]) -> str:
    return f"+ {o['plan_worked'].get('undecided', 0):,} undecided"


KNOWN = "Measured on the pages its rules were written from"


def battle(run: dict[str, Any]) -> k.Canvas:
    o = run["overall"]
    meta = run["meta"]
    canvas = k.Canvas(width=W, height=0, title="", desc="", duration=8.0)
    head = f"Battle: {o['sites']:,} pages{_hosts(o)}"
    canvas.add(
        canvas.text(PAD, 82, head, size=44, weight=800, fill=k.HEAD, bg=k.CANVAS, heading=True)
    )
    sub = (
        f"{meta['rescore_of']} re-scored · readings of {day(meta['finished_at'])}"
        if meta.get("rescore_of")
        else f"Run {meta['run']} · {day(meta['finished_at'])} · weekly"
    )
    canvas.add(canvas.text(PAD, 130, sub, size=30, fill=k.MUTED, bg=k.CANVAS))
    for content, size, weight in ((head, 44, 800), (sub, 30, 500)):
        assert k.measure(content, size, weight=weight) <= W - 2 * PAD, content

    # two headline cards
    cards = [
        (
            "Plan worked",
            pct(o["plan_worked"]["rate"]),
            (_ci(o["plan_worked"]), _domains(o)),
            k.GOOD,
        ),
        (
            "Wrong claims",
            f"{o['wrong_claims']['k']} of {o['wrong_claims']['n']}",
            (_ci(o["wrong_claims"]), _undecided(o)),
            k.CHANGE,
        ),
    ]
    card_w, card_h, top = (W - 2 * PAD - 24) / 2, 250, 170
    for i, (label, value, notes, mark) in enumerate(cards):
        x = PAD + i * (card_w + 24)
        cls = canvas.appear(0.3 + i * 0.5)
        canvas.group(
            [
                canvas.card(x, top, card_w, card_h),
                f'<rect x="{x}" y="{top}" width="10" height="{card_h}" rx="5" fill="{mark}"/>',
                canvas.text(x + 34, top + 56, label, size=30, weight=700, fill=k.MUTED),
                canvas.text(
                    x + 34, top + 130, value, size=64, weight=800, fill=k.HEAD, heading=True
                ),
                *(
                    canvas.text(x + 34, top + 180 + j * 42, note, size=30, weight=500, fill=k.BODY)
                    for j, note in enumerate(notes)
                ),
            ],
            cls,
        )
        for note in notes:
            assert k.measure(note, 30) <= card_w - 50, note
    # per-tier bars
    y0 = top + card_h + 40
    row_h = 92
    box_h = 70 + len(TIERS) * row_h
    canvas.add(canvas.card(PAD, y0, W - 2 * PAD, box_h))
    canvas.add(
        canvas.text(
            PAD + 30,
            y0 + 54,
            "Plan worked, per tier",
            size=36,
            weight=800,
            fill=k.HEAD,
            heading=True,
        )
    )
    bar_x, bar_w = PAD + 30, W - 2 * PAD - 60
    for i, t in enumerate(TIERS):
        m = run["tiers"][str(t)]
        r = m["plan_worked"]["rate"] or 0.0
        y = y0 + 70 + i * row_h
        label = f"{t}. {TIER_NAMES[t]}"
        value = f"{pct(m['plan_worked']['rate'])} of {m['plan_worked']['n']}"
        canvas.add(canvas.text(bar_x, y + 36, label, size=30, weight=700, fill=k.HEAD))
        canvas.add(
            canvas.text(
                bar_x + bar_w, y + 36, value, size=30, weight=700, fill=k.ACCENT, anchor="end"
            )
        )
        assert k.measure(label, 30, weight=700) + k.measure(value, 30, weight=700) + 20 <= bar_w
        canvas.add(
            f'<rect x="{bar_x}" y="{y + 52}" width="{bar_w}" height="16" rx="8" fill="{k.BORDER}"/>'
        )
        start = 1.4 + i * 0.45
        grow = canvas.anim(
            [
                (0, "transform:scaleX(0)"),
                (start, "transform:scaleX(0)"),
                (start + 0.8, "transform:scaleX(1)"),
            ],
            easing="ease-out",
        )
        width = max(16.0, bar_w * r)
        canvas.add(
            f'<rect class="{grow}" style="transform-origin:{bar_x}px {y + 60}px;'
            f'transform-box:view-box" x="{bar_x}" y="{y + 52}" width="{width:.1f}" height="16" '
            f'rx="8" fill="{k.GOOD}"/>'
        )
    foot_y = y0 + box_h + 52
    req = o["requests"]
    foot = (
        f"{o['reached']:,} pages reached, {req['total']:,} stored requests, none new"
        if meta.get("rescore_of")
        else f"{o['reached']:,} pages reached, {req['total']:,} requests, 2 s apart per host"
    )
    lines = [foot]
    if loads := req.get("browser_subrequests"):  # audit P-32: the browser's own are not hidden
        lines.append(f"The check's browser loads made {loads:,} more of their own")
    lines.append(KNOWN)
    for i, line in enumerate(lines):
        assert k.measure(line, 30) <= W - 2 * PAD, line
        canvas.add(canvas.text(PAD, foot_y + 46 * i, line, size=30, fill=k.MUTED, bg=k.CANVAS))
    canvas.height = int(foot_y + 46 * len(lines) - 6)
    name = (
        f"Re-scored stored run {meta['run']} (the readings of {meta['rescore_of']},"
        f" {day(meta['finished_at'])}, judged again without a new request)"
        if meta.get("rescore_of")
        else f"Battle run {meta['run']}, {day(meta['finished_at'])}"
    )
    canvas.title = (
        f"scrapeplanner re-scored stored run {meta['run']}"
        if meta.get("rescore_of")
        else f"scrapeplanner battle run {meta['run']}"
    )
    canvas.desc = (
        f"{name}: on {o['plan_worked']['n']} judged pages{_hosts(o)} listed, the recommended"
        f" method returned records with one shown in the browser on"
        f" {pct(o['plan_worked']['rate'])} ({_ci(o['plan_worked'])}, {_domains(o)});"
        f" {o['wrong_claims']['k']} wrong claims and {o['plan_worked'].get('undecided', 0)}"
        f" undecided cases, counted as not worked. {KNOWN}. Plan worked per tier: "
        + "; ".join(
            f"{TIER_NAMES[t]} {pct(run['tiers'][str(t)]['plan_worked']['rate'])}" for t in TIERS
        )
        + "."
    )
    return canvas


def trend(runs: list[dict[str, Any]]) -> k.Canvas:
    shown = runs[-8:]
    canvas = k.Canvas(width=W, height=640, title="", desc="", duration=8.0)
    canvas.add(
        canvas.text(
            PAD,
            82,
            "Plan worked, run by run",
            size=44,
            weight=800,
            fill=k.HEAD,
            bg=k.CANVAS,
            heading=True,
        )
    )
    canvas.add(
        canvas.text(
            PAD,
            130,
            "Published battle runs, with 95% intervals",
            size=30,
            fill=k.MUTED,
            bg=k.CANVAS,
        )
    )
    left, right, top, bottom = PAD + 110, W - PAD - 40, 200, 520
    canvas.add(canvas.card(PAD, 160, W - 2 * PAD, 420))
    for frac in (0.0, 0.5, 1.0):
        y = bottom - frac * (bottom - top)
        canvas.add(f'<path d="M{left} {y:.1f}H{right}" stroke="{k.BORDER}" stroke-width="2"/>')
        canvas.add(
            canvas.text(
                left - 16, y + 10, f"{frac * 100:.0f}%", size=30, fill=k.MUTED, anchor="end"
            )
        )
    n = len(shown)
    step = (right - left) / max(1, n)
    points = []
    for i, r in enumerate(shown):
        pw = r["overall"]["plan_worked"]
        rate = pw["rate"] or 0.0
        x = left + step * (i + 0.5)
        y = bottom - rate * (bottom - top)
        points.append((x, y))
        cls = canvas.appear(0.6 + i * (3.0 / max(1, n)))
        parts = []
        if pw.get("ci95"):
            lo, hi = pw["ci95"]
            y_lo, y_hi = bottom - lo * (bottom - top), bottom - hi * (bottom - top)
            parts.append(
                f'<path d="M{x:.1f} {y_lo:.1f}V{y_hi:.1f}" stroke="{k.GOOD}" '
                f'stroke-width="6" stroke-linecap="round" opacity="0.35"/>'
            )
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="{k.GOOD}"/>')
        parts.append(
            canvas.text(x, y - 26, pct(rate), size=30, weight=700, fill=k.HEAD, anchor="middle")
        )
        label = day(r["meta"]["finished_at"]).rsplit(" ", 1)[0]
        parts.append(canvas.text(x, bottom + 46, label, size=30, fill=k.MUTED, anchor="middle"))
        canvas.group(parts, cls)
    if len(points) > 1:
        d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points)
        length = sum(
            ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in itertools.pairwise(points)
        )
        draw = canvas.anim(
            [
                (0, f"stroke-dashoffset:{length:.0f}"),
                (0.6, f"stroke-dashoffset:{length:.0f}"),
                (3.8, "stroke-dashoffset:0"),
            ]
        )
        canvas.body.insert(
            len(canvas.body) - n,
            (
                f'<path class="{draw}" d="{d}" fill="none" stroke="{k.ACCENT}" stroke-width="4" '
                f'stroke-dasharray="{length:.0f}"/>'
            ),
        )
    canvas.title = "scrapeplanner battle: plan worked, run by run"
    canvas.desc = (
        "Plan worked per published battle run: "
        + "; ".join(f"{r['meta']['run']} {pct(r['overall']['plan_worked']['rate'])}" for r in shown)
        + "."
    )
    return canvas


def social(run: dict[str, Any]) -> k.Canvas:
    o = run["overall"]
    canvas = k.Canvas(width=1280, height=640, title="scrapeplanner", desc="")
    canvas.add(
        canvas.text(
            80, 150, "scrapeplanner", size=96, weight=800, fill=k.HEAD, bg=k.CANVAS, heading=True
        )
    )
    for i, line in enumerate(
        (
            "Point it at a URL: the cheapest polite way to collect the",
            f"data. Checked weekly on {o['sites']:,} pages{_hosts(o)}.",
        )
    ):
        canvas.add(
            canvas.text(80, 228 + i * 54, line, size=38, weight=500, fill=k.BODY, bg=k.CANVAS)
        )
        assert k.measure(line, 38) <= 1280 - 160, line
    cards = [
        ("Plan worked", pct(o["plan_worked"]["rate"]), _ci(o["plan_worked"]), k.GOOD),
        (
            "Wrong claims",
            f"{o['wrong_claims']['k']} of {o['wrong_claims']['n']}",
            _undecided(o),
            k.CHANGE,
        ),
    ]
    for i, (label, value, ci, mark) in enumerate(cards):
        x = 80 + i * 568
        canvas.add(canvas.card(x, 360, 552, 200))
        canvas.add(f'<rect x="{x}" y="360" width="10" height="200" rx="5" fill="{mark}"/>')
        canvas.add(canvas.text(x + 34, 412, label, size=30, weight=700, fill=k.MUTED))
        canvas.add(canvas.text(x + 34, 482, value, size=56, weight=800, fill=k.HEAD, heading=True))
        canvas.add(canvas.text(x + 34, 532, ci, size=30, weight=500, fill=k.BODY))
        assert k.measure(ci, 30) <= 552 - 54, ci
    note = f"Run {run['meta']['run']} · rules written from these pages"
    canvas.add(canvas.text(80, 610, note, size=30, fill=k.MUTED, bg=k.CANVAS))
    assert k.measure(note, 30) <= 1280 - 160, note
    canvas.desc = (
        f"scrapeplanner, checked on {o['sites']:,} pages{_hosts(o)}: plan worked "
        f"{pct(o['plan_worked']['rate'])} ({_ci(o['plan_worked'])}),"
        f" {o['wrong_claims']['k']} wrong claims and {o['plan_worked'].get('undecided', 0)}"
        f" undecided (run {run['meta']['run']}). {KNOWN}."
    )
    return canvas
