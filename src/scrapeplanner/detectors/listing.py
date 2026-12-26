"""Where are the page's records: in the raw HTML, or in a container a script fills?

Text alone does not answer it: a page can bring its menu, its headings and its footer from
the server and draw the very list a reader came for. So this looks for the records
themselves: elements that repeat (cards, rows, tiles), each with a link and a second field
such as a price or a date; the empty element where a script puts them; and how the list
goes on after this page.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import pairwise
from urllib.parse import parse_qsl, urlsplit

from selectolax.lexbor import LexborHTMLParser, LexborNode

from scrapeplanner.html import HtmlDoc
from scrapeplanner.models import ListingReport

MAX_ELEMENTS = 60_000
"""Elements read per page; the first of a page this large hold its list."""
MAX_CHILDREN = 5_000
"""Children read per element, so that a list of 70,000 cards leaves room for what is in them."""
MAX_TEMPLATES = 200
MIN_RECORDS = 3
"""Fewer repeated elements than this are no list."""
MIN_ALIKE = 5
"""The same for elements that only their shape makes records."""
FEW_RECORDS = 9
"""Up to this many can be teasers above a list that a script draws."""
ARTICLE_CHARS = 800
"""Running text of this length in one place is a record of its own: an article."""

_SKIP = frozenset(
    (
        *("script", "style", "noscript", "template", "svg", "head", "select", "datalist"),
        *("iframe", "object", "canvas", "video", "audio", "title", "meta", "link"),
    )
)
_RECORD_TAGS = frozenset(
    ("li", "div", "article", "section", "tr", "a", "figure", "dl", "tbody", "details", "ul")
)
_CHROME_TAGS = frozenset(("nav", "footer", "aside"))
_CHROME_ROLES = frozenset(("navigation", "contentinfo", "banner", "menu", "menubar", "search"))
_CHROME_NAMES = frozenset(
    (
        *("nav", "navbar", "navigation", "menu", "megamenu", "footer", "breadcrumb"),
        *("breadcrumbs", "pagination", "pager", "sidebar", "cookie", "cookies", "consent"),
        *("cookieconsent", "cookiebar", "cookiebanner", "cookienotice", "cookielaw", "gdpr"),
        *("onetrust", "usercentrics", "didomi", "cybotcookiebotdialog", "iubenda", "topbar"),
    )
)
_HEADER_NAMES = frozenset(("header", "masthead", "announcement", "topbar"))
"""Names of the site's own header, when they stand near the top of the page's tree: a card
has a "header" too."""
HEADER_DEPTH = 4
HEADER_CHARS = 600
"""More than this under such a name is a page that only mentions its header."""
MIN_FIELDS = 3
"""So many labels, each with its value, are a record's own fields; one less is a weak sign."""
_CURRENCY = (
    r"(?:(?:US|CA|AU|NZ|HK|A|C|S|R)?\$|[€£¥₹₽₩₺₫฿₴₪₦₱]|z[łl]|K[čc]|Ft|lei|лв|руб|грн|円|元|원|"
    r"ر\.س|د\.إ|ج\.م|ريال|درهم|جنيه|रु|Rs\.?|kr|"
    r"EUR|USD|GBP|CHF|PLN|SEK|NOK|DKK|CZK|HUF|RON|INR|JPY|CNY|RMB|RUB|BRL|AED|SAR|TRY|UAH|"
    r"AUD|CAD|NZD|SGD|HKD|KRW|MXN|ZAR|ILS|EGP|MAD)"
)
_PRICE = re.compile(rf"{_CURRENCY}\s{{0,2}}\d|\d[\d.,'\s]{{0,12}}{_CURRENCY}(?![^\W\d_])")
_DATE = re.compile(
    r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b|\d{4}\s?年\s?\d{1,2}\s?月|"
    r"\b\d{1,2}(?:st|nd|rd|th|\.)?\s+[^\W\d_]{3,9}\.?,?\s+\d{4}\b|"
    r"\b[^\W\d_]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b"
)
_ID_ATTRS = ("itemscope", "data-product-id", "data-id", "data-sku", "data-item-id", "data-asin")
_VALUE_NAMES = frozenset(("price", "prices", "amount", "cost", "stock", "availability", "salary"))

_WORDS = re.compile(r"[a-z]+|\d+")
_HOLDER = frozenset(
    (
        *("list", "lists", "listing", "listings", "result", "results", "product", "products"),
        *("item", "items", "grid", "catalog", "catalogue", "collection", "feed", "cards"),
        *("jobs", "vacancies", "positions", "articles", "posts", "offers", "properties"),
        *("events", "tiles", "rows", "table", "entries", "records", "hits", "gallery"),
    )
)
"""Names of an element that is made to hold a list."""
_ROOTS = frozenset(("content", "main", "app", "root", "outlet", "next", "nuxt", "gatsby", "svelte"))
"""Names of an element that is made to hold the whole page."""
_NOT_HOLDER = frozenset(
    (
        *("modal", "modals", "toast", "toasts", "cart", "minicart", "drawer", "cookie"),
        *("cookies", "consent", "chat", "ad", "ads", "banner", "popup", "overlay", "captcha"),
        *("recaptcha", "map", "tooltip", "notification", "notifications", "alert", "alerts"),
        *("newsletter", "recommendations", "recommended", "related", "recently", "viewed"),
        *("wishlist", "social", "share", "menu", "nav", "navigation", "breadcrumb", "header"),
        *("breadcrumbs", "pagination", "pager", "filter", "filters", "facets", "suggestions"),
        *("autocomplete", "comments", "reviews", "footer", "hero", "video", "player", "portal"),
        *("dialog", "announcer", "announcement", "icon", "icons", "sprite", "clearfix", "bar"),
        *("divider", "spacer", "arrow", "badge", "badges", "sentinel", "more", "count"),
        *("similar", "upsell", "upsells", "crosssell", "recommendation", "suggested"),
    )
)
_WAITING_NAMES = frozenset(("skeleton", "skeletons", "loading", "loader", "spinner", "shimmer"))
_WAITING_TEXT = re.compile(
    r"^\W*(?:loading|please wait|one moment|wird geladen|l[äa]dt|bitte warten|chargement|"
    r"cargando|caricamento|carregando|a carregar|laden|[łl]adowanie|wczytywanie|загрузка|"
    r"подождите|جار[ٍي]? ?(?:ال)?تحميل|読み込み中|ロード中|加载中|載入中|正在加载|लोड)",
    re.IGNORECASE,
)

_MORE_TEXT = re.compile(
    r"^\W*(?:(?:load|show|view|see) (?:\d+ )?more|more (?:results|items|products)|"
    r"mehr (?:laden|anzeigen|zeigen)|weitere (?:laden|anzeigen)|"
    r"(?:afficher|voir|charger) (?:plus|la suite)|(?:ver|cargar|mostrar) m[áa]s|"
    r"(?:mostra|carica|vedi) altr|(?:ver|carregar|mostrar) mais|meer (?:laden|tonen)|"
    r"poka[żz] wi[ęe]cej|wi[ęe]cej|za[łl]aduj|показать (?:ещ|бол)|загрузить (?:ещ|бол)|"
    r"(?:عرض|تحميل|إظهار) (?:ال)?مزيد|もっと見る|さらに(?:表示|読み込)|もっと|"
    r"(?:加载|查看|顯示|显示|載入)更多|और (?:देखें|दिखाएं|लोड))",
    re.IGNORECASE,
)
_MORE_NAMES = re.compile(
    r"(?:load|show|view)[-_]?more|infinite|endless|(?:^|[\s_-])sentinel|lazy[-_]?load[-_]?list",
    re.IGNORECASE,
)
_MORE_ATTRS = re.compile(
    r"^data-(?:next|next-url|next-page|offset|cursor|infinite|load-more|page-url|more-url)$"
)
_PAGE_KEYS = frozenset(("page", "p", "pg", "paged", "pagenumber", "page_no", "pageno", "seite"))
_OFFSET_KEYS = frozenset(("offset", "start", "from", "skip", "first"))
_NUMBER = re.compile(r"[0-9]{1,9}")
_CURSOR_KEYS = frozenset(("cursor", "after", "since", "next", "token", "page_token"))
_PAGE_PATH = re.compile(
    r"/(?:page|seite|pagina|strona)[/_-]?([0-9]{1,6})(?:\.[a-z]{2,5})?/?$", re.IGNORECASE
)
_NEXT_TEXT = re.compile(
    r"^\W*(?:next|weiter|n[äa]chste|suivant|page suivante|siguiente|p[áa]gina siguiente|"
    r"successiv|pr[óo]xim|volgende|nast[ęe]pn|следующ|далее|вперёд|التالي|الصفحة التالية|"
    r"次|下一页|下一頁|अगल)|^\s*[›»→>]{1,2}\s*$",
    re.IGNORECASE,
)

_GOES_WITH = re.compile(
    r"\b(?:related|similar|(?:may|might|you.ll) (?:also )?(?:like|love)|"
    r"also (?:like|bought|viewed)|recommended|recently viewed|more from|more like|goes well|"
    r"others)\b|[äa]hnliche|das k[öo]nnte|auch interessant|verwandte|dazu passt|similaires|"
    r"vous aimerez|relacionad|similares|tambi[ée]n te|tamb[ée]m|correlat|simili\b|potrebbe|"
    r"gerelateerd|vergelijkbare|podobne|powi[ąa]zane|похож|также|связанн|ذات صلة|مشابه|関連|"
    r"おすすめ|相关|相關|推荐|推薦|猜你喜欢|संबंधित|मिलते",
    re.IGNORECASE,
)
"""The heading of cards that go with the one record above them."""

_FETCH = re.compile(
    r"""(?:fetch|axios(?:\.get)?|\$\.(?:get|getJSON|ajax)|\.open)\s*\(\s*(?:["']GET["']\s*,\s*)?"""
    r"""["'`]([^"'`\s$]{2,300})["'`$]""",
    re.IGNORECASE,
)
_API_ATTRS = re.compile(r"^data-(?:api|api-url|endpoint|source|src-json|url|feed|json-url)$")
_API_LIKE = re.compile(r"/(?:api|ajax|graphql|rest|data|search|json)\b|\.json\b|[?&]format=json")
_NOT_DATA = re.compile(
    r"/(?:api/)?(?:\w+[-_])?(?:cart|basket|session|auth|login|logout|token|csrf|account|me|consent|"
    r"cookies?|track|tracking|analytics|collect|beacon|logs?|events?/track|config|settings|"
    r"newsletter|wish\w*|favou?rites?|notifications?|locales?|i18n|translations?|geo|currency|"
    r"captcha|count|ping|health|status)(?:[/?.]|$)",
    re.IGNORECASE,
)
"""What a page asks for beside its records: the basket, the visitor, the settings."""
_QUOTED = re.compile(r"""["'`]#?([\w-]{1,80})""")
"""The names a script has in quotes: ``getElementById("list")``, ``$("#list")``."""
_WRITES = re.compile(
    r"innerHTML|appendChild|\.append\(|insertAdjacent|textContent|render\(|mount\("
)


@dataclass(slots=True)
class El:
    """One element with what is inside it, summed up from its children."""

    tag: str
    attrs: dict[str, str | None]
    parent: El | None
    children: list[El] = field(default_factory=list)
    own: str = ""
    chars: int = 0
    pieces: int = 0
    """Separate pieces of text."""
    links: list[str] = field(default_factory=list)
    """The first links inside, as written."""
    head: str = ""
    """The first 120 characters."""
    image: bool = False
    price: bool = False
    date: bool = False
    chrome: bool = False
    """Navigation, a footer, a cookie notice: never the records."""
    inputs: int = 0
    title: bool = False
    """The page's own heading is in it."""
    core: bool = False
    """The page's own heading or its main part is in it: not a menu, whatever its name."""
    hollow: bool = False
    """It holds a place for a price or a stock, and nothing is in it."""
    at: int = MAX_ELEMENTS
    """Its place in the page, from the top."""

    @property
    def names(self) -> set[str]:
        text = f"{self.attrs.get('id') or ''} {self.attrs.get('class') or ''}"
        if "-" in self.tag:  # <product-list>, <live-price>: a custom element says what it is
            text += f" {self.tag}"
        parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower()
        return set(_WORDS.findall(parts))

    @property
    def label(self) -> str:
        """A short CSS selector for the reader."""
        if name := (self.attrs.get("id") or "").split():
            return f"{self.tag}#{name[0][:40]}"
        if name := (self.attrs.get("class") or "").split():
            return f"{self.tag}.{name[0][:40]}"
        return self.tag


def _element(node: LexborNode, parent: El | None) -> El:
    return El(node.tag or "", dict(node.attributes), parent)


def build(root: LexborNode | None) -> tuple[El, list[El]]:
    """The elements under ``root`` in page order, with their sums. No recursion: the depth
    of a page is the site's choice."""
    top = El("body", dict(root.attributes) if root is not None else {}, None)
    order = [top]
    stack: list[tuple[LexborNode, El]] = [(root, top)] if root is not None else []
    place = 0
    while stack and len(order) < MAX_ELEMENTS:
        node, element = stack.pop()
        element.at = place
        place += 1
        texts = []
        inner: list[tuple[LexborNode, El]] = []
        for child in node.iter(include_text=True):
            tag = child.tag or ""
            if tag == "-text":
                if text := " ".join((child.text(deep=False) or "").split()):
                    texts.append(text)
            elif len(inner) >= MAX_CHILDREN:
                break
            elif tag and not tag.startswith("-") and tag not in _SKIP:
                made = _element(child, element)
                element.children.append(made)
                order.append(made)
                inner.append((child, made))
        element.own = " ".join(texts)[:2000]
        element.pieces = len(texts)
        element.chars = sum(map(len, texts))
        stack.extend(reversed(inner))
    for element in reversed(order):  # children before their parents
        _sum_up(element)
    return top, order


def _sum_up(element: El) -> None:
    attrs, tag = element.attrs, element.tag
    heads = [element.own[:120]] if element.own else []
    if tag == "a" and (href := (attrs.get("href") or "").strip()):
        element.links.append(href)
    element.image = tag in ("img", "picture")
    element.title = tag == "h1"
    element.core = tag in ("h1", "main", "article")
    element.date = tag == "time"
    element.inputs = int(tag in ("input", "textarea", "button"))
    for child in element.children:
        element.chars += child.chars
        element.pieces += child.pieces
        element.image |= child.image
        element.price |= child.price
        element.date |= child.date
        element.inputs += child.inputs
        element.hollow |= child.hollow
        element.title |= child.title
        element.core |= child.core
        if len(element.links) < 40:
            element.links.extend(child.links)
        if child.head and sum(map(len, heads)) < 120:
            heads.append(child.head)
    element.head = " ".join(heads)[:120]
    if not element.chars and not element.image and not element.inputs:
        element.hollow |= bool(element.names & _VALUE_NAMES) and not attrs.get("content")
    # a price can be split over several elements: look at the short text as a whole
    text = element.head if element.chars <= 60 else element.own
    if text and any(c.isdigit() for c in text):
        element.price |= bool(_PRICE.search(text))
        element.date |= bool(_DATE.search(text))
    element.chrome = (
        tag in _CHROME_TAGS
        or (attrs.get("role") or "").lower() in _CHROME_ROLES
        or (tag == "header" and any(c.tag == "nav" for c in element.children))
        or (
            not (element.price or element.date or element.core)
            and bool(element.names & _CHROME_NAMES)
        )
        or (
            not element.core
            and element.chars <= HEADER_CHARS
            and bool(element.names & _HEADER_NAMES)
            and _depth(element) <= HEADER_DEPTH
        )
    )


def _depth(element: El) -> int:
    """How far under the top it stands; no further than it matters."""
    steps = 0
    while element.parent is not None and steps <= HEADER_DEPTH:
        element = element.parent
        steps += 1
    return steps


def outside_chrome(top: El) -> Iterator[El]:
    stack = [top]
    while stack:
        element = stack.pop()
        if element.chrome and element is not top:
            continue
        yield element
        stack.extend(reversed(element.children))


# -- the records ------------------------------------------------------------


@dataclass
class Group:
    parent: El
    members: list[El]
    alike: bool = False
    """Told by their shape only."""
    where: El | None = None
    """The element to name, when the records stand in several places."""

    @property
    def chars(self) -> int:
        return sum(member.chars for member in self.members)


def _is_record(element: El) -> bool:
    """A link or a value, and more than a menu entry has: a second field of its own."""
    if element.chars < 2:
        return False
    if element.tag == "tr":
        return _is_row(element)
    if any(name in element.attrs for name in _ID_ATTRS) and element.pieces >= 1:
        return True
    linked = bool(element.links)
    if element.price or element.date:
        return element.pieces >= 2 or linked
    if element.hollow and linked:
        return True
    if linked and element.image:
        return True
    return linked and element.pieces >= 2 and element.chars >= 20


def _is_row(row: El) -> bool:
    """A row of a table of records; "Weight | 2 kg" is a row about one record."""
    cells = [cell.tag for cell in row.children]
    if "td" not in cells:
        return False
    if row.pieces >= 3:
        return True
    return row.pieces == 2 and "th" not in cells and bool(row.links or row.price or row.date)


def _shape(element: El) -> tuple[str, ...]:
    return tuple(e.tag for e in near(element, 4))


def _of_one_class(members: list[El]) -> list[El]:
    names = Counter(m.attrs.get("class") for m in members)
    usual = names.most_common(1)[0][0]
    return [m for m in members if m.attrs.get("class") == usual]


def _alike(members: list[El]) -> list[El]:
    """Members of one class built alike, each with three pieces of text or more: records
    without a link, a price or a date, such as a list of countries with their capitals."""
    rich = [m for m in members if m.attrs.get("class") and m.pieces >= 3 and m.chars <= 1500]
    if len(rich) < 2:
        return []
    rich = _of_one_class(rich)
    shapes = Counter(_shape(m) for m in rich)
    return rich if shapes.most_common(1)[0][1] >= 0.6 * len(rich) else []


def _groups(top: El) -> list[Group]:
    """Repeated records, siblings of one kind. Rows of a grid (each with a few cards) count
    as one list of cards."""
    found: list[Group] = []
    holders: dict[int, Group] = {}
    for element in outside_chrome(top):
        if len(element.children) < 2:
            continue
        by_tag: dict[str, list[El]] = {}
        for child in element.children:
            if (child.tag in _RECORD_TAGS or "-" in child.tag) and not child.chrome:
                by_tag.setdefault(child.tag, []).append(child)
        best: Group | None = None
        if element.tag == "dl" and (terms := _priced_terms(element)):
            best = Group(element, terms)
        for members in by_tag.values():
            real = [m for m in members if m.chars or m.image]
            if members[0].tag == "tr":
                real = _one_row_each(real)
            if sum(m.title for m in real) == 1:  # the page's one product, above the others
                real = [m for m in real if not m.title]
            good = [m for m in real if _is_record(m)]
            alike = False
            if len(good) < 2 or len(good) < 0.6 * len(real):
                good, alike = _alike(real), True
            if len(good) < 2 or len(good) < 0.6 * len(real):
                continue
            if best is None or len(good) > len(best.members):
                best = Group(element, good, alike)
        if best is not None:
            holders[id(element)] = best
            found.append(best)
    merged, inner_of_rows = _same_tables(found)
    found = [g for g in found if id(g) not in inner_of_rows]
    # a group whose members each hold a group of their own is a grid of rows
    for group in found:
        inner = [
            holders[id(e)]
            for m in group.members
            for e in near(m)
            if id(e) in holders and id(holders[id(e)]) not in inner_of_rows
        ]
        spread = len({id(_top_member(g.parent, group)) for g in inner})
        whole = [m for g in inner for m in g.members if g.alike or _is_whole(m)]
        if spread >= 0.6 * len(group.members) and len(whole) >= 2 * len(group.members):
            distinct = {(c.links or [c.head])[0] for c in whole}
            if len(distinct) >= 0.8 * len(whole):
                if alike := all(g.alike for g in inner):
                    whole = _of_one_class(whole)
                merged.append(Group(group.parent, whole, alike))
                inner_of_rows |= {id(g) for g in inner} | {id(group)}
    lists = merged + [g for g in found if id(g) not in inner_of_rows]
    return [Group(g.parent, cards) if (cards := _in_boxes(g)) else g for g in lists]


def _in_boxes(group: Group) -> list[El]:
    """The records of a list whose members only sort them: a day with its events, a letter
    with its names. Such a box has no link and no price of its own."""
    boxes = group.members
    if group.alike or boxes[0].tag in ("tr", "dt"):
        return []
    kinds: dict[tuple[str, str], list[El]] = {}
    held: Counter[tuple[str, str]] = Counter()
    for box in boxes:
        own: set[tuple[str, str]] = set()
        for element in near(box, 5):
            if element is box or element.tag not in _RECORD_TAGS:
                continue
            kind = element.tag, str(element.attrs.get("class") or "")
            if _is_whole(element) and _is_record(element):
                kinds.setdefault(kind, []).append(element)
                own.add(kind)
        held.update(own)
    for kind, cards in kinds.items():  # the outermost first
        if held[kind] < 0.8 * len(boxes) or len(cards) < 1.3 * len(boxes):
            continue
        links = {link for card in cards for link in card.links}
        sorts = sum(
            links.issuperset(box.links) and (not box.price or any(c.price for c in cards))
            for box in boxes
        )
        distinct = {(c.links or [c.head])[0] for c in cards}
        if sorts >= 0.8 * len(boxes) and len(distinct) >= 0.8 * len(cards):
            return cards
    return []


# -- a selector that finds what was counted --------------------------------

_PLAIN_NAME = re.compile(r"-?[A-Za-z_\u0080-\uffff][\w-]*")
MAX_SELECTORS = 24


def _name(sign: str, name: str) -> str:
    """``#id`` or ``.class`` as CSS takes it: ``md:flex`` is written ``md\\:flex``."""
    if _PLAIN_NAME.fullmatch(name):
        return f"{sign}{name}"
    escaped = re.sub(r"([^\w-])", r"\\\1", name)
    if escaped[:1].isdigit():
        escaped = f"\\3{escaped[0]} {escaped[1:]}"
    return f"{sign}{escaped}"


def _matches(doc: HtmlDoc, selector: str) -> int:
    try:
        return len(doc.tree.css(selector))
    except Exception:  # the parser raises its own error for a name it does not take
        return 0


def _selector(doc: HtmlDoc, group: Group) -> str:
    """The CSS selector for the records: the first that matches as many elements as were
    counted, else the one that comes nearest."""
    members = group.members
    tag = Counter(m.tag for m in members).most_common(1)[0][0]
    classes = Counter(
        name for m in members for name in dict.fromkeys((m.attrs.get("class") or "").split())
    )
    shared = [name for name, times in classes.items() if times >= 0.9 * len(members)][:4]
    kinds = [f"{tag}{_name('.', name)}" for name in shared] or [tag]
    places: list[str] = []
    place: El | None = group.where or group.parent
    while place is not None and len(places) < 4:
        names = (place.attrs.get("id") or "").split()[:1]
        if names:
            places.append(f"{place.tag}{_name('#', names[0])}")
        elif classed := (place.attrs.get("class") or "").split():
            places.append(f"{place.tag}{_name('.', classed[0])}")
        elif not places:
            places.append(place.tag)
        place = place.parent
    tries = [f"{places[0]} > {kind}" for kind in kinds]
    tries += [f"{places[0]} {kind}" for kind in kinds] + (kinds if shared else [])
    tries += [f"{place} {places[0]} > {kind}" for place in places[1:] for kind in kinds[:1]]
    tries += [f"{place} {kind}" for place in places[1:] for kind in kinds]
    best: tuple[int, str] | None = None
    for text in dict.fromkeys(tries[:MAX_SELECTORS]):
        count = _matches(doc, text)
        if count == len(members):
            return text
        off = count - len(members) if count > len(members) else 2 * (len(members) - count)
        if count and (best is None or off < best[0]):
            best = off, text
    return best[1] if best else tries[0]


def _priced_terms(element: El) -> list[El]:
    """The entries of a price list written as ``<dl>``: a term, and what it costs."""
    terms = [c for c in element.children if c.tag == "dt" and c.chars]
    said = [c for c in element.children if c.tag == "dd"]
    priced = sum(c.price or c.date for c in said)
    if len(terms) < MIN_ALIKE or len(said) < len(terms) or priced < 0.8 * len(terms):
        return []
    return terms


def _one_row_each(rows: list[El]) -> list[El]:
    """One table row per record. Left out: a row of one wide cell (a heading between the
    rows, or the folded details of the row above) and the second row of a record that takes
    two, such as a title and the line with its points under it."""
    rows = [r for r in rows if any(c.tag == "td" for c in r.children) and not _wide(r)]
    if len(rows) < 2 * MIN_RECORDS:
        return rows
    first, second = _usual_cells(rows[0::2]), _usual_cells(rows[1::2])
    if first is None or second is None or first == second:
        return rows
    halves = rows[0::2], rows[1::2]
    return max(halves, key=lambda half: sum(r.chars for r in half if r.links))


def _wide(row: El) -> bool:
    cells = [c for c in row.children if c.tag == "td"]
    return len(cells) == 1 and (cells[0].attrs.get("colspan") or "1") not in ("0", "1")


def _usual_cells(rows: list[El]) -> tuple[object, ...] | None:
    """How the rows are built (which cells hold a link, how wide each is), where most of
    them are built alike."""
    built = Counter(
        tuple((bool(c.links), c.attrs.get("colspan")) for c in r.children) for r in rows
    )
    shape, count = built.most_common(1)[0]
    return shape if count >= 0.8 * len(rows) else None


def _columns(group: Group) -> tuple[str, ...]:
    """The column headings of the table that a group of rows stands in."""
    table: El | None = group.parent
    while table is not None and table.tag != "table":
        table = table.parent
    if table is None or group.members[0].tag != "tr":
        return ()
    for row in (e for e in near(table, 3) if e.tag == "tr"):
        heads = [c.head for c in row.children if c.tag == "th" and c.chars]
        if len(heads) >= 2 and len(heads) >= len(row.children) - 1:
            return tuple(heads)
    return ()


def _same_tables(found: list[Group]) -> tuple[list[Group], set[int]]:
    """One list cut into several tables with the same columns, such as one per district;
    and what it replaces: the tables, and the sections they stand in."""
    by_columns: dict[tuple[str, ...], list[Group]] = {}
    for group in found:
        if columns := _columns(group):
            by_columns.setdefault(columns, []).append(group)
    merged: list[Group] = []
    used: set[int] = set()
    member_of = {id(m): g for g in found for m in g.members}
    for tables in by_columns.values():
        if len(tables) < 2:
            continue
        around: dict[int, Group] = {}
        for table in tables:
            above = table.parent.parent
            for _ in range(5):
                if above is None:
                    break
                if (section := member_of.get(id(above))) is not None:
                    around[id(section)] = section
                    break
                above = above.parent
        sections = list(around.values())
        in_rows = {link for t in tables for m in t.members for link in m.links}
        if any(m.links and m.links[0] not in in_rows for g in sections for m in g.members):
            continue  # each section leads to a page of its own: the sections are the records
        rows = [m for t in tables for m in t.members]
        holder = sections[0].parent if sections else tables[0].parent
        merged.append(Group(holder, rows, where=tables[0].parent))
        used |= {id(t) for t in tables} | set(around)
    return merged, used


def _is_whole(card: El) -> bool:
    """A card, not a part of one (its name, or its price)."""
    return bool(card.links) and (card.price or card.date or card.image or card.pieces >= 2)


def near(element: El, depth: int = 3) -> Iterator[El]:
    level = [element]
    for _ in range(depth):
        yield from level
        level = [child for e in level for child in e.children]


def _top_member(element: El, group: Group) -> El:
    while element.parent is not None and element.parent is not group.parent:
        element = element.parent
    return element


def _best(groups: list[Group]) -> Group | None:
    lists = [g for g in groups if len(g.members) >= (MIN_ALIKE if g.alike else MIN_RECORDS)]
    # the longest list of the page, by what it says: ten cards beat thirty bare links
    return max(lists, key=lambda g: min(g.chars, 160 * len(g.members)), default=None)


def _hollow(group: Group) -> str | None:
    """A value every record has a place for and none has: a script fills it in."""
    seen: dict[str, list[bool]] = {}
    for member in group.members:
        for element in near(member, 6):
            for name in element.names & _VALUE_NAMES:
                blank = element.chars == 0 and not element.image and not element.inputs
                seen.setdefault(name, []).append(blank and not element.attrs.get("content"))
    for name, blanks in seen.items():
        if len(blanks) >= 0.8 * len(group.members) and all(blanks) and not group.members[0].price:
            return name
    return None


# -- where a script puts them ----------------------------------------------


def _blank(element: El) -> bool:
    if element.image or element.inputs or element.links:
        return False
    return element.chars == 0 or (element.chars <= 60 and bool(_WAITING_TEXT.search(element.head)))


FIELD_CHARS = 60
"""The words of a search field: its label and its button."""


@dataclass
class Holders:
    """Empty elements a script can fill, the outermost first."""

    table: El | None = None
    """A table with column headings and no row under them."""
    sure: El | None = None
    """Its name says that it holds a list or a page."""
    likely: El | None = None
    """It says "loading", a script names it, or its class is that of a whole page."""
    unnamed: El | None = None
    """An empty block with an id, and no other sign."""

    @property
    def holds_list(self) -> bool:
        """Its name or its headings say that it holds a list, not only a page."""
        return self.table is not None or bool(self.sure and self.sure.names & _HOLDER)


def _no_rows(table: El) -> bool:
    cells = [e for e in near(table, 4) if e.tag in ("th", "td") and e.chars]
    names = [c for c in cells if c.tag == "th"]
    if len(names) < 2 or len(names) < len(cells) - 1:
        return False
    waiting = [c for c in cells if c.tag == "td"]
    return all(map(_blank, waiting)) and len({id(c.parent) for c in names}) == 1


def _of_a_field(element: El) -> bool:
    """The spinner of a search field stands beside its input, inside the field's own form."""
    block = element.parent
    typed = block is not None and any(
        e.tag == "input" and (e.attrs.get("type") or "").lower() != "hidden" for e in block.children
    )
    while typed and block is not None and block.chars <= FIELD_CHARS:
        if block.tag == "form":
            return True
        block = block.parent
    return False


def _empty_holders(top: El, scripts: str) -> Holders:
    found = Holders()
    quoted = set(_QUOTED.findall(scripts)) if _WRITES.search(scripts) else set()
    for element in outside_chrome(top):
        if element is top or element.tag in ("a", "span", "i", "b", "p", "br", "hr", "input"):
            continue
        if element.tag == "table" and found.table is None and _no_rows(element):
            found.table = element
        if not _blank(element):
            continue
        names = element.names
        if names & _WAITING_NAMES:
            if _of_a_field(element):
                continue
        elif names & _NOT_HOLDER or element.tag == "li":  # an entry is not the list's place
            continue
        identity = element.attrs.get("id") or ""
        written = identity in quoted
        marked = (
            names & (_HOLDER | _WAITING_NAMES)
            or element.attrs.get("aria-busy") == "true"
            or element.tag == "main"
            or set(_WORDS.findall(identity.lower())) & _ROOTS
        )
        if marked:
            found.sure = found.sure or element
        elif names & _ROOTS or "-" in element.tag or element.chars > 0 or written:
            found.likely = found.likely or element
        elif identity and element.tag in ("div", "section", "ul", "ol", "table"):
            found.unnamed = found.unnamed or element
    return found


# -- how the list goes on ---------------------------------------------------


def _numbered(href: str) -> tuple[str, int] | None:
    """(kind, number) when the address asks for a page, an offset or a cursor."""
    try:
        parts = urlsplit(href)
        pairs = parse_qsl(parts.query)
    except ValueError:
        return None
    for key, value in pairs:
        name = key.lower().rsplit("[", 1)[-1].rstrip("]")
        number = int(value) if _NUMBER.fullmatch(value) else None
        if name in _PAGE_KEYS and number is not None:
            return "page", number
        if name in _OFFSET_KEYS and number is not None:
            return "offset", number
        if name in _CURSOR_KEYS and value:
            return "cursor", 0
    if match := _PAGE_PATH.search(parts.path):
        return "page", int(match.group(1))
    return None


_ONWARD = re.compile(
    r"^(?:page|seite|p[aá]gina|strona|next|older|after|before|cursor)(?:[_-]?\d+)?$", re.IGNORECASE
)
_FILE_END = re.compile(r"\.[a-z]{2,5}$", re.IGNORECASE)


def goes_on(target: str, here: str) -> bool:
    """The address is the next part of the same list: another query, or a number in what
    differs: /whats-on/2027/01, /list/after/x9, /lamps-2.html. The next chapter of a manual
    or the next article is a page of its own."""
    if _numbered(target):
        return True
    there, now = urlsplit(target), urlsplit(here)
    if there.path.rstrip("/") == now.path.rstrip("/"):
        return there.query != now.query
    old = _FILE_END.sub("", now.path.strip("/")).split("/")
    new = _FILE_END.sub("", there.path.strip("/")).split("/")
    same = 0
    while same < min(len(old), len(new)) and old[same] == new[same]:
        same += 1
    before = old[same] if same < len(old) else ""
    stem = re.sub(r"[_-]\d+$", "", before)
    onward = False
    for step in new[same:]:
        counted = step.isdigit() or bool(stem and re.fullmatch(rf"{re.escape(stem)}[_-]\d+", step))
        if not (counted or onward or _ONWARD.match(step)):
            return False
        onward = onward or bool(_ONWARD.match(step))
    return len(new) > same


def _next_link(doc: HtmlDoc, order: list[El]) -> str | None:
    """The link to the next page of the list, if the page has one."""
    for link in doc.links:
        if "next" in link.rel.split() and goes_on(link.href, doc.base_url):
            return link.href
    here = urlsplit(doc.base_url)
    now = _numbered(doc.base_url)
    current = now[1] if now else 1
    numbered: list[tuple[int, str]] = []
    for element in order:
        if element.tag != "a" or not (href := (element.attrs.get("href") or "").strip()):
            continue
        rel = (element.attrs.get("rel") or "").lower().split()
        if href.startswith(("#", "javascript:")):
            continue
        target = doc.absolute(href)
        if not target or urlsplit(target).netloc != here.netloc:
            continue
        onward = goes_on(target, doc.base_url)
        if "next" in rel and onward:
            return target
        kind = _numbered(target)
        around = element.names | (element.parent.names if element.parent else set())
        said = _NEXT_TEXT.search(element.head) and element.chars <= 30
        if onward and "next" in around and (said or "next" in element.names):
            return target
        if said and kind:
            return target
        if kind is None:
            continue
        same = _PAGE_PATH.sub("", urlsplit(target).path).rstrip("/") == _PAGE_PATH.sub(
            "", here.path
        ).rstrip("/")
        if same and (kind[1] > current or (kind[0] == "offset" and kind[1] > 0)):
            numbered.append((kind[1], target))
    return min(numbered)[1] if numbered else None


_PAGE_OF = re.compile(
    r"(?:page|seite|p[áa]gina|strona)\s+(\d{1,6})\s*(?:/|of|von|sur|de|di|van|z)\s*(\d{1,6})\W*",
    re.IGNORECASE,
)
"""What a pager writes: "Page 1 of 50"."""
MAX_WRITTEN = 50
"""Page counts and page links looked at; a page with more is hostile."""
PAGER_CHARS = 200
"""A pager says no more than this; a block with more is a part of the page."""


def _in_pager(element: El, onward: list[El]) -> bool:
    """A link to another page of the list stands beside it: a reviews widget, a carousel and
    a PDF note write "Page 1 of 3" too."""
    block = element
    while block.parent is not None and block.parent.chars <= PAGER_CHARS:
        block = block.parent
    for link in onward:
        above: El | None = link
        while above is not None and above is not block:
            above = above.parent
        if above is not None:
            return True
    return False


def _last_page(doc: HtmlDoc, order: list[El], next_url: str | None) -> int | None:
    """How many pages the list has, where the page says so: a pager with "Page 1 of 42", or
    with a gap behind the current page: "1 2 3 … 42". A plain "1 2 3 4 5" can be the first
    few of many, and so can "7 8 9 10" on page 9."""
    here = _PAGE_PATH.sub("", urlsplit(doc.base_url).path).rstrip("/")
    now = _numbered(doc.base_url)
    current = now[1] if now and now[0] == "page" else 1
    numbers = {current}
    last: list[int] = []
    onward: list[El] = []
    written: list[tuple[int, El]] = []
    for element in order:
        if element.chars <= 60 and (said := _PAGE_OF.fullmatch(element.head.strip())):
            if int(said[1]) == current:
                written.append((int(said[2]), element))
            continue
        if element.tag != "a" or not (href := (element.attrs.get("href") or "").strip()):
            continue
        target = doc.absolute(href)
        if target and target == next_url:
            onward.append(element)
        kind = _numbered(target) if target else None
        if kind is None or kind[0] != "page":
            continue
        if _PAGE_PATH.sub("", urlsplit(target).path).rstrip("/") == here:
            onward.append(element)
            if "last" in element.names or "last" in (element.attrs.get("rel") or "").split():
                last.append(kind[1])
            elif element.head.strip() == str(kind[1]):
                numbers.add(kind[1])
    if last:
        return max(last)
    least = max(*numbers, current + (next_url is not None))
    for count, element in written[:MAX_WRITTEN]:
        if count >= least and _in_pager(element, onward[:MAX_WRITTEN]):
            return count
    ahead = sorted(n for n in numbers if n >= current)
    if len(numbers) >= 3 and any(b - a > 1 for a, b in pairwise(ahead)):
        return ahead[-1]
    return None


def _more_by_script(order: list[El], scripts: str) -> str | None:
    """The sign that a script loads the next records: a button, a mark, a scroll listener."""
    for element in order:
        names = f"{element.attrs.get('class') or ''} {element.attrs.get('id') or ''}"
        pressed = element.tag == "button" or element.attrs.get("role") == "button"
        href = element.attrs.get("href") or ""
        pressed = pressed or (element.tag == "a" and href in ("", "#", "javascript:void(0)"))
        if pressed and element.chars <= 40 and _MORE_TEXT.search(element.head):
            return f'the button "{element.head[:40]}"'
        if _MORE_NAMES.search(names):
            return element.label
        if element.chars == 0 and any(_MORE_ATTRS.match(name) for name in element.attrs):
            return element.label
    if re.search(r"""addEventListener\(\s*["']scroll["']|IntersectionObserver""", scripts) and (
        _FETCH.search(scripts)
    ):
        return "a script that loads on scrolling"
    return None


# -- the page's own API -----------------------------------------------------


def _api(doc: HtmlDoc, order: list[El], scripts: str) -> str | None:
    """An address the page's own script asks for data, as far as the raw page shows it."""
    host = urlsplit(doc.base_url).netloc
    found = [m.group(1) for m in _FETCH.finditer(scripts)]
    for element in order:
        for name, value in element.attrs.items():
            if value and _API_ATTRS.match(name) and _API_LIKE.search(value):
                found.append(value)
    for address in found:
        target = doc.absolute(address)
        if target and urlsplit(target).netloc == host and target != doc.base_url:
            if _NOT_DATA.search(urlsplit(target).path):
                continue
            return target
    return None


def _frame(doc: HtmlDoc) -> str | None:
    """A frame of the same site that can hold the list."""
    for node in doc.tree.css("iframe[src]"):
        attrs = dict(node.attributes)
        target = doc.absolute(attrs.get("src") or "")
        hidden = "display:none" in (attrs.get("style") or "").replace(" ", "")
        small = any((attrs.get(side) or "") in ("0", "1") for side in ("width", "height"))
        if hidden or small or "hidden" in attrs:
            continue
        if target and urlsplit(target).netloc == urlsplit(doc.base_url).netloc:
            return target
    return None


# -- one record or a list ---------------------------------------------------


def _flat(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


WEAK, FAIR, STRONG = 0, 1, 2
NAMED = "its heading is the name in its data"
RUNNING_TEXT = "running text"
BY_VALUE = "a value next to its heading"
BY_FIELDS = "its own fields, each with its label"
BY_CARDS = "its cards go with the one record above them"


@dataclass(frozen=True)
class Why:
    """Why the page is about one record."""

    said: str
    strength: int
    """``STRONG``; ``FAIR``: only a table without rows speaks against it; ``WEAK``: a list
    can have the same sign, such as a date under the heading."""


def _own_record(
    doc: HtmlDoc, top: El, group: Group | None, names: Names, *, onward: bool
) -> Why | None:
    """Why the page is about one record, or ``None``. A page of one product also lists
    others that go with it. ``onward``: the page has a link to its next page."""
    inside = {id(e) for m in group.members for e in near(m, 8)} if group else set()
    outside = [e for e in outside_chrome(top) if id(e) not in inside]
    headings = [e for e in outside if e.tag in ("h1", "h2", "h3", "h4") and e.chars]
    first = [e for e in headings if e.tag == "h1"][:3]
    kind = (doc.meta("og:type") or "").lower()
    if kind in ("product", "og:product", "product.item", "book", "video.movie"):
        return Why(f"og:type {kind}", STRONG)
    # what stands under a heading of its own goes with the record above it
    over = _own_heading(group, headings, first) if group else None
    apart = group is None or over is not None
    priced = group is not None and sum(m.price for m in group.members) > len(group.members) / 2
    if not (priced and onward and not apart):  # priced cards, page by page: a category
        # with one record in its data, any heading may name it; with several, only the first
        titles = [_flat(e.head) for e in (headings if len(set(names.records)) == 1 else first)]
        for name in names.records[:1]:
            if _named(name, titles):
                return Why(NAMED, STRONG)
        for name in names.sites[:1]:  # a shop, an app: named on its own pages of every kind
            front = urlsplit(doc.base_url).path in ("", "/")
            if (group is None or (apart and not priced and not front)) and _named(name, titles):
                return Why(NAMED, WEAK)
    labelled = _own_fields(outside, first[0], group) if apart and first else 0
    if labelled >= MIN_FIELDS:
        return Why(BY_FIELDS, FAIR)
    for heading in first:
        block = heading.parent
        for _ in range(3):
            if block is None or block is top or (group and _holds(block, group)):
                break
            # above priced cards, "from €12" is the cheapest of them, "€12" may be its own
            if block.price and _own_price(block, heading, alone=priced and not apart):
                return Why(BY_VALUE, STRONG)
            if apart and (block.price or (block.date and _dated(block))):
                return Why(BY_VALUE, WEAK)
            block = block.parent
    if over is not None and _GOES_WITH.search(over.head):
        return Why(BY_CARDS, WEAK)
    if labelled == MIN_FIELDS - 1 and (group is None or len(group.members) <= FEW_RECORDS):
        return Why(BY_FIELDS, WEAK)
    return None


def _named(name: str, titles: list[str]) -> bool:
    flat = _flat(name)[:110]
    return len(flat) >= 4 and any(flat == t or (len(flat) > 12 and flat in t) for t in titles)


def _dated(block: El) -> bool:
    """The date of a text, not of a list that is not seen here ("Updated 18 December"): it
    stands by itself next to a paragraph, or there is more text than an introduction has."""
    if len(block.links) >= MIN_RECORDS:
        return False
    around = list(near(block, 4))
    text = sum(e.chars * _weight(e.own) for e in around if e.tag == "p" and e.chars >= 40)
    alone = any(
        (found := _DATE.search(e.own)) and not _BEFORE_PRICE.search(e.own.replace(found[0], ""))
        for e in around
        if e.date and e.own and e.chars <= 40
    )
    return text >= ARTICLE_CHARS / (12 if alone else 4)


def _own_heading(group: Group, headings: list[El], first: list[El]) -> El | None:
    """The second heading the cards stand under ("Related objects"), if they do not stand
    right under the page's own."""
    above = [e for e in headings if e.at < group.members[0].at]
    if not above or not first:
        return None
    last = max(above, key=lambda e: e.at)
    return last if last.tag != "h1" and last.at > first[0].at else None


def _own_fields(outside: list[El], heading: El, group: Group | None) -> int:
    """The labels with their values under the page's heading: a ``<dl>``, or a table of two
    columns without column headings."""
    end = group.members[0].at if group else MAX_ELEMENTS
    blocks = [e for e in outside if e.tag in ("dl", "table") and heading.at < e.at < end]
    return max(map(_labelled, blocks), default=0)


def _labelled(block: El) -> int:
    """How many labels with one value each the block holds; 0 when it is something else."""
    if block.inputs:
        return 0
    if block.tag == "dl":
        inner = [c for c in block.children if c.tag == "div"]
        parts = [c for e in (inner or [block]) for c in e.children]
        labels = [c for c in parts if c.tag == "dt" and c.chars]
        values = sum(c.tag == "dd" for c in parts)
        linked = sum(bool(c.links) or c.price for c in labels)
        return len(labels) if values >= len(labels) and linked <= len(labels) / 2 else 0
    rows = [e for e in near(block, 3) if e.tag == "tr" and e.chars]
    count = 0
    for row in rows:
        tags = [c.tag for c in row.children]
        if tags.count("th") > 1:
            return 0  # column headings: a table of records
        label = row.children[0] if row.children else row
        plain = 0 < label.chars <= 60 and not (label.links or label.price or label.date)
        count += tags in (["th", "td"], ["td", "td"]) and plain
    return count if count >= 0.8 * len(rows) else 0


_BEFORE_PRICE = re.compile(r"[^\W\d_]+")


def _own_price(block: El, heading: El, *, alone: bool) -> bool:
    """A price that stands by itself under the heading: "€25.00", "Price: 25 €, in stock".
    Not one in a sentence: "138 lamps from €12", "Free delivery over €50"."""
    stack = [block]
    while stack:
        element = stack.pop()
        inner = [c for c in element.children if c.price]
        if inner:
            stack.extend(inner)
            continue
        text = element.head if element.chars <= 60 else element.own
        if element.at < heading.at or not (found := _PRICE.search(text)):
            continue
        before = text[: found.start()].replace("%", "")
        words = len(_BEFORE_PRICE.findall(before))
        if words <= (0 if alone else 2) and not re.search(r"\d", before):
            return True
    return False


def _holds(element: El, group: Group) -> bool:
    current: El | None = group.parent
    while current is not None:
        if current is element:
            return True
        current = current.parent
    return False


def _article(top: El) -> bool:
    """Running text in one place."""
    for element in outside_chrome(top):
        long = [c for c in element.children if c.tag in ("p", "blockquote") and c.chars >= 60]
        text = sum(c.chars * _weight(c.head) for c in long)
        if len(long) >= 3 and text >= ARTICLE_CHARS:
            return True
    return False


def _weight(text: str) -> float:
    """Chinese and Japanese say in one character what takes two or three letters."""
    dense = sum("\u3040" <= c <= "\u9fff" or "\uac00" <= c <= "\ud7a3" for c in text)
    return 2.5 if text and dense > 0.3 * len(text) else 1.0


@dataclass(frozen=True)
class Names:
    """What the page's structured data calls its records, and the shop, the app or the data
    set that it describes besides."""

    records: list[str] = field(default_factory=list)
    sites: list[str] = field(default_factory=list)


def detect(doc: HtmlDoc, names: Names | None = None) -> ListingReport:
    """``names``: from the page's structured data, in page order."""
    names = names or Names()
    top, order = build(doc.tree.body)
    scripts = "\n".join(s.text for s in doc.scripts if s.text and "json" not in s.type)[:400_000]
    report = ListingReport(checked=True)
    report.main_chars = _main_chars(top)
    report.script_runs = any("json" not in s.type for s in doc.scripts)
    group = _best(_groups(top))
    if group is None:
        for tag in ("template", "noscript"):  # written out for whoever has no scripts
            group = _best(_groups(_inner(doc, tag)))
            if group is not None:
                report.inside = f"<{tag}>"
                break
    report.next_url = _next_link(doc, order)
    why = _own_record(doc, top, group, names, onward=report.next_url is not None)
    if why is None and group is None and _article(top) and len(set(names.records)) < MIN_RECORDS:
        why = Why(RUNNING_TEXT, WEAK)
    holders = _empty_holders(top, scripts)
    beside = why is None and group is not None and _beside(group, holders, top)
    if beside and holders.holds_list:
        group = None  # tiles of other pages, under the empty place of the list itself
    if why is not None:
        report.page, report.reason = "record", why.said
    elif group is not None:
        report.page = "list"
    if group is not None:
        report.records = len(group.members)
        report.selector = _selector(doc, group)
        report.links = [link for m in group.members if (link := _first_link(doc, m))][:60]
        report.signs = _signs(group, report.links)
        report.blank_field = _hollow(group)
    elif why is not None and why.strength >= FAIR:
        heading = next((e.head for e in order if e.tag == "h1" and len(e.head) >= 4), "")
        report.signs = [heading] if heading else []
    if why is None or why.strength == WEAK or (why.strength == FAIR and holders.table):
        _look_for_holders(report, doc, holders, top, beside=beside)
    if report.page == "list" or report.next_url is not None:
        report.pages = _last_page(doc, order, report.next_url)
    if report.next_url is None:
        report.more = _more_by_script(order, scripts)
    report.api = _api(doc, order, scripts)
    return report


def _beside(group: Group, found: Holders, top: El) -> bool:
    """The tiles stand under a second heading, and an empty place for a list above it: they
    lead to other pages, such as popular towns under a search for hotels. Tiles with a price
    or a date are records all the same."""
    holder = found.table or found.sure
    first = group.members[0].at
    if holder is None or holder.at > first or sum(m.price or m.date for m in group.members):
        return False
    heads = [e for e in outside_chrome(top) if e.tag in ("h1", "h2", "h3") and e.chars]
    between = [e for e in heads if holder.at < e.at < first]
    return bool(between) and any(e.at < holder.at for e in heads)


def _look_for_holders(
    report: ListingReport, doc: HtmlDoc, found: Holders, top: El, *, beside: bool
) -> None:
    """An empty place for a list, on a page whose records were not found, or are few."""
    sure = found.table or found.sure
    if report.records:
        few = report.records <= FEW_RECORDS and found.holds_list
        if sure is not None and report.page == "list" and (few or beside):
            report.empty = sure.label  # a few teasers, and the list itself is empty
        return
    if report.page != "record":
        holder = sure or found.likely
        if holder is not None:
            report.empty = holder.label
        else:
            report.frame = _frame(doc)
        return
    if sure is not None:
        report.empty = sure.label
        report.page, report.reason = "unknown", None
        return
    # running text, and an empty element below it: an article, or the words above a list
    told = found.likely is not None and (found.likely.chars > 0 or found.likely.attrs.get("id"))
    some = found.likely is not None or found.unnamed is not None
    if told or (some and not _marked_as_article(doc, top)):
        report.page, report.reason = "unknown", None


def _marked_as_article(doc: HtmlDoc, top: El) -> bool:
    if "article" in (doc.meta("og:type") or "").lower() or doc.meta("article:published_time"):
        return True
    return _article(top) and any(e.tag == "article" or e.date for e in outside_chrome(top))


def _signs(group: Group, links: list[str]) -> list[str]:
    signs = []
    for link in links[:8]:
        tail = urlsplit(link).path.rstrip("/").rsplit("/", 1)[-1]
        if len(tail) >= 5:
            signs.append(tail)
    for member in group.members[:8]:
        said = next((e.own for e in near(member, 6) if len(e.own) >= 8), "")
        if said:
            signs.append(said[:40])
    return signs


def _first_link(doc: HtmlDoc, member: El) -> str:
    links = [link for link in member.links if not link.startswith(("#", "javascript:", "mailto:"))]
    return doc.absolute(links[0]) if links else ""


def _main_chars(top: El) -> int:
    total = 0.0
    for element in outside_chrome(top):
        if element.own and element.tag not in ("button", "label", "option"):
            total += len(element.own) * _weight(element.own)
    return int(total)


def _inner(doc: HtmlDoc, tag: str) -> El:
    """The elements inside every ``<template>`` or ``<noscript>`` of the page."""
    page = doc.html[:2_000_000]
    opened = re.compile(rf"<{tag}\b[^<>]*>", re.IGNORECASE)
    closed = re.compile(rf"</{tag}\b", re.IGNORECASE)
    parts: list[str] = []
    end = 0
    while len(parts) < MAX_TEMPLATES and (start := opened.search(page, end)):
        last = closed.search(page, start.end())
        if last is None:  # never closed: looking again from each one would be quadratic
            break
        parts.append(page[start.end() : last.start()])
        end = last.end()
    text = "".join(parts)
    if "<a" not in text.lower():
        return build(None)[0]
    return build(LexborHTMLParser(f"<body>{text}</body>").body)[0]
