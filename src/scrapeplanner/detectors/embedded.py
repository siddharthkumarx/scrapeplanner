"""Embedded state: data that frameworks serialise into the page for hydration."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from itertools import islice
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
_ANY_WINDOW = re.compile(r"\b(?:window\.|var\s+|let\s+|const\s+)([A-Za-z_$][\w$]*)\s*=\s*(?=[{\[])")
"""Any other name a page assigns a JSON literal to (a framework's or a site's own state)."""
_CALL = re.compile(r"(?<![\w$.])([A-Za-z_$][\w$.]{1,80})\(\s*(?=[{\[]\s*[\"{\[])")
"""A call with a JSON literal as its argument: ``PropertyMap.init({"listings": [...]})``."""
_PARSE = re.compile(r"(?:([A-Za-z_$][\w$.]{0,80})\s*=\s*)?JSON\.parse\(\s*(?=[\"'])")
"""JSON written as a string of the script."""
_TRACKING = re.compile(
    r"dataLayer|gtag|fbq|analytics|(?:^|\.)(?:track|ga|_paq|push|config|define|require)$",
    re.IGNORECASE,
)
"""Calls that tell a statistics service what is on the page: a part of each record."""
MAX_CALLS = 50
_NEXT_FLIGHT = "self.__next_f.push("


def _keys(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [str(key) for key in list(value)[:MAX_KEYS]]
    return []


def _json_after(text: str, start: int) -> Any:
    """Parse the JSON value that starts at ``text[start:]`` (raw_decode stops at its end)."""
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:].lstrip())
    except (ValueError, RecursionError):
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


_NAME_KEY = re.compile(
    r"^(?:title|name|headline|heading|label|subject|question|text)$|(?:Title|Name|Headline)$|"
    r"_(?:title|name|headline)$"
)
_MENU_KEY = re.compile(
    r"^(?:_*id|key|uid|uuid|slug|url|uri|href|link|path|route|to|target|rel|icon|children|items|"
    r"order|position|index|level|depth|parent|parentId|type|__typename|class(?:Name)?|active|"
    r"selected|enabled|disabled|visible|code|locale|lang)$",
    re.IGNORECASE,
)
"""All that an entry of a menu or a choice has beside its name; a record says more."""
_NOT_RECORDS = re.compile(
    r"nav|menu|header|footer|breadcrumb|locale|language|translation|i18n|messages|labels|words|"
    r"countr|currenc|settings|config|options|feature|flags|experiment|analytics|social|theme|"
    r"filters?$|facets?$|sort|routes?$|meta$|seo",
    re.IGNORECASE,
)
"""Parts of a site's state that never hold its records, by their key."""
_RECORD_KEY = re.compile(
    r"(?:items?|products?|records?|results?|entr(?:y|ies)|jobs?|vacanc(?:y|ies)|posts?|articles?|"
    r"offers?|events?|listings?|propert(?:y|ies)|vehicles?|books?|recipes?|rows|data)$",
    re.IGNORECASE,
)
SINGLE_BYTES = 200
"""A single object of this size is more than a widget's title."""
_OTHER_NAME = re.compile(
    r"^(?:app|site|store|shop|merchant|user|account|theme|event|class|file|host|domain)_?name$",
    re.IGNORECASE,
)
"""The name of the app, the shop or the visitor: not of a record."""
_OF_THE_SITE = re.compile(
    r"config|settings$|router|analytics|flags$|locales|i18n|translations|sidebar|csrf",
    re.IGNORECASE,
)
"""Keys of a site's or an app's own state. One can stand in a record too (a car has a
configuration, a film has translations); two beside a title are the site's."""
_SITE_STATE = re.compile(r"(?:config|configuration|settings|options|i18n|locales)$")
MAX_WINDOW_ASSIGNMENTS = 50
"""assignments read per script; a page with thousands is hostile."""


def _record_like(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    names = [str(key) for key in value if _NAME_KEY.search(str(key))]
    if not names:
        return False
    more = [
        key
        for key, said in value.items()
        if said not in (None, "", [], {}) and not isinstance(said, bool) and str(key) != names[0]
    ]
    return any(not _MENU_KEY.match(str(key)) for key in more)


def _rich(value: Any) -> bool:
    """An object of four plain values or more: a record in words this code does not know."""
    if not isinstance(value, dict):
        return False
    return sum(isinstance(v, (str, int, float)) and v not in ("", None) for v in value.values()) > 3


def _nested(value: Any) -> bool:
    if isinstance(value, str):  # JSON packed into a string of the state
        return len(value) >= SINGLE_BYTES and value[:1] in ("{", "[")
    return isinstance(value, (dict, list))


def _opened(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (ValueError, RecursionError):
        return None


def _says_much(value: Any) -> bool:
    """``SINGLE_BYTES`` of keys and values, or more; it stops counting there."""
    size, stack = 0, [value]
    while stack and size < SINGLE_BYTES:
        item = stack.pop()
        if isinstance(item, dict):
            size += sum(len(key) + 4 for key in islice(item, SINGLE_BYTES))
            stack.extend(islice(item.values(), SINGLE_BYTES))
        elif isinstance(item, list):
            stack.extend(item[:SINGLE_BYTES])
        else:
            size += len(item) if isinstance(item, str) else 4
    return size >= SINGLE_BYTES


def _one_record(value: dict[str, Any]) -> bool:
    """An object that is a record by what it says, whatever it is called. The site itself, an
    analytics call and a payment button have a name too: theirs stands under a key such as
    ``appName``, or beside the site's settings."""
    return (
        any(
            said and _NAME_KEY.search(key) and not _OTHER_NAME.match(key)
            for key, said in value.items()
        )
        and sum(1 for key in value if _OF_THE_SITE.search(key)) < 2
        and _says_much(value)
    )


def _subject(name: str) -> str:
    """What a name is about: ``window.productData`` and ``script#product-json`` are about a
    product. Only its end is read: the name comes from the page, and can be of any length."""
    said = name[-80:].rstrip("_]$").lower()
    for ending in ("data", "json", "state", "info"):
        said = said.removesuffix(ending)
    return said.rstrip("-_.")


def count_records(value: Any, name: str = "", budget: int = 50_000) -> int:
    """The records in a site's state: the longest list (or map) of objects with a name and
    something said about them; 1 for a single one; 0 for settings, words or a menu. A single
    object counts where its key, or the ``name`` of the whole value, says it is a record, or
    where it says so itself. In the battle of 26 Dec 2026 size alone made one of a site's
    settings and of an analytics call."""
    subject = _subject(name)
    settings = bool(_SITE_STATE.search(subject))
    stack: list[tuple[Any, str]] = [(value, "")]
    most = single = 0
    while stack and budget > 0:
        budget -= 1
        item, key = stack.pop()
        if key and _NOT_RECORDS.search(key):
            continue
        if isinstance(item, dict):
            entries = [v for v in item.values() if isinstance(v, dict)]
            if len(entries) >= 3 and len(entries) >= 0.6 * len(item):  # objects by their id
                good = sum(map(_record_like, entries))
                most = max(most, good if good >= 2 else 0)
            elif not single and _record_like(item):
                called = subject if item is value else key
                if _RECORD_KEY.search(called) or (not settings and _one_record(item)):
                    single = 1
            stack.extend((_opened(v), str(k)) for k, v in item.items() if _nested(v))
        elif isinstance(item, list):
            entries = [v for v in item if isinstance(v, dict)]
            good = sum(map(_record_like, entries))
            if good < 2:
                good = sum(map(_rich, entries))
            if good >= 2:
                most = max(most, good)
            elif good == 1 and len(entries) == 1 and _RECORD_KEY.search(key):
                single = 1
            stack.extend((v, key) for v in item[:500] if isinstance(v, (dict, list)))
    return most or single


_STRING = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'", re.DOTALL)
_HEX = re.compile(r"\\x([0-9a-fA-F]{2})")


def _string_at(text: str, start: int) -> tuple[Any, int]:
    """The JSON inside the string literal at ``start``, and where the literal ends."""
    literal = _STRING.match(text, start)
    if literal is None:
        return None, start
    said = _HEX.sub(r"\\u00\1", literal.group(0)[1:-1]).replace("\\'", "'")
    if literal.group(0)[0] == "'":
        said = re.sub(r'(?<!\\)"', r"\"", said)
    try:
        return json.loads(json.loads(f'"{said}"', strict=False)), literal.end()
    except (ValueError, RecursionError):
        return None, literal.end()


def _literals(text: str) -> Iterator[tuple[str, Any, int]]:
    """(name, value, size) of the JSON a script writes out: assigned to a name, given to a
    call, or as a string for ``JSON.parse``."""
    decoder = json.JSONDecoder()
    for pattern in (_ANY_WINDOW, _CALL):
        for index, match in enumerate(pattern.finditer(text)):
            if index >= (MAX_WINDOW_ASSIGNMENTS if pattern is _ANY_WINDOW else MAX_CALLS):
                break
            name = match.group(0).split("=")[0].strip()
            if pattern is _CALL:
                name = match.group(1)
                if _TRACKING.search(name):
                    continue
            try:  # parse in place: a copy of the rest per match was quadratic (audit P-19)
                value, end = decoder.raw_decode(text, match.end())
            except (ValueError, RecursionError):
                continue
            yield name, value, end - match.end()
    for index, match in enumerate(_PARSE.finditer(text)):
        if index >= MAX_CALLS:
            break
        value, end = _string_at(text, match.end())
        yield match.group(1) or "JSON.parse", value, end - match.end()


def _window_json(text: str) -> EmbeddedBlob | None:
    """A JSON literal in a script that holds records: inline state a plain HTTP client can
    read, whatever the framework (a hosted job board, a store, a map). Configuration
    objects do not count."""
    best: EmbeddedBlob | None = None
    for name, value, end in _literals(text):
        records = count_records(value, name)
        if records > (best.records or 0 if best else 0):  # the longest list of the script
            best = EmbeddedBlob(
                kind="json_script",
                locator=name,
                bytes=end,
                records=records,
                keys=_keys(value),
                details={"format": "json"},
            )
    return best


def _counted(value: Any, name: str = "") -> int | None:
    return None if value is None else count_records(value, name)


_JSON_ATTR = re.compile(r"""\s[:\w.-]+=(?:"\s*(?:\{|\[)(?:&#?\w+;|[\[{])|'\s*[{\[]["\[{])""")
MIN_ATTRIBUTE_CHARS = 200


def _plain_astro(value: Any, depth: int = 0) -> Any:
    """Astro writes each value as ``[kind, value]``: 0 for a plain one, 1 for a list."""
    if depth > 40:
        return None
    if isinstance(value, dict):
        return {key: _plain_astro(said, depth + 1) for key, said in value.items()}
    if isinstance(value, list) and len(value) == 2 and value[0] in (0, 1):
        inner = value[1]
        if value[0] == 1 and isinstance(inner, list):
            return [_plain_astro(entry, depth + 1) for entry in inner]
        return _plain_astro(inner, depth + 1) if isinstance(inner, dict) else inner
    return value


def _attribute_json(doc: HtmlDoc, texts: dict[str, str]) -> list[EmbeddedBlob]:
    """Records as JSON in an attribute of the element that draws them: ``data-items``, Vue's
    ``:items``, Astro's ``props``. ``texts`` receives what each one says."""
    if not _JSON_ATTR.search(doc.html):
        return []
    found: list[EmbeddedBlob] = []
    for node in doc.tree.css("body *"):
        for name, value in node.attributes.items():
            if len(value or "") < MIN_ATTRIBUTE_CHARS or _NOT_RECORDS.search(name):
                continue
            text = (value or "").strip()
            data = _json_after(text, 0) if text[:1] in ("{", "[") else None
            if node.tag == "astro-island" and name == "props":
                data = _plain_astro(data)
            records = count_records(data) if data is not None else 0
            if records >= 2:
                tag = f"{node.tag}#{node.id}" if node.id else str(node.tag)
                locator = f"{tag}[{name}]"
                texts.setdefault(locator, text)
                found.append(
                    EmbeddedBlob(
                        kind="json_attribute",
                        locator=locator,
                        bytes=len(text.encode("utf-8")),
                        records=records,
                        keys=_keys(data),
                        details={"format": "json"},
                    )
                )
        if len(found) >= MAX_BLOBS:
            break
    return found


_ESCAPED = re.compile(r"\\u([0-9a-fA-F]{4})")


def _says(text: str, signs: list[str]) -> bool | None:
    """Does a script hold the records the page shows? ``None``: the page shows none."""
    if not signs:
        return None
    if any(sign in text for sign in signs):
        return True
    if "\\u" in text or "\\/" in text:
        plain = _ESCAPED.sub(lambda m: chr(int(m.group(1), 16)), text).replace("\\/", "/")
        return any(sign in plain for sign in signs)
    return False


def _says_several(text: str, signs: list[str]) -> bool:
    """An attribute belongs to one element, often to one record: the 35 sizes of a lamp name
    that lamp. The page's list says more of the page's records: a record has two signs."""
    wanted = set(signs)
    said = sum(_says(text, [sign]) or False for sign in wanted)
    return said > 2 or said >= len(wanted) / 2


def detect(doc: HtmlDoc, signs: list[str] | None = None) -> EmbeddedStateReport:
    """``signs``: names and addresses of records the page shows (listing.signs); a state that
    has none of them is something else, such as a widget's settings."""
    attributes: dict[str, str] = {}
    report = _detect(doc, attributes)
    if signs:
        texts = {b.locator: attributes.get(b.locator) or _source(doc, b) for b in report.blobs}
        for blob in report.blobs:
            said = texts[blob.locator] or ""
            blob.matches_page = _says(said, signs)
            if blob.kind == "json_attribute" and blob.matches_page:
                blob.matches_page = _says_several(said, signs)
        report.blobs.sort(key=lambda blob: blob.matches_page is False)
    return report


def _source(doc: HtmlDoc, blob: EmbeddedBlob) -> str:
    """The text a blob was read from; for the parts of a flight payload, all of them."""
    if blob.kind == "next_flight":
        return "".join(s.text for s in doc.scripts if _NEXT_FLIGHT in s.text)
    name = blob.locator.removeprefix("script").lstrip("#")
    for script in doc.scripts:
        if (script.id and script.id == name) or (
            not script.id and _locator(script) == blob.locator
        ):
            return script.text
    return "".join(s.text for s in doc.scripts if blob.locator in s.text)


def _detect(doc: HtmlDoc, attributes: dict[str, str]) -> EmbeddedStateReport:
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
                    records=_counted(data),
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
                    records=_counted(_json_after(text, 0)),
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
                    records=_counted(value),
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
                    records=_counted(value),
                    keys=_apollo_keys(value) if apollo else _keys(value),
                    details={"format": "json" if value is not None else "javascript"},
                )
            )
        elif blob := _window_json(text):
            blobs.append(blob)
        elif script.type in ("application/json", "text/json"):
            value = _json_after(text, 0)
            records = _counted(value, _locator(script))
            if size < MIN_JSON_SCRIPT_BYTES and not records:
                continue
            blobs.append(
                EmbeddedBlob(
                    kind="json_script",
                    locator=_locator(script),
                    bytes=size,
                    records=records,
                    keys=_keys(value),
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
    blobs.extend(_attribute_json(doc, attributes))
    # the state that holds the records first, then by size
    blobs.sort(key=lambda blob: (-min(blob.records or 0, 1), -blob.bytes))
    return EmbeddedStateReport(blobs=blobs[:MAX_BLOBS])
