"""The README visuals follow the canvas rule of the light system v1 (docs/decisions.md D-019).

Every visual SVG starts with a full-size #F3F8F7 rect (never white, never dark, never
transparent), stays under 1 MB, embeds its fonts (Plus Jakarta Sans and IBM Plex Mono only)
and loads nothing from outside. In the 1000-px viewBox, headings are at least 36 px and
every other text at least 30 px, with contrast of at least 4.5:1 on the colour behind it.
Animated SVGs loop in 6 to 10 s, hold the last frame at least 2 s and animate only under
``prefers-reduced-motion: no-preference``; the stills do not animate at all. Every PNG has
the canvas colour on all four edges. No browser is needed: the reduced-motion render is
checked by tests/visual/test_visuals.py.
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CANVAS = "#F3F8F7"
CANVAS_RGB = (0xF3, 0xF8, 0xF7)
SVG_NS = "{http://www.w3.org/2000/svg}"
README_SVGS = sorted((ROOT / "assets").glob("*.svg"))
PROOF_SVGS = sorted((ROOT / "proof").glob("*.svg"))
"""The trend of every battle run in proof/README.md (written once a run is published)."""
SOURCE_SVGS = sorted((ROOT / "assets" / "src").glob("*.svg"))
ALL_SVGS = README_SVGS + PROOF_SVGS + SOURCE_SVGS
ANIMATED = [p for p in README_SVGS + PROOF_SVGS if not p.stem.endswith("-still")]
STILLS = [p for p in README_SVGS + PROOF_SVGS if p.stem.endswith("-still")]
PNGS = sorted(
    p
    for p in (
        *ROOT.glob("*.png"),
        *(ROOT / "assets").rglob("*.png"),
        *(ROOT / "docs").rglob("*.png"),
        *(ROOT / "proof").rglob("*.png"),
    )
    if "icons" not in p.parts
)


def _ids(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def _contrast(fg: str, bg: str) -> float:
    def lum(h: str) -> float:
        out = []
        for i in (1, 3, 5):
            c = int(h[i : i + 2], 16) / 255
            out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]

    a, b = sorted((lum(fg), lum(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def test_the_visuals_exist() -> None:
    names = {_ids(p) for p in ALL_SVGS + PNGS}
    for name in (
        "assets/hero.svg",
        "assets/hero-still.svg",
        "assets/ladder.svg",
        "assets/ladder-still.svg",
        "assets/src/social-preview.svg",
        "assets/social-preview.png",
    ):
        assert name in names, name


@pytest.mark.parametrize("path", ALL_SVGS, ids=_ids)
def test_svg_starts_with_the_canvas_and_is_self_contained(path: Path) -> None:
    raw = path.read_text("utf-8")
    assert len(raw.encode()) < 1 << 20
    root = ET.fromstring(raw)
    _, _, width, height = root.get("viewBox", "").split()
    first = next(iter(root))
    assert first.tag == f"{SVG_NS}rect", "the first element must be the canvas rect"
    assert (first.get("fill") or "").upper() == CANVAS
    assert first.get("width") == width
    assert first.get("height") == height
    assert first.get("x") in (None, "0")
    assert first.get("y") in (None, "0")
    assert "<script" not in raw
    assert "foreignObject" not in raw
    assert "@import" not in raw
    for url in re.findall(r"url\(([^)]*)\)", raw):
        assert url.startswith(("data:", "#")), url
    for attr in re.findall(r'(?:href|src)="([^"]*)"', raw):
        assert attr.startswith(("data:", "#")), attr
    families = set(re.findall(r"font-family:'([^']+)'", raw))
    assert families <= {"Plus Jakarta Sans", "IBM Plex Mono"}, families
    assert "@font-face" in raw


@pytest.mark.parametrize("path", README_SVGS + PROOF_SVGS, ids=_ids)
def test_readme_svg_is_1000_px_wide(path: Path) -> None:
    root = ET.parse(path).getroot()
    assert root.get("viewBox", "").split()[2] == "1000"


@pytest.mark.parametrize("path", ALL_SVGS, ids=_ids)
def test_svg_text_size_and_contrast(path: Path) -> None:
    root = ET.parse(path).getroot()
    texts = [el for el in root.iter() if el.tag == f"{SVG_NS}text"]
    assert texts
    for el in texts:
        content = "".join(el.itertext())
        size = float(el.get("font-size", "0"))
        floor = 36 if el.get("data-heading") else 30
        assert size >= floor, (content, size)
        bg = el.get("data-bg", "")
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", bg), (content, bg)
        fills = [el.get("fill", "")]
        fills += [
            t.get("fill", "") for t in el.iter() if t.tag == f"{SVG_NS}tspan" and t.get("fill")
        ]
        for fill in fills:
            assert re.fullmatch(r"#[0-9A-Fa-f]{6}", fill), (content, fill)
            assert _contrast(fill, bg) >= 4.5, (content, fill, bg)
    assert any(el.get("data-heading") for el in texts), "every visual has a heading"


@pytest.mark.parametrize("path", ANIMATED, ids=_ids)
def test_svg_loop_and_final_frame_hold(path: Path) -> None:
    raw = path.read_text("utf-8")
    loop = float(ET.fromstring(raw).get("data-loop-seconds", "0"))
    assert 6 <= loop <= 10
    media = raw.split("@media (prefers-reduced-motion: no-preference){", 1)
    assert len(media) == 2, "animations must live in the no-preference media query"
    assert "@keyframes" not in media[0]
    assert "animation:" not in media[0]
    frames = re.findall(r"@keyframes \w+\{(.*?)\}\}", raw)
    assert frames
    for steps in frames:
        stops = [float(x) for x in re.findall(r"([\d.]+)%\{", steps)]
        last_change = stops[-2] if len(stops) > 1 else 0.0
        assert last_change <= (loop - 2) / loop * 100 + 1e-6, (path.name, stops)
    durations = re.findall(r"animation:\w+ ([\d.]+)s", raw)
    assert durations
    assert all(float(d) == loop for d in durations)


@pytest.mark.parametrize("path", STILLS, ids=_ids)
def test_still_does_not_move(path: Path) -> None:
    raw = path.read_text("utf-8")
    assert "@keyframes" not in raw
    assert "animation:" not in raw
    twin = path.with_name(path.name.replace("-still", ""))
    assert twin.exists()


@pytest.mark.parametrize("path", PNGS, ids=_ids)
def test_png_edges_are_the_canvas_colour(path: Path) -> None:
    image = pytest.importorskip("PIL.Image")
    with image.open(path) as opened:
        img = opened.convert("RGB")
    w, h = img.size
    xs = range(0, w, max(1, w // 200))
    ys = range(0, h, max(1, h // 200))
    edge = [(x, 0) for x in xs] + [(x, h - 1) for x in xs]
    edge += [(0, y) for y in ys] + [(w - 1, y) for y in ys]
    wrong = [(x, y, img.getpixel((x, y))) for x, y in edge if img.getpixel((x, y)) != CANVAS_RGB]
    assert not wrong, f"{len(wrong)} edge pixels are not {CANVAS}, first {wrong[:3]}"
    assert path.stat().st_size < 1 << 20


def test_social_preview_is_1280_by_640() -> None:
    image = pytest.importorskip("PIL.Image")
    with image.open(ROOT / "assets" / "social-preview.png") as img:
        assert img.size == (1280, 640)


def test_readme_badges_use_the_accent() -> None:
    readme = (ROOT / "README.md").read_text("utf-8")
    assert "2FBFAE" not in readme.upper()
    badges = re.findall(r'src="(https://img\.shields\.io/[^"]+)"', readme)
    assert badges
    for url in badges:
        if "color=" in url or "/badge/" in url:
            assert "0B7468" in url, url


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_the_video_is_at_most_one_step_off_the_canvas_colour() -> None:
    """8-bit video cannot hold #F3F8F7 exactly; one step per channel is the tolerance."""
    path = ROOT / "media" / "linkedin-demo.mp4"
    command = ["ffmpeg", "-loglevel", "error", "-i", str(path), "-frames:v", "1"]
    raw = subprocess.run(
        [*command, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True
    ).stdout
    side = math.isqrt(len(raw) // 3)
    assert side * side * 3 == len(raw)
    edge = [y * side + x for y in (0, side - 1) for x in range(side)]
    edge += [y * side + x for y in range(side) for x in (0, side - 1)]
    off = max(abs(raw[3 * i + c] - CANVAS_RGB[c]) for i in edge for c in range(3))
    assert off <= 1
