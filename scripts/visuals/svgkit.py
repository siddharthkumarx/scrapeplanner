"""Shared pieces for the README visuals: palette, embedded fonts, text, terminal lines, motion.

Light system v1 (docs/decisions.md D-019, docs/maintainers.md "Canvas rule"):

* the first element is a full-size rect in the canvas colour #F3F8F7: never white, never
  dark, never transparent;
* cards #FFFFFF with border #E2EAE8 and radius 14; headings #0B1416, body #3D4B49, muted
  #5F716E, accent #0B7468; good #0E8A7D and change #D98E14 only for marks and tints;
* 1000-px-wide viewBox; headings at least 36 px, every other text at least 30 px; every text
  carries ``data-bg`` (the colour behind it), and contrast is checked to be 4.5:1 or more;
* no external fonts or scripts: Plus Jakarta Sans and IBM Plex Mono are subset and embedded
  as base64 WOFF2;
* CSS animation only, one loop of 6 to 10 s whose last frame is held at least 2 s. The
  default style of every element IS the final frame; the animation lives in
  ``@media (prefers-reduced-motion: no-preference)``, so reduced motion and the
  ``-still.svg`` twin both show the final frame.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont
from rich.console import Console, RenderableType
from rich.segment import Segment

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "assets" / "src" / "fonts"
ICONS = ROOT / "assets" / "src" / "icons"

CANVAS = "#F3F8F7"
CARD = "#FFFFFF"
BORDER = "#E2EAE8"
HEAD = "#0B1416"
BODY = "#3D4B49"
MUTED = "#5F716E"
ACCENT = "#0B7468"
GOOD = "#0E8A7D"
CHANGE = "#D98E14"
# Tints for highlighted rows and badges (text on them stays HEAD, BODY or ACCENT).
GOOD_TINT = "#E3F3F0"
CHANGE_TINT = "#FBEFD9"
RADIUS = 14

SANS = "Plus Jakarta Sans"
MONO = "IBM Plex Mono"
FONT_FILES = {
    (SANS, 500): "plus-jakarta-sans-latin-500-normal.woff2",
    (SANS, 700): "plus-jakarta-sans-latin-700-normal.woff2",
    (SANS, 800): "plus-jakarta-sans-latin-800-normal.woff2",
    (MONO, 400): "IBMPlexMono-Regular.ttf",
    (MONO, 600): "IBMPlexMono-SemiBold.ttf",
}
MIN_TEXT = 30
MIN_HEADING = 36
LOOP_MIN, LOOP_MAX, HOLD = 6.0, 10.0, 2.0

_BOX = set("╭╮╰╯─│┌┐└┘├┤┬┴┼━┃")


def esc(text: str) -> str:
    return escape(text, {'"': "&quot;"})


def _luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = out
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: str, bg: str) -> float:
    """WCAG contrast ratio of two #RRGGBB colours."""
    a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _check_contrast(content: str, fill: str, *backgrounds: str) -> None:
    for bg in backgrounds:
        ratio = contrast(fill, bg)
        if ratio < 4.5:
            raise ValueError(f"text {content!r}: contrast {ratio:.2f} < 4.5 ({fill} on {bg})")


@dataclass(frozen=True)
class Term:
    """Terminal text metrics. IBM Plex Mono's advance width is 600/1000 em."""

    size: int = 30
    columns: int = 50

    @property
    def line(self) -> float:
        return self.size * 1.4

    @property
    def char(self) -> float:
        return self.size * 0.6


@cache
def _subset_woff2(path: Path, text: str) -> bytes:
    font = TTFont(path, recalcTimestamp=False)  # byte-stable output across runs
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["kern", "liga"]
    options.hinting = False
    options.name_IDs = [0, 1, 2]  # copyright, family, subfamily
    options.notdef_outline = True
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=text + " ")
    subsetter.subset(font)
    out = io.BytesIO()
    font.flavor = "woff2"
    font.save(out)
    return out.getvalue()


def font_css(used: dict[tuple[str, int], str]) -> str:
    """@font-face rules holding only the glyphs each family and weight uses."""
    rules = []
    for (family, weight), text in sorted(used.items()):
        if not text:
            continue
        data = _subset_woff2(FONTS / FONT_FILES[(family, weight)], "".join(sorted(set(text))))
        b64 = base64.b64encode(data).decode("ascii")
        rules.append(
            f"@font-face{{font-family:'{family}';font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{b64}) format('woff2');}}"
        )
    return "".join(rules)


def icon(name: str, x: float, y: float, size: float, fill: str) -> str:
    """A Simple Icons glyph (24 x 24 path) placed at (x, y) and scaled to ``size``."""
    svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    start = svg.index(' d="') + 4
    path = svg[start : svg.index('"', start)]
    return (
        f'<path transform="translate({x:g} {y:g}) scale({size / 24:.4f})" fill="{fill}" '
        f'd="{path}"/>'
    )


@dataclass
class Canvas:
    """Collects SVG elements, the glyphs each font needs, and per-element animations."""

    width: int
    height: int
    title: str
    desc: str
    duration: float = 8.0
    term: Term = field(default_factory=Term)
    body: list[str] = field(default_factory=list)
    used: dict[tuple[str, int], str] = field(default_factory=dict)
    keyframes: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    statics: list[str] = field(default_factory=list)  # default (= final-frame) styles
    _n: int = 0

    # --- motion ----------------------------------------------------------------------
    def anim(self, frames: list[tuple[float, str]], easing: str = "linear") -> str:
        """A class whose animation passes through ``frames`` (time in s, CSS declarations).

        The last frame is the element's default (final) style; it must be reached at least
        ``HOLD`` seconds before the loop ends and is held to the end.
        """
        if not LOOP_MIN <= self.duration <= LOOP_MAX:
            raise ValueError(f"loop of {self.duration} s is outside {LOOP_MIN}-{LOOP_MAX} s")
        if frames[-1][0] > self.duration - HOLD + 1e-9:
            raise ValueError(f"last change at {frames[-1][0]} s leaves less than {HOLD} s hold")
        self._n += 1
        name = f"a{self._n}"
        steps = [
            f"{max(0.0, min(100.0, t / self.duration * 100)):.2f}%{{{css}}}" for t, css in frames
        ]
        steps.append(f"100%{{{frames[-1][1]}}}")
        self.keyframes.append(f"@keyframes {name}{{{''.join(steps)}}}")
        self.rules.append(f".{name}{{animation:{name} {self.duration:g}s {easing} infinite both}}")
        self.statics.append(f".{name}{{{frames[-1][1]}}}")
        return name

    def appear(self, at: float, fade: float = 0.3) -> str:
        """Hidden until ``at`` seconds, then fades in and stays."""
        return self.anim([(0, "opacity:0"), (at, "opacity:0"), (at + fade, "opacity:1")])

    # --- drawing ---------------------------------------------------------------------
    def add(self, element: str) -> None:
        self.body.append(element)

    def group(self, elements: list[str], cls: str | None = None) -> None:
        attr = f' class="{cls}"' if cls else ""
        self.body.append(f"<g{attr}>" + "".join(elements) + "</g>")

    def text(
        self,
        x: float,
        y: float,
        content: str,
        *,
        size: int = MIN_TEXT,
        weight: int = 500,
        fill: str = BODY,
        bg: str = CARD,
        mono: bool = False,
        anchor: str = "start",
        heading: bool = False,
        cls: str | None = None,
    ) -> str:
        """One line of text; checks size and contrast at build time."""
        floor = MIN_HEADING if heading else MIN_TEXT
        if size < floor:
            raise ValueError(f"text {content!r} is {size} px, below {floor}")
        _check_contrast(content, fill, bg)
        family = MONO if mono else SANS
        self.used[(family, weight)] = self.used.get((family, weight), "") + content
        classes = " ".join(c for c in ("m" if mono else "", cls or "") if c)
        extra = ' data-heading="1"' if heading else ""
        extra += f' class="{classes}"' if classes else ""
        return (
            f'<text x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" data-bg="{bg}" text-anchor="{anchor}"{extra}>{esc(content)}</text>'
        )

    def card(self, x: float, y: float, w: float, h: float, *, fill: str = CARD) -> str:
        return (
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{RADIUS}" '
            f'fill="{fill}" stroke="{BORDER}" stroke-width="2"/>'
        )

    def term_line(
        self,
        segments: list[Segment],
        x: float,
        y: float,
        *,
        bg: str = CARD,
        also_on: tuple[str, ...] = (),
        cls: str = "",
    ) -> str:
        """One terminal line as <text> with a <tspan> per styled segment.

        ``bg`` is the colour behind the line in the final frame; ``also_on`` lists other
        colours it is shown on during the loop. Contrast is checked against all of them.
        """
        size = self.term.size
        parts = []
        col = 0
        for seg in segments:
            fill, weight = segment_style(seg)
            _check_contrast(seg.text, fill, bg, *also_on)
            self.used[(MONO, weight)] = self.used.get((MONO, weight), "") + seg.text
            parts.append(
                f'<tspan x="{x + col * self.term.char:.1f}" fill="{fill}" '
                f'font-weight="{weight}">{esc(seg.text)}</tspan>'
            )
            col += len(seg.text)
        klass = f"m {cls}".strip()
        return (
            f'<text class="{klass}" y="{y:.1f}" font-size="{size}" fill="{BODY}" '
            f'data-bg="{bg}" xml:space="preserve">{"".join(parts)}</text>'
        )

    def render(self, *, animated: bool = True) -> str:
        css = [
            font_css(self.used),
            f"text{{font-family:'{SANS}',sans-serif}}",
            f".m{{font-family:'{MONO}',monospace}}",
            *self.statics,
        ]
        if animated and self.keyframes:
            css.append(
                "@media (prefers-reduced-motion: no-preference){"
                + "".join(self.keyframes)
                + "".join(self.rules)
                + "}"
            )
        loop = f' data-loop-seconds="{self.duration:g}"' if animated and self.keyframes else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
            f'width="{self.width}" height="{self.height}" role="img" aria-labelledby="t d"'
            f"{loop}>\n"
            f'<rect width="{self.width}" height="{self.height}" fill="{CANVAS}"/>\n'
            f'<title id="t">{esc(self.title)}</title>\n<desc id="d">{esc(self.desc)}</desc>\n'
            f"<style>{''.join(css)}</style>\n" + "\n".join(self.body) + "\n</svg>\n"
        )


def rich_lines(renderable: RenderableType, width: int) -> list[list[Segment]]:
    """The lines the real terminal renderer prints at ``width`` columns."""
    console = Console(
        width=width,
        file=io.StringIO(),
        color_system="truecolor",
        force_terminal=True,
        legacy_windows=False,
    )
    lines = console.render_lines(renderable, console.options.update(width=width), pad=False)
    return [[seg for seg in line if seg.text] for line in lines]


def segment_style(seg: Segment) -> tuple[str, int]:
    """Map the renderer's terminal styles onto the light palette: (fill, font weight).

    Green (a good verdict, a recommended method) becomes the accent; yellow and red
    (warnings) become the heading colour in bold, since the change colour is for marks only.
    """
    style = seg.style
    if seg.text and set(seg.text) <= _BOX | {" "} and seg.text.strip():
        return MUTED, 400
    if style is None:
        return BODY, 400
    weight = 600 if style.bold else 400
    color = style.color.name if style.color is not None else None
    if color in ("green", "bright_green", "cyan", "bright_cyan"):
        return ACCENT, weight
    if color in ("yellow", "red", "magenta", "bright_red", "bright_yellow"):
        return HEAD, 600
    if style.dim:
        return MUTED, weight
    if style.bold:
        return HEAD, weight
    return BODY, weight


@cache
def _advances(family: str, weight: int) -> tuple[dict[int, str], dict[str, int], int]:
    font = TTFont(FONTS / FONT_FILES[(family, weight)], recalcTimestamp=False)
    cmap = font.getBestCmap()
    widths = {name: adv for name, (adv, _) in font["hmtx"].metrics.items()}
    return cmap, widths, font["head"].unitsPerEm


def measure(content: str, size: float, *, weight: int = 500, mono: bool = False) -> float:
    """Advance width of ``content`` in px, from the embedded font's own metrics."""
    cmap, widths, upem = _advances(MONO if mono else SANS, weight)
    units = sum(widths.get(cmap.get(ord(ch), ".notdef"), upem // 2) for ch in content)
    return units * size / upem
