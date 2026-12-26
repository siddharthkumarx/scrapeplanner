"""The battle's own record readers: what a method really returns from one listing page.

Written for the battle, independent of scrapeplanner's detectors. Each reader returns
records with up to three fields, the ones a plan promises: ``name`` (product, job,
dataset or article title), ``price`` and ``url``. Values stay in memory; only counts,
field names and match results are written out.
"""

from __future__ import annotations

import html as html_lib
import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

from selectolax.lexbor import LexborHTMLParser, LexborNode

PRICE = re.compile(
    r"(?:[$€£¥₹]|USD|EUR|GBP|CAD|AUD)\s?\d{1,3}(?:[.,\s]?\d{3})*(?:[.,]\d{1,2})?"
    r"|\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})\s?(?:[$€£]|USD|EUR|GBP|kr|zł)",
)
NAME_KEYS = ("name", "title", "headline", "text", "productName", "displayName")
PRICE_KEYS = ("price", "lowPrice", "amount", "salePrice", "currentPrice", "priceValue")
URL_KEYS = ("url", "href", "link", "permalink", "absolute_url", "hostedUrl", "jobUrl")


@dataclass
class Record:
    name: str = ""
    price: str = ""
    url: str = ""

    def fields(self) -> set[str]:
        return {k for k in ("name", "price", "url") if getattr(self, k)}


def norm(text: str) -> str:
    """Lower case, entities decoded, punctuation and runs of space folded."""
    text = html_lib.unescape(text).lower()
    text = re.sub("[\u2018\u2019\u201c\u201d'\"`\u00b4]", "", text)
    return re.sub(r"[^\w$€£¥₹.,]+", " ", text).strip()


def price_number(text: str) -> str:
    """'$1,299.00' -> '1299.00'; '12,50 €' -> '12.50'; '' when there is no number."""
    digits = re.sub(r"[^\d.,]", "", text)
    if not digits:
        return ""
    if re.search(r",\d{2}$", digits) and "." not in digits[-3:]:
        digits = digits.replace(".", "").replace(",", ".")
    digits = digits.replace(",", "")
    try:
        return f"{float(digits):.2f}"
    except ValueError:
        return ""


def _str(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, dict):
        for key in ("rendered", "value", "amount", "@value", "name"):
            if key in value:
                return _str(value[key])
    return ""


# -- feeds -----------------------------------------------------------------------------------


def from_feed(kind: str, text: str, base: str) -> tuple[list[Record], int | None]:
    """Records of a feed response, and the total the endpoint reports (if any)."""
    if kind in ("rss", "atom"):
        return _from_xml_feed(text, base), None
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return [], None
    out: list[Record] = []
    total: int | None = None
    if kind in ("shopify_products_json",) and isinstance(data, dict):
        for p in data.get("products") or []:
            variants = p.get("variants") or [{}]
            out.append(
                Record(
                    _str(p.get("title")),
                    _str(variants[0].get("price")),
                    urljoin(base, f"/products/{p.get('handle', '')}") if p.get("handle") else "",
                )
            )
    elif kind == "shopify_product_js" and isinstance(data, dict):
        price = data.get("price")
        if isinstance(price, int):
            price = f"{price / 100:.2f}"
        out.append(
            Record(_str(data.get("title")), _str(price), urljoin(base, _str(data.get("url"))))
        )
    elif kind == "woo_store_api" and isinstance(data, list):
        for p in data:
            prices = p.get("prices") or {}
            minor = int(prices.get("currency_minor_unit") or 0)
            raw = prices.get("price")
            price = f"{int(str(raw)) / 10**minor:.2f}" if str(raw or "").isdigit() else ""
            out.append(Record(_str(p.get("name")), price, _str(p.get("permalink"))))
    elif kind == "wp_rest" and isinstance(data, list):
        out = [Record(_str(p.get("title")), "", _str(p.get("link"))) for p in data]
    elif kind == "greenhouse_api" and isinstance(data, dict):
        jobs = data.get("jobs") or []
        out = [Record(_str(j.get("title")), "", _str(j.get("absolute_url"))) for j in jobs]
        total = len(jobs)
    elif kind == "ashby_api" and isinstance(data, dict):
        jobs = data.get("jobs") or []
        out = [Record(_str(j.get("title")), "", _str(j.get("jobUrl"))) for j in jobs]
        total = len(jobs)
    elif kind == "lever_api" and isinstance(data, list):
        out = [Record(_str(j.get("text")), "", _str(j.get("hostedUrl"))) for j in data]
    elif kind == "socrata_api" and isinstance(data, dict):
        found = data.get("results") or []
        out = [
            Record(_str((r.get("resource") or {}).get("name")), "", _str(r.get("permalink")))
            for r in found
            if isinstance(r, dict)
        ]
        size = data.get("resultSetSize")
        total = size if isinstance(size, int) else None
    elif kind == "ckan_api" and isinstance(data, dict):
        result = data.get("result") or {}
        rows = result.get("results") or []
        out = [
            Record(_str(r.get("title")), "", urljoin(base, f"/dataset/{r.get('name', '')}"))
            for r in rows
        ]
        count = result.get("count")
        total = count if isinstance(count, int) else None
    elif kind == "json_feed" and isinstance(data, dict):
        out = [
            Record(_str(i.get("title")), "", _str(i.get("url"))) for i in data.get("items") or []
        ]
    else:
        out = _records_in_json(data)
    return [r for r in out if r.name or r.url], total


def _from_xml_feed(text: str, base: str) -> list[Record]:
    out = []
    for item in re.findall(r"<(?:item|entry)[\s>].*?</(?:item|entry)>", text, re.S | re.I)[:200]:
        title = re.search(r"<title[^>]*>(.*?)</title>", item, re.S | re.I)
        link = re.search(r"<link[^>]*>(.*?)</link>|<link[^>]+href=[\"']([^\"']+)", item, re.S)
        name = re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", title.group(1)).strip() if title else ""
        url = (link.group(1) or link.group(2) or "").strip() if link else ""
        out.append(Record(html_lib.unescape(name), "", urljoin(base, url) if url else ""))
    return out


# -- structured data ---------------------------------------------------------------------------


def _types(node: dict[str, Any]) -> set[str]:
    t = node.get("@type")
    names = t if isinstance(t, list) else [t]
    return {str(n).rsplit("/", 1)[-1] for n in names if n}


def _walk(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        if "@type" in value:
            yield value
        for v in value.values():
            yield from _walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from _walk(v)


def _jsonld_record(node: dict[str, Any], base: str) -> Record:
    name = next((_str(node.get(k)) for k in ("name", "title", "headline") if node.get(k)), "")
    offers = node.get("offers")
    offer_list = offers if isinstance(offers, list) else [offers]
    price = ""
    for offer in offer_list:
        if isinstance(offer, dict):
            spec = offer.get("priceSpecification")
            spec = spec[0] if isinstance(spec, list) and spec else spec
            price = _str(offer.get("price") or offer.get("lowPrice"))
            if not price and isinstance(spec, dict):
                price = _str(spec.get("price"))
            if price:
                break
    url = _str(node.get("url"))
    return Record(html_lib.unescape(name), price, urljoin(base, url) if url else "")


def structured(html: str, base: str) -> dict[str, list[Record]]:
    """Records per schema.org type, from JSON-LD and microdata."""
    tree = LexborHTMLParser(html)
    found: dict[str, list[Record]] = {}
    for script in tree.css('script[type="application/ld+json"]'):
        raw = re.sub(r"[\x00-\x1f]", " ", script.text() or "")
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        for node in _walk(data):
            for t in _types(node):
                if t in ("ItemList", "OfferCatalog"):
                    found.setdefault(t, []).extend(_list_records(node, base))
                else:
                    found.setdefault(t, []).append(_jsonld_record(node, base))
    for scope in tree.css("[itemscope][itemtype]"):
        itemtype = (scope.attributes.get("itemtype") or "").rsplit("/", 1)[-1].strip()
        if not itemtype:
            continue
        rec = Record()
        for prop in scope.css("[itemprop]"):
            key = prop.attributes.get("itemprop") or ""
            owner = _owner(prop)
            own = owner is not None and owner.mem_id == scope.mem_id
            # a price may sit in a nested Offer (itemprop="offers" itemscope)
            if not own and key not in ("price", "lowPrice"):
                continue
            value = _prop_value(prop)
            if key in ("name", "title", "headline") and not rec.name:
                # the shown name (or a link's title), not a link's href
                rec.name = (
                    prop.attributes.get("content")
                    or _text(prop)
                    or (prop.attributes.get("title") or "")
                )
            elif key in ("price", "lowPrice") and not rec.price:
                rec.price = value
            elif key == "url" and not rec.url:
                rec.url = urljoin(base, value)
        found.setdefault(itemtype, []).append(rec)
    return found


def _list_records(node: dict[str, Any], base: str) -> list[Record]:
    out = []
    elements = node.get("itemListElement")
    for el in elements if isinstance(elements, list) else []:
        if not isinstance(el, dict):
            continue
        inner = el.get("item")
        item: dict[str, Any] = inner if isinstance(inner, dict) else el
        r = _jsonld_record(item, base)
        if not r.url and isinstance(el.get("item"), str):
            r.url = urljoin(base, el["item"])
        if not r.url and el.get("url"):
            r.url = urljoin(base, _str(el["url"]))
        if r.name or r.url:
            out.append(r)
    return out


def _owner(node: LexborNode) -> LexborNode | None:
    parent = node.parent
    while parent is not None:
        if "itemscope" in parent.attributes:
            return parent
        parent = parent.parent
    return None


def _prop_value(node: LexborNode) -> str:
    for attr in ("content", "href", "src", "datetime", "value"):
        v = node.attributes.get(attr)
        if v:
            return v.strip()
    return _text(node)[:200]


# -- embedded state ------------------------------------------------------------------------------


def _records_in_json(data: Any) -> list[Record]:
    """The largest list of objects that carry a name: the records of a state blob."""
    best: list[Record] = []
    stack = [data]
    seen = 0
    while stack and seen < 200_000:
        value = stack.pop()
        seen += 1
        if isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            dicts = [v for v in value if isinstance(v, dict)]
            if len(dicts) >= 2:
                recs = [_dict_record(d) for d in dicts]
                recs = [r for r in recs if r.name]
                if len(recs) > len(best) and len(recs) >= max(2, len(dicts) // 2):
                    best = recs
            stack.extend(value)
    return best


_NAME_KEY = re.compile(r"^[a-z]+(?:_name|_title|Name|Title)$")
_NOT_A_RECORD_NAME = re.compile(
    r"^(?:first|last|middle|full|user|file|class|host|domain|font|icon|image|key|type|field"
    r"|event|component|template|layout|route|page|site|store|shop|brand|category|vendor"
    r"|company|author|seo|meta|og)(?:_?name|_?title|Name|Title)$",
    re.IGNORECASE,
)


def _name_of(d: dict[str, Any]) -> str:
    """The record's name: a usual name key, else a key such as ``product_name`` or
    ``productTitle`` (people's, files' and layout names are not a record's name)."""
    name = next((_str(d[k]) for k in NAME_KEYS if k in d and _str(d[k])), "")
    if name:
        return name
    for key, value in d.items():
        if isinstance(key, str) and _NAME_KEY.match(key) and not _NOT_A_RECORD_NAME.match(key):
            text = _str(value)
            if text and not text.isdigit():
                return text
    return ""


def _dict_record(d: dict[str, Any]) -> Record:
    name = _name_of(d)
    price = ""
    for k in PRICE_KEYS:
        if k in d:
            price = _str(d[k])
            if not price and isinstance(d[k], dict):
                price = _str(d[k].get("amount") or d[k].get("value"))
            if price:
                break
    if not price and isinstance(d.get("priceRange"), dict):
        price = _str((d["priceRange"].get("minVariantPrice") or {}).get("amount"))
    url = next(
        (
            _str(d[k])
            for k in (*URL_KEYS, "slug", "handle", "path", "_path")
            if k in d and _str(d[k])
        ),
        "",
    )
    if len(name) > 200:
        name = ""
    return Record(name, price, url)


def _single_record(data: Any) -> list[Record]:
    """A detail page's state holds one object: the first with a name and a price or URL."""
    stack = [data]
    seen = 0
    while stack and seen < 100_000:
        value = stack.pop(0)
        seen += 1
        if isinstance(value, dict):
            r = _dict_record(value)
            if r.name and (r.price or r.url):
                return [r]
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return []


_DEVALUE_WRAPPERS = frozenset({"Reactive", "ShallowReactive", "Ref", "ShallowRef", "Raw"})


def devalue(payload: Any, limit: int = 200_000) -> Any:
    """Decode a Nuxt 3 payload (``__NUXT_DATA__``, devalue's flat array): every number
    inside an object or a list is the index of its value, so a record read without
    decoding has index numbers for names."""
    if not isinstance(payload, list) or not payload:
        return payload
    budget = [limit]
    cache: dict[int, Any] = {}

    def get(index: Any, depth: int) -> Any:
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            return None
        if index >= len(payload) or depth > 60 or budget[0] <= 0:
            return None
        if index in cache:
            return cache[index]
        budget[0] -= 1
        value = payload[index]
        out: Any
        if isinstance(value, dict):
            out = {k: get(v, depth + 1) for k, v in value.items()}
        elif isinstance(value, list):
            head = value[0] if value else None
            if isinstance(head, str):
                if head in _DEVALUE_WRAPPERS and len(value) > 1:
                    out = get(value[1], depth + 1)
                elif head in ("Set", "Map"):
                    out = [get(v, depth + 1) for v in value[1:]]
                elif head == "Date" and len(value) > 1:
                    out = value[1]
                else:
                    out = None
            else:
                out = [get(v, depth + 1) for v in value]
        else:
            out = value
        cache[index] = out
        return out

    return get(0, 0)


_IN_ATTRIBUTE = re.compile(r"(?P<tag>[\w-]+)(?:#(?P<id>.+?))?\[(?P<name>[^\]]+)\]")
_JS_LITERAL = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'", re.DOTALL)
_JS_ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|(.))", re.DOTALL)
_JS_LETTER = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "\n": ""}
READ_BEFORE = ("script", "window.", "self.")
"""Places read since the first battle. What was added on 26 Dec 2026 (an attribute, a call, a
variable, a string) holds sliders and widgets more often: ``judge.another_list``."""
MAX_PLACES = 50
"""Values read per script and name; a page with more is hostile."""


def _js_text(literal: str) -> str:
    """What a JavaScript string literal says."""

    def said(m: re.Match[str]) -> str:
        code = m.group(1) or m.group(2)
        return chr(int(code, 16)) if code else _JS_LETTER.get(m.group(3), m.group(3))

    text = _JS_ESCAPE.sub(said, literal[1:-1])
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _astro(value: Any) -> Any:
    """Astro writes a prop as ``[0, value]`` and a list as ``[1, [prop, ...]]``."""
    if isinstance(value, dict):
        return {k: _astro(v) for k, v in value.items()}
    if isinstance(value, list) and len(value) == 2 and isinstance(value[0], int):
        kind, inner = value
        if kind == 1 and isinstance(inner, list):
            return [_astro(v) for v in inner]
        return _astro(inner) if isinstance(inner, dict) else inner
    return value


def _is_named(script: LexborNode, place: str) -> bool:
    """``script#state``, or for one without an id ``script[data-state]``, ``script[type=…]``."""
    if name := script.attributes.get("id"):
        return place == f"script#{name}"
    said = place.removeprefix("script[").removesuffix("]")
    kind = (script.attributes.get("type") or "").lower()
    return said in script.attributes or said.lower() == f"type={kind}"


def _values_at(tree: LexborHTMLParser, place: str) -> Iterator[Any]:
    """The JSON at a place as a plan names it: ``script#state``, ``div[data-items]``,
    ``var data``, ``shop.start`` (a call), ``JSON.parse`` or the name its result is given to."""
    decoder = json.JSONDecoder()
    if place.startswith("script"):
        for script in filter(lambda node: _is_named(node, place), tree.css("script")):
            try:  # as the tool reads it: what stands behind the value does not matter
                value = decoder.raw_decode((script.text() or "").lstrip())[0]
            except (ValueError, RecursionError):
                continue
            yield devalue(value) if place == "script#__NUXT_DATA__" else value
        return
    if place.startswith("self.__next_f"):
        yield from filter(None, (_flight_json(s.text() or "") for s in tree.css("script")))
        return
    if m := _IN_ATTRIBUTE.fullmatch(place):
        for node in tree.css(m["tag"]):
            text = (node.attributes.get(m["name"]) or "").strip()
            if text[:1] not in ("{", "[") or (m["id"] and node.attributes.get("id") != m["id"]):
                continue
            try:
                value = decoder.raw_decode(text)[0]
                yield _astro(value) if m["tag"] == "astro-island" else value
            except (ValueError, RecursionError):
                continue
        return
    name = r"(?<![\w$.])" + r"\s+".join(re.escape(word) for word in place.split())
    written = re.compile(name + r"\s*(?:=|\()\s*(?=[{\[])")
    parse = r"JSON\.parse\(\s*(?=[\"'])"
    parsed = re.compile(parse if place == "JSON.parse" else name + r"\s*=\s*" + parse)
    for script in tree.css("script"):
        text = script.text() or ""
        for _, m in zip(range(MAX_PLACES), written.finditer(text), strict=False):
            try:
                yield decoder.raw_decode(text, m.end())[0]
            except (ValueError, RecursionError):
                continue
        for _, m in zip(range(MAX_PLACES), parsed.finditer(text), strict=False):
            if literal := _JS_LITERAL.match(text, m.end()):
                try:
                    yield json.loads(_js_text(literal.group(0)))
                except (ValueError, RecursionError):
                    continue


def embedded(html: str, place: str = "") -> list[Record]:
    """Records in inline JSON state (__NEXT_DATA__, Nuxt, JSON scripts, and any JSON value
    assigned to a window global). ``place``: where the plan says the data stands. Where JSON
    can be read at that place, nothing else is: a list elsewhere on the page says nothing for
    the plan. Only a place that this reader cannot read (a script that builds its state)
    leaves the whole page to look in."""
    tree = LexborHTMLParser(html)
    best: list[Record] = []
    if values := list(_values_at(tree, place)) if place else []:
        return max((_records_in_json(v) or _single_record(v) for v in values), key=len)
    for script in tree.css("script"):
        t = (script.attributes.get("type") or "").lower()
        sid = script.attributes.get("id") or ""
        text = script.text() or ""
        data: Any = None
        if t in ("application/json", "text/json") or sid in ("__NEXT_DATA__", "__NUXT_DATA__"):
            try:
                data = json.loads(text)
            except (ValueError, RecursionError):
                continue
            if sid == "__NUXT_DATA__":
                data = devalue(data)
        elif "self.__next_f.push" in text:
            data = _flight_json(text)
        elif t != "application/ld+json":
            # any JSON object or array assigned to a window global (any framework's state)
            for m in re.finditer(r"\bwindow\.[A-Za-z_$][\w$]*\s*=\s*(?=[{\[])", text):
                try:
                    state = json.JSONDecoder().raw_decode(text[m.end() :])[0]
                except (ValueError, RecursionError):
                    continue
                found = _records_in_json(state) or _single_record(state)
                if len(found) > len(best):
                    best = found
            continue
        if data is None or t == "application/ld+json":
            continue
        recs = _records_in_json(data) or _single_record(data)
        if len(recs) > len(best):
            best = recs
    return best


def _flight_json(text: str) -> Any:
    chunks = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,\s*"((?:[^"\\]|\\.)*)"\]\)', text):
        try:
            chunks.append(json.loads(f'"{m.group(1)}"'))
        except ValueError:
            continue
    out = []
    for line in "".join(chunks).splitlines():
        _, _, payload = line.partition(":")
        if payload[:1] in "[{":
            try:
                out.append(json.loads(payload))
            except ValueError:
                continue
    return out


# -- repeated items in a page ------------------------------------------------------------------

_SKIP = re.compile(
    r"nav|menu|footer|header|breadcrumb|pagination|pager|social|cookie|lang"
    r"|(?<![a-z])reviews?(?![a-z])|testimonial",
    re.IGNORECASE,
)
"""Page chrome and widgets beside the records: a reviews or testimonials carousel lists
what customers wrote, not the page's records."""


def _text(node: LexborNode) -> str:
    """The node's text with a space between child nodes (``text(strip=True)`` glues them)."""
    return " ".join(node.text(separator=" ", strip=True).split())


def _signature(node: LexborNode) -> str:
    cls = " ".join(sorted((node.attributes.get("class") or "").split()[:3]))
    return f"{node.tag}.{cls}"


def _inside_chrome(node: LexborNode) -> bool:
    current: LexborNode | None = node
    depth = 0
    while current is not None and depth < 12:
        if current.tag in ("nav", "header", "footer"):
            return True
        if _SKIP.search(
            (current.attributes.get("class") or "") + " " + (current.attributes.get("id") or "")
        ):
            return True
        current = current.parent
        depth += 1
    return False


def repeated_items(html: str, base: str) -> list[Record]:
    """The page's main list: the largest group of sibling elements of one kind that each
    hold a link with text (product cards, job rows, article teasers, table rows)."""
    tree = LexborHTMLParser(html)
    body = tree.body
    if body is None:
        return []
    groups: dict[tuple[int, str], list[LexborNode]] = {}
    for anchor in body.css("a[href]"):
        text = _text(anchor)
        if not 3 <= len(text) <= 150:
            continue
        # climb to the element that is one of several like it under the same parent
        node: LexborNode | None = anchor
        for _ in range(6):
            if node is None or node.parent is None:
                break
            parent = node.parent
            sig = _signature(node)
            siblings = [c for c in parent.iter() if _signature(c) == sig]
            if len(siblings) >= 3:
                members = groups.setdefault((parent.mem_id, sig), [])
                if all(m.mem_id != node.mem_id for m in members):
                    members.append(node)
                break
            node = parent
    best: list[Record] = []
    best_score = 0.0
    for members in groups.values():
        if len(members) < 3 or _inside_chrome(members[0]):
            continue
        recs = [_item_record(m, base) for m in members]
        recs = [r for r in recs if r.name]
        if len(recs) < 3:
            continue
        names = Counter(r.name for r in recs)
        if names.most_common(1)[0][1] > len(recs) // 2:
            continue  # "Read more" x 20 is not a list of records
        score = len(recs) * (1.5 if any(r.price for r in recs) else 1.0)
        score *= min(2.0, sum(len(r.name) for r in recs) / len(recs) / 10)
        if score > best_score:
            best, best_score = recs, score
    return best


def shown_items(items: list[Record], text_norm: str) -> list[Record]:
    """The rendered page's list as a reader sees it: a list whose names are not in the
    rendered text (a grid of logos named only in their title or alt attributes, a hidden
    menu) is not the page's records."""
    shown = [r for r in items if present(r.name, text_norm)]
    return items if len(shown) * 2 >= len(items) and len(shown) >= 3 else []


def _item_record(node: LexborNode, base: str) -> Record:
    heading = node.css_first("h1, h2, h3, h4, h5, [itemprop=name], [class*=title], [class*=name]")
    anchors = [a for a in node.css("a[href]") if 3 <= len(_text(a)) <= 150]
    if node.tag == "a" and 3 <= len(_text(node)) <= 150:
        anchors = [node, *anchors]
    name = ""
    if heading is not None:
        name = _text(heading)
    if PRICE.fullmatch(name.strip()) or re.fullmatch(r"[\d\s.,$€£%-]*", name):
        name = ""  # a price or a number in a heading is not the record's name
    for anchor in anchors:
        if name:
            break
        text = _text(anchor) or (anchor.attributes.get("title") or "")
        if not PRICE.fullmatch(text.strip()):
            name = text
    if not anchors and node.tag != "a":
        return Record()
    href = (anchors[0] if anchors else node).attributes.get("href") or ""
    text = node.text(separator=" ", strip=True)
    price = PRICE.search(text)
    return Record(name[:150], price.group(0) if price else "", urljoin(base, href))


def visible_text(html: str) -> str:
    tree = LexborHTMLParser(html)
    for node in tree.css("script, style, noscript, template, svg"):
        node.decompose()
    body = tree.body
    return body.text(separator=" ", strip=True) if body is not None else ""


def present(value: str, haystack_norm: str) -> bool:
    """Whether a record value appears in a normalized text; a long name may be shown cut
    short ("Asus VivoBook X4..."), so its first 16 characters, to a word, also count."""
    v = norm(value)
    if len(v) < 3:
        return False
    if v in haystack_norm:
        return True
    if len(v) > 24:
        head = v[:16].rsplit(" ", 1)[0]
        return len(head) >= 10 and head in haystack_norm
    return False


def text_share(shown: str, raw_norm: str) -> tuple[float, int]:
    """Share of the rendered page's text lines (20+ characters) found in the raw page."""
    lines = [line for line in shown.splitlines() if len(line.strip()) >= 20][:60]
    if not lines:
        return 0.0, 0
    hits = sum(present(line, raw_norm) for line in lines)
    return hits / len(lines), len(lines)


def pagination_pages(html: str) -> int | None:
    """The highest page number linked from a listing page (?page=N, /page/N, page-N)."""
    numbers = [
        int(m)
        for m in re.findall(
            r"""href=["'][^"']*?(?:[?&](?:page|p|pg)=|/page/|page-)(\d{1,5})(?:[^\d"'][^"']*)?["']""",
            html,
            re.IGNORECASE,
        )
    ]
    of = re.search(r"\bpage\s+\d+\s+of\s+(\d{1,5})\b", html, re.IGNORECASE)
    if of:
        numbers.append(int(of.group(1)))
    return max(numbers) if numbers else None
