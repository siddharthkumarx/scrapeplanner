"""The PyPI long description: README.md with images and links pinned to the release tag.

hatch_build.py (docs/decisions.md D-020) rewrites relative targets at build time, so the
PyPI page of a release shows that release's visuals, read from the tag on GitHub.
"""

from __future__ import annotations

import email
import importlib.util
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

from scrapeplanner import __version__

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com/siddharthkumarx/scrapeplanner"


def _hook() -> ModuleType:
    spec = importlib.util.spec_from_file_location("hatch_build", ROOT / "hatch_build.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("version", "tag"),
    [
        ("0.1.1", "v0.1.1"),
        ("0.2.0rc1", "v0.2.0-rc1"),
        ("1.2.3b2", "v1.2.3-b2"),
        ("0.1.2.dev0", "main"),
        ("0.1.1+local", "main"),
        ("weird", "main"),
    ],
)
def test_tag_for(version: str, tag: str) -> None:
    assert _hook().tag_for(version) == tag


def test_pin_links_rewrites_only_relative_targets() -> None:
    text = (
        '![ladder](assets/ladder.svg) [results](./docs/results.md#table) <img src="assets/a.png">'
        ' <source srcset="assets/hero-still.svg"> [site](https://steadydata.co) [top](#faq)'
        ' <a href="mailto:hello@steadydata.co">m</a>'
    )
    out = _hook().pin_links(text, "0.1.1")
    assert f"{RAW}/v0.1.1/assets/ladder.svg" in out
    assert f"{RAW}/v0.1.1/assets/a.png" in out
    assert f"{RAW}/v0.1.1/assets/hero-still.svg" in out
    assert (
        "https://github.com/siddharthkumarx/scrapeplanner/blob/v0.1.1/docs/results.md#table" in out
    )
    assert "(https://steadydata.co)" in out
    assert "(#faq)" in out
    assert 'href="mailto:hello@steadydata.co"' in out


def test_the_readme_pins_every_image_to_a_file_of_the_repository() -> None:
    hook = _hook()
    pinned = hook.pin_links((ROOT / "README.md").read_text("utf-8"), __version__)
    tag = hook.tag_for(__version__)
    images = re.findall(rf"{re.escape(RAW)}/{re.escape(tag)}/([^\")\s]+)", pinned)
    assert "assets/hero.svg" in images
    assert "assets/hero-still.svg" in images
    for path in images:
        assert (ROOT / path).is_file(), path
    for relative in re.findall(r'(?:src|srcset|href)="([^"]+)"', pinned):
        assert re.match(r"^(https?:|mailto:|#)", relative), relative


def test_the_built_wheel_carries_the_pinned_readme(tmp_path: Path) -> None:
    pytest.importorskip("hatchling")
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(tmp_path)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    (wheel,) = tmp_path.glob("scrapeplanner-*.whl")
    with zipfile.ZipFile(wheel) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
        meta = email.message_from_bytes(zf.read(name))
    assert meta["Version"] == __version__
    assert meta["Description-Content-Type"] == "text/markdown"
    body = meta.get_payload()
    assert isinstance(body, str)
    tag = _hook().tag_for(__version__)
    assert f"{RAW}/{tag}/assets/hero.svg" in body
    assert 'src="assets/' not in body
    assert "](docs/" not in body
