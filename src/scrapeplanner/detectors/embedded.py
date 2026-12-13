"""Embedded state: data that frameworks serialise into the page for hydration."""

from __future__ import annotations

import json
import re
from typing import Any

from scrapeplanner.html import HtmlDoc, Script
from scrapeplanner.models import EmbeddedBlob, EmbeddedStateReport

MIN_JSON_SCRIPT_BYTES = 1_000
"""Smaller application/json scripts are usually config, not data."""
MAX_KEYS = 15
MAX_BLOBS = 10

_WINDOW_STATE = re.compile(
    r"window\.(__APOLLO_STATE__|__INITIAL_STATE__|__PRELOADED_STATE__|__REDUX_STATE__|"
    r"__INITIAL_DATA__|__STATE__|__DATA__|__APP_STATE__|__SERVER_DATA__)\s*=\s*"
)
_NUXT2 = re.compile(r"window\.__NUXT__\s*=")
_ANY_WINDOW = re.compile(r"\bwindow\.([A-Za-z_$][\w$]*)\s*=\s*(?=[{\[])")
"""Any other global a page assigns a JSON literal to (a framework's or a site's own state)."""
MIN_WINDOW_JSON_BYTES = 5_000
_NEXT_FLIGHT = "self.__next_f.push("


def _keys(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [str(key) for key in list(value)[:MAX_KEYS]]
    return []


def _json_after(text: str, start: int) -> Any:
    """Parse the JSON value that starts at ``text[start:]`` (raw_decode stops at its end)."""
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:].lstrip())
    except (json.JSONDecodeError, RecursionError):
        return None
    return value


def _apollo_keys(state: Any) -> list[str]:
    """Apollo normalised cache: summarise by typename ('Product:123' -> 'Product')."""
    if not isinstance(state, dict):
        return []
    counts: dict[str, int] = {}
    for key in state:
        name = str(key).split(":", 1)[0]
        counts[name] = counts.get(name, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [f"{name} x{count}" for name, count in ranked[:MAX_KEYS]]


def _locator(script: Script) -> str:
    if script.id:
        return f"script#{script.id}"
    for attr in sorted(script.attrs):
        if attr.startswith("data-"):
            return f"script[{attr}]"
    return f"script[type={script.type}]"


_NAME_KEYS = frozenset({"title", "name", "headline", "text"})
MAX_WINDOW_ASSIGNMENTS = 50
"""``window.<name> =`` assignments read per script; a page with thousands is hostile."""


def _has_records(value: Any, budget: int = 50_000) -> bool:
    """A list of at least three objects that carry a title or name: records, not config."""
    stack = [value]
    while stack and budget > 0:
        budget -= 1
        item = stack.pop()
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            named = [v for v in item if isinstance(v, dict) and _NAME_KEYS & set(v)]
            if len(named) >= 3:
                return True
            stack.extend(item)
    return False


def _window_json(text: str, size: int) -> EmbeddedBlob | None:
    """``window.<name> = {...}`` with a JSON literal of 5 KB or more that holds records (a
    list of objects with a title or name): inline state a plain HTTP client can read,
    whatever the framework (a hosted job board, a store). Configuration objects do not count."""
    if size < MIN_WINDOW_JSON_BYTES:
        return None
    decoder = json.JSONDecoder()
    for index, match in enumerate(_ANY_WINDOW.finditer(text)):
        if index >= MAX_WINDOW_ASSIGNMENTS:
            break
        start = match.end()
        try:  # parse in place: a copy of the rest per match was quadratic (audit P-19)
            value, end = decoder.raw_decode(text, start)
        except (json.JSONDecodeError, RecursionError):
            continue
        end -= start
        if end >= MIN_WINDOW_JSON_BYTES and _has_records(value):
            return EmbeddedBlob(
                kind="json_script",
                locator=f"window.{match.group(1)}",
                bytes=end,
                keys=_keys(value),
                details={"format": "json"},
            )
    return None


def detect(doc: HtmlDoc) -> EmbeddedStateReport:
    blobs: list[EmbeddedBlob] = []
    flight_chunks = 0
    flight_bytes = 0
    for script in doc.scripts:
        text = script.text
        size = len(text.encode("utf-8"))
        if script.id == "__NEXT_DATA__":
            data = _json_after(text, 0)
            details = {}
            if isinstance(data, dict):
                for key in ("page", "buildId"):
                    if isinstance(data.get(key), str):
                        details[key] = data[key]
                props = data.get("props")
                page_props = props.get("pageProps") if isinstance(props, dict) else None
            else:
                page_props = None
            blobs.append(
                EmbeddedBlob(
                    kind="next_data",
                    locator="script#__NEXT_DATA__",
                    bytes=size,
                    keys=_keys(page_props),
                    details=details,
                )
            )
        elif script.id == "__NUXT_DATA__":
            blobs.append(
                EmbeddedBlob(
                    kind="nuxt_data",
                    locator="script#__NUXT_DATA__",
                    bytes=size,
                    details={"format": "devalue (Nuxt 3)"},
                )
            )
        elif _NEXT_FLIGHT in text:
            flight_chunks += text.count(_NEXT_FLIGHT)
            flight_bytes += size
        elif _NUXT2.search(text):
            match = _NUXT2.search(text)
            value = _json_after(text, match.end()) if match else None
            blobs.append(
                EmbeddedBlob(
                    kind="nuxt_state",
                    locator="window.__NUXT__",
                    bytes=size,
                    keys=_keys(value),
                    details={"format": "json" if value is not None else "javascript (Nuxt 2)"},
                )
            )
        elif match := _WINDOW_STATE.search(text):
            name = match.group(1)
            value = _json_after(text, match.end())
            apollo = name == "__APOLLO_STATE__"
            blobs.append(
                EmbeddedBlob(
                    kind="apollo_state" if apollo else "redux_state",
                    locator=f"window.{name}",
                    bytes=size,
                    keys=_apollo_keys(value) if apollo else _keys(value),
                    details={"format": "json" if value is not None else "javascript"},
                )
            )
        elif blob := _window_json(text, size):
            blobs.append(blob)
        elif script.type in ("application/json", "text/json") and size >= MIN_JSON_SCRIPT_BYTES:
            value = _json_after(text, 0)
            blobs.append(
                EmbeddedBlob(
                    kind="json_script", locator=_locator(script), bytes=size, keys=_keys(value)
                )
            )
    if flight_chunks:
        blobs.append(
            EmbeddedBlob(
                kind="next_flight",
                locator="self.__next_f.push",
                bytes=flight_bytes,
                details={"chunks": str(flight_chunks), "format": "React Server Components"},
            )
        )
    blobs.sort(key=lambda blob: -blob.bytes)
    return EmbeddedStateReport(blobs=blobs[:MAX_BLOBS])
