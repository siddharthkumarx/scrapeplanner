"""What each made-up site is. A site is a dict of plain values, drawn with a fixed seed.

``matrix()`` covers every possible pair of two values of ``DIMENSIONS`` at least once (a
greedy pairwise design), then fills up with weighted random sites. ``IMPOSSIBLE`` names the
pairs that cannot exist, each with its reason.
"""

from __future__ import annotations

import itertools
import random
from typing import Any

Spec = dict[str, Any]

SEED = 1223
SITES = 1000

DIMENSIONS: dict[str, tuple[str, ...]] = {
    # a list of records, or the page of one record
    "kind": ("listing", "detail"),
    # drawn on the server, by a script, or half and half (the text on the server, the
    # records by a script)
    "render": ("server", "script", "mixed"),
    # where the records are: the markup only, JSON-LD, inline state in a script tag, an API
    # the page calls, or nowhere but in the drawn page
    "data": ("html", "jsonld", "state", "api", "drawn"),
    # how a listing goes on after its first page
    "paging": ("single", "pages", "scroll", "cursor"),
    "shop": (
        "none",
        "shopify",
        "woocommerce",
        "magento",
        "bigcommerce",
        "like_shopify",
        "like_woocommerce",
        "like_magento",
        "like_bigcommerce",
    ),
    "robots": ("allow", "part", "feed", "page", "all", "missing", "broken", "html"),
    "pace": ("none", "delay", "delay_long", "rate", "other_agent"),
    "sitemap": ("none", "plain", "nested", "gz", "wrong", "huge"),
    "trap": (
        "none",
        "soft404_page",
        "soft404_site",
        "consent",
        "banner",
        "refusal",
        "login",
        "limit10",
        "limit3",
    ),
    # who gets another page: nobody, a phone, a reader in another country
    "reader": ("same", "phone", "country"),
    "guard": ("none", "cdn", "managed"),
    "lang": ("en", "de", "fr", "es", "pl", "ru", "ar", "ja", "zh", "hi"),
}

IMPOSSIBLE: dict[tuple[tuple[str, str], tuple[str, str]], str] = {
    (("render", "server"), ("data", "drawn")): "a page drawn on the server has its records",
    (("render", "script"), ("data", "html")): "a page drawn by a script has none in its markup",
    (("render", "mixed"), ("data", "html")): "the records of a mixed page come by script",
    (("kind", "detail"), ("paging", "pages")): "one record has no second page",
    (("kind", "detail"), ("paging", "scroll")): "one record has no second page",
    (("kind", "detail"), ("paging", "cursor")): "one record has no second page",
    **{
        (("robots", robots), ("pace", pace)): "no readable rules, so no pace in them"
        for robots in ("missing", "html", "broken")
        for pace in ("delay", "delay_long", "rate", "other_agent")
    },
}

# After the pairs are covered: how common a value is among the rest. A wall hides every other
# property of a site, so most sites have none.
WEIGHTS: dict[str, dict[str, float]] = {
    "kind": {"listing": 4},
    "render": {"server": 3.5, "mixed": 2},
    "data": {"html": 2},
    "shop": {"none": 5},
    "robots": {"allow": 7, "part": 6, "feed": 3, "missing": 2, "page": 0.5, "all": 0.5},
    "pace": {"none": 6, "delay_long": 0.3},
    "sitemap": {"none": 2, "plain": 2, "nested": 2, "huge": 0.7},
    "trap": {"none": 16},
    "reader": {"same": 6},
    "guard": {"none": 8},
}


def _possible(spec: Spec) -> bool:
    return all(not (spec.get(a) == x and spec.get(b) == y) for ((a, x), (b, y)) in IMPOSSIBLE)


def _pairs() -> set[tuple[tuple[str, str], tuple[str, str]]]:
    found = set()
    for a, b in itertools.combinations(DIMENSIONS, 2):
        for x, y in itertools.product(DIMENSIONS[a], DIMENSIONS[b]):
            pair = ((a, x), (b, y))
            if pair not in IMPOSSIBLE:
                found.add(pair)
    return found


def pairs_of(spec: Spec) -> set[tuple[tuple[str, str], tuple[str, str]]]:
    return {((a, spec[a]), (b, spec[b])) for a, b in itertools.combinations(DIMENSIONS, 2)}


def _weighted(rng: random.Random, name: str) -> str:
    values = DIMENSIONS[name]
    weights = [WEIGHTS.get(name, {}).get(value, 1.0) for value in values]
    return rng.choices(values, weights)[0]


def _complete(rng: random.Random, start: Spec, open_pairs: set[Any]) -> Spec:
    """Fill the free dimensions of ``start``, each with the value that covers most."""
    spec = dict(start)
    names = [name for name in DIMENSIONS if name not in spec]
    rng.shuffle(names)
    for name in names:
        best: list[str] = []
        score = -1
        for value in DIMENSIONS[name]:
            trial = {**spec, name: value}
            if not _possible(trial):
                continue
            gain = 0
            for other, chosen in spec.items():
                a, b = (name, value), (other, chosen)
                gain += (a, b) in open_pairs or (b, a) in open_pairs
            if gain > score:
                best, score = [value], gain
            elif gain == score:
                best.append(value)
        spec[name] = rng.choice(best)
    return {name: spec[name] for name in DIMENSIONS}


def _random(rng: random.Random) -> Spec:
    while True:
        spec = {name: _weighted(rng, name) for name in DIMENSIONS}
        if spec["kind"] == "detail":
            spec["paging"] = "single"
        if _possible(spec):
            return spec


def matrix(count: int, seed: int = SEED) -> list[Spec]:
    """``count`` sites: every possible pair of two values first, then a weighted draw."""
    rng = random.Random(seed)
    open_pairs = _pairs()
    specs: list[Spec] = []
    while open_pairs:
        # the same first pair on every machine, whatever the order of a set
        (a, x), (b, y) = min(open_pairs)
        candidates = [_complete(rng, {a: x, b: y}, open_pairs) for _ in range(8)]
        spec = max(candidates, key=lambda s: len(pairs_of(s) & open_pairs))
        open_pairs -= pairs_of(spec)
        specs.append(spec)
    if len(specs) > count:
        raise ValueError(f"{count} sites cannot hold every pair: {len(specs)} are needed")
    specs += [_random(rng) for _ in range(count - len(specs))]
    return [_details(rng, spec) for spec in specs]


def _details(rng: random.Random, spec: Spec) -> Spec:
    """The smaller choices inside each value, so that two sites of a kind still differ."""
    spec = dict(spec)
    pick = rng.choice
    spec["seed"] = rng.randrange(1_000_000)
    shop = spec["shop"]
    spec["record"] = "item" if shop != "none" else pick(("item", "item", "post", "job"))
    spec["per_page"] = pick((8, 12, 20, 24, 30, 48))
    if spec["paging"] == "single" and spec["kind"] == "listing":
        spec["total"] = spec["per_page"]
    else:
        spec["total"] = spec["per_page"] * pick((3, 7, 13, 40)) + pick((0, 1, 5))
    if spec["sitemap"] == "huge":
        spec["total"] = 50_000
        if spec["paging"] == "single":
            spec["paging"] = "single" if spec["kind"] == "detail" else "pages"
    spec["layout"] = pick(("li", "div", "article", "table", "tile", "deep"))
    spec["menu"] = pick((0, 0, 45))
    """Links in a second, large menu: repeated markup that is no record."""
    spec["text"] = pick((1, 3, 6, 12))
    """Sentences of the site's own text around the records."""
    spec["inline"] = rng.random() < 0.6
    """The page's script is in the page (its API address can be read there) or in a file."""
    spec["root"] = pick(("root", "app", "main", "list", "plain"))
    spec["noscript"] = rng.random() < 0.4
    spec["related"] = pick((0, 0, 6)) if spec["kind"] == "detail" else 0
    spec["state"] = pick(("next", "nuxt", "json", "window", "preloaded"))
    spec["counted"] = rng.random() < 0.5
    """The page says how many records there are."""
    spec["charset"] = 0 if rng.random() < 0.6 else 1
    spec["rules"] = {
        "part": pick(("basket", "wildcard", "paged", "details", "own_group", "allow_over")),
        "broken": pick(
            ("bom", "bom_all", "no_group", "garbage", "cr", "utf16", "empty", "lowercase")
        ),
        "html": pick(("html", "plain")),
        "missing": pick((404, 404, 410)),
    }.get(spec["robots"], "")
    if spec["rules"] == "paged" and spec["paging"] != "pages":
        spec["rules"] = "basket"
    spec["delay"] = {
        "delay": pick((1.5, 2, 3)),
        "delay_long": pick((60, 120)),
        "rate": pick(("1/2", "1/3")),
    }.get(spec["pace"])
    spec["files"] = pick((2, 3, 6)) if spec["sitemap"] == "nested" else 1
    spec["wrong"] = (
        pick(("html", "cut", "empty", "foreign", "text")) if spec["sitemap"] == "wrong" else ""
    )
    spec["listed"] = spec["robots"] in ("allow", "part") and rng.random() < 0.5
    """robots.txt names the sitemap, under an address of its own."""
    spec["vendor"] = {"cdn": "cloudflare", "managed": pick(("datadome", "akamai", "human"))}.get(
        spec["guard"], ""
    )
    spec["country"] = pick(("redirect", "gate")) if spec["reader"] == "country" else ""
    if spec["country"] == "gate" and spec["trap"] != "none":
        spec["country"] = "redirect"
    return spec
