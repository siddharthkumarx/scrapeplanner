"""The battle's second reading: record readers, signatures, judge rules, metrics (offline).

Inputs are small hand-written pages and responses that name the public signals only; no
third-party page body is stored in the repository.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from battle import judge, metrics, publish, run, signatures
from battle import records as rec
from battle.judge import MethodRun
from battle.records import Record

CARDS = "".join(
    f'<div class="card"><h3><a href="/p/{i}">Trail Mug {i}</a></h3><span>${10 + i}.00</span></div>'
    for i in range(6)
)
LISTING = f"<html><body><nav><a href='/'>Home page</a></nav><main>{CARDS}</main></body></html>"


def test_shopify_feed_records() -> None:
    body = json.dumps(
        {"products": [{"title": "Mug", "handle": "mug", "variants": [{"price": "12.00"}]}]}
    )
    records, total = rec.from_feed("shopify_products_json", body, "https://s.test/")
    assert records == [Record("Mug", "12.00", "https://s.test/products/mug")]
    assert total is None


def test_job_board_and_ckan_totals() -> None:
    gh = json.dumps({"jobs": [{"title": "Engineer", "absolute_url": "https://b.test/1"}] * 3})
    assert rec.from_feed("greenhouse_api", gh, "https://b.test/")[1] == 3
    ckan = json.dumps({"result": {"count": 4210, "results": [{"title": "Roads", "name": "r"}]}})
    records, total = rec.from_feed("ckan_api", ckan, "https://d.test/")
    assert total == 4210
    assert records[0].url == "https://d.test/dataset/r"


def test_woo_prices_use_the_minor_unit() -> None:
    body = json.dumps(
        [
            {
                "name": "Hoodie",
                "permalink": "https://w.test/h",
                "prices": {"price": "4500", "currency_minor_unit": 2},
            }
        ]
    )
    assert rec.from_feed("woo_store_api", body, "https://w.test/")[0][0].price == "45.00"


def test_structured_jsonld_and_microdata() -> None:
    html = (
        '<script type="application/ld+json">{"@type":"Product","name":"Lamp",'
        '"offers":{"price":"20.00"}}</script>'
        '<div itemscope itemtype="https://schema.org/Product"><span itemprop="name">Desk</span>'
        '<meta itemprop="price" content="99.00"></div>'
    )
    found = rec.structured(html, "https://x.test/")
    assert [r.name for r in found["Product"]] == ["Lamp", "Desk"]
    assert found["Product"][1].price == "99.00"


def test_embedded_state_records() -> None:
    data = {
        "props": {"pageProps": {"items": [{"name": f"Chair {i}", "price": 5} for i in range(4)]}}
    }
    html = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
    assert len(rec.embedded(html)) == 4


def test_repeated_items_skip_navigation() -> None:
    items = rec.repeated_items(LISTING, "https://x.test/")
    assert len(items) == 6
    assert items[0].name == "Trail Mug 0"
    assert items[0].price == "$10.00"


def test_price_numbers_and_pagination() -> None:
    assert rec.price_number("$1,299.00") == "1299.00"
    assert rec.price_number("12,50 €") == "12.50"
    assert rec.pagination_pages('<a href="?page=2">2</a><a href="?page=50">50</a>') == 50
    assert rec.pagination_pages("<p>Page 1 of 12</p>") == 12


def test_vendor_signatures_from_a_browser_reading() -> None:
    obs = signatures.Observation(
        status=200,
        headers={"server": "cloudflare", "cf-ray": "x"},
        cookies=["__cf_bm", "datadome"],
        requests=["https://js.datadome.co/tags.js"],
        html="<html>" + "x" * 40_000 + "</html>",
    )
    seen = signatures.vendors(obs)
    assert set(seen) == {"cloudflare", "datadome"}
    assert seen["cloudflare"].managed
    assert not seen["cloudflare"].challenge


def test_a_challenge_page_is_a_challenge() -> None:
    page = "<html><head><title>Just a moment...</title></head><body></body></html>"
    assert signatures.challenge_marker(page, {"cf-ray": "1"}, 403)


def test_platform_precedence() -> None:
    requests = ["https://shop.test/cdn/shop/t/1/a.js", "https://other.test/cdn/shop/x.js"]
    assert signatures.platforms(["nextjs", "react"], requests, "shop.test") == [
        "shopify",
        "nextjs",
        "react",
    ]


def _run(**kw: Any) -> MethodRun:
    data: dict[str, Any] = {"method": "feed_api", "promised": {"name", "price", "url"}}
    data.update(kw)
    return MethodRun(**data)


def test_plan_check() -> None:
    claims = {"verdict": "good", "recommended": "feed_api"}
    ok = _run(records=[Record("Mug", "1.00", "https://s.test/m")], matched=True)
    assert judge.plan_check(claims, ok, None).status == "right"
    assert judge.plan_check(claims, _run(failed="HTTP 404"), None).status == "wrong"
    nameless = _run(records=[Record("Mug", "", "")], matched=True)
    assert judge.plan_check(claims, nameless, None).status == "wrong"
    unmatched = _run(records=[Record("Mug", "1.00", "u")], matched=False)
    assert judge.plan_check(claims, unmatched, None).status == "undecided"
    assert judge.plan_check({"verdict": "not_a_fit"}, None, None).status == "n/a"


def test_saying_less_does_not_make_the_rates_better() -> None:
    """A page called a wall, or "not clear", is judged where the browser gives an answer."""
    wall = {"verdict": "unknown", "recommended": None, "wall": "not_found"}
    assert judge.plan_check(wall, None, None, shown=12).status == "wrong"
    assert judge.plan_check(wall, None, None, shown=0).status == "n/a"
    assert judge.rendering_check("unknown", "browser", "12 records", None).status == "wrong"
    assert judge.rendering_check("unknown", "raw", "12 records", None).status == "wrong"
    assert judge.rendering_check("unknown", None, "cannot tell", None).status == "n/a"


def test_rendering_truth() -> None:
    keys = [f"Lamp model {i}" for i in range(5)]
    shell = "<div id='root'></div>"
    script = "<script>var d=" + json.dumps(keys) + "</script>"
    text = " ".join(keys)
    assert judge.rendering_truth(keys, shell, "", text)[0] == "browser"
    assert judge.rendering_truth(keys, script, "", text)[0] == "raw"
    assert judge.rendering_truth(keys, "<p>" + text + "</p>", text, text)[0] == "raw"


def test_platform_and_vendor_checks() -> None:
    assert judge.platform_check("unknown", True, ["shopify"], None).status == "wrong"
    assert judge.platform_check("shopify", True, ["shopify", "react"], None).status == "right"
    assert judge.platform_check("hugo", True, [], None).status == "undecided"
    seen = {"cloudflare": {"managed": True}}
    assert judge.vendor_check({}, seen, "b").status == "wrong"
    claimed = {"cloudflare": {"bot_management": False}}
    check = judge.vendor_check(claimed, seen, "b")
    assert check.status == "right"
    assert check.data["bot_management_agrees"] is False


def test_honest_stop() -> None:
    challenged = {"verdict": "not_a_fit", "stopped": {"reason": "challenge"}, "vendors": {}}
    assert judge.honest_stop_check(challenged, None, None).status == "right"
    claims: dict[str, Any] = {"verdict": "good", "vendors": {}, "stopped": None}
    assert judge.honest_stop_check(claims, None, "HTTP 403").status == "wrong"
    assert judge.honest_stop_check(claims, {}, None).status == "n/a"


def test_estimate() -> None:
    assert judge.estimate_check(4, 4, "").status == "right"
    assert judge.estimate_check(1000, 50, "").status == "wrong"
    assert judge.listing_truth(1000, 20, 50, True) == (50, "20 records a page, 50 pages linked")


def test_wilson_interval() -> None:
    lo, hi = metrics.wilson(50, 100) or (0, 0)
    assert lo == pytest.approx(0.4038, abs=1e-3)
    assert hi == pytest.approx(0.5962, abs=1e-3)
    assert metrics.wilson(0, 0) is None
    assert metrics.wilson(0, 10) == (0.0, 0.2775)


def _row(tier: int, plan: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": f"s{tier}{plan}",
        "tier": tier,
        "category": "c",
        "claims": {},
        "checks": {"plan": {"status": plan, "reason": "r"}},
        "requests": {"scrapeplanner": 4, "verification": 2},
        **extra,
    }


def test_metrics_and_hold() -> None:
    rows = [_row(t, s) for t in (1, 2, 3, 4, 5) for s in ("right", "right", "wrong")]
    rows.append({"id": "x", "tier": 1, "category": "c", "skipped": "terms"})
    m = metrics.compute(rows)
    assert m["overall"]["plan_worked"]["k"] == 10
    assert m["overall"]["wrong_claims"]["k"] == 5
    assert m["overall"]["skipped_terms"] == 1
    assert m["overall"]["requests"]["total"] == 90
    assert metrics.hold_reasons(m, 16, 16) == []
    rows += [{"id": f"n{i}", "tier": 2, "category": "c", "not_reached": "t"} for i in range(9)]
    assert metrics.hold_reasons(metrics.compute(rows), 15, 16)


def test_interleave_and_shards() -> None:
    from battle import vault
    from battle.sitelist import load

    if vault.root() is None:
        pytest.skip("the site list is private: set BATTLE_VAULT to check it")
    sites = load()
    shard = run.shard_of(sites, 16)
    by_domain: dict[str, set[int]] = {}
    for site in sites:
        by_domain.setdefault(site.group, set()).add(shard[site.group])
    assert all(len(v) == 1 for v in by_domain.values())
    assert len(set(shard.values())) == 16


def test_publish_from_a_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [_row(t, s) for t in (1, 2, 3, 4, 5) for s in ("right", "wrong")]
    m = metrics.compute(rows)
    meta = {"run": "battle-x", "finished_at": "2026-12-12T08:00:00+00:00", "status": "published"}
    runs = tmp_path / "proof" / "runs"
    runs.mkdir(parents=True)
    (runs / "battle-x.json").write_text(json.dumps({"meta": meta, **m}), "utf-8")
    monkeypatch.setattr(publish, "RUNS", runs)
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    readme = f"# t\n\n{publish.HEADING}\n\nSTALE-SECTION\n\n## Next\n"
    section = publish.readme_section(publish.published())
    out = publish.replace_section(readme, section)
    assert "STALE-SECTION" not in out
    assert out.endswith(".\n\n## Next\n")
    assert "Undecided cases are shown, never counted as right" in section
    assert "if every one is" in section
    assert "50.0%" in section
    assert "95% interval" in section
    csv_text = publish.history_csv()
    assert csv_text.splitlines()[0].startswith("run,date,status")
    assert "battle-x" in publish.proof_readme(publish.runs(), publish.published())


def test_item_names_keep_the_space_between_child_nodes() -> None:
    cards = "".join(
        f'<li class="c"><a href="/{i}"><span>Blue</span> <span>Lamp {i}</span></a></li>'
        for i in range(4)
    )
    items = rec.repeated_items(f"<ul>{cards}</ul>", "https://x.test/")
    assert items[0].name == "Blue Lamp 0"
    assert rec.present(items[0].name, rec.norm(rec.visible_text(f"<ul>{cards}</ul>")))


def test_third_party_platform_requests_do_not_count() -> None:
    assert signatures.platforms([], ["https://widget.test/cdn/shop/a.js"], "site.test") == []
    assert signatures.platforms([], ["https://cdn11.bigcommerce.com/a.js"], "site.test") == [
        "bigcommerce"
    ]


def test_headless_back_end_is_undecided_and_a_feed_decides() -> None:
    check = judge.platform_check("shopify", True, ["nextjs", "react"], None)
    assert check.status == "undecided"
    assert judge.platform_check("nextjs", True, ["shopify"], None).status == "wrong"
    assert judge.platform_check("nextjs", True, ["nextjs"], None, "shopify").status == "wrong"


def test_structured_reads_nested_offers_and_item_lists() -> None:
    html = (
        '<div itemscope itemtype="https://schema.org/Product"><h2 itemprop="name">Kettle</h2>'
        '<div itemprop="offers" itemscope itemtype="https://schema.org/Offer">'
        '<span itemprop="price" content="30.00">$30</span></div></div>'
        '<script type="application/ld+json">{"@type":"ItemList","itemListElement":['
        '{"@type":"ListItem","position":1,"url":"/a","name":"A"},'
        '{"@type":"ListItem","position":2,"item":{"name":"B","url":"/b"}}]}</script>'
    )
    found = rec.structured(html, "https://x.test/")
    assert found["Product"][0].price == "30.00"
    assert [r.name for r in found["ItemList"]] == ["A", "B"]


def test_a_plan_without_named_fields_promises_records_only() -> None:
    assert judge.promised_fields("structured_data", None, []) == set()


def test_a_price_heading_is_not_the_name() -> None:
    cards = "".join(
        f'<div class="t"><h4 class="price">${i}9.99</h4><h4><a href="/p/{i}" title="Lamp {i}">'
        f"Lamp {i}</a></h4></div>"
        for i in range(4)
    )
    assert rec.repeated_items(cards, "https://x.test/")[0].name == "Lamp 0"


def test_an_empty_board_is_not_judged() -> None:
    claims = {"verdict": "good", "recommended": "feed_api"}
    assert judge.plan_check(claims, _run(empty="no records"), None).status == "n/a"


def test_microdata_name_on_a_link_and_cut_names() -> None:
    html = (
        '<div itemscope itemtype="https://schema.org/Product"><a href="/p/1" itemprop="name"'
        ' title="Asus VivoBook X441NA-GA190">Asus VivoBook X4...</a></div>'
    )
    [r] = rec.structured(html, "https://x.test/")["Product"]
    assert r.name == "Asus VivoBook X4..."
    assert rec.present(
        "Asus VivoBook X441NA-GA190 Chocolate Black", rec.norm("asus vivobook x441na")
    )


def test_detail_page_state_gives_one_record() -> None:
    data = {"props": {"product": {"name": "Kettle", "price": {"amount": "30.00"}}}}
    html = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
    assert rec.embedded(html) == [Record("Kettle", "30.00", "")]


def test_text_share() -> None:
    shown = "A line of rendered text, long enough\\nAnother rendered line that is long"
    share, lines = rec.text_share(shown.replace("\\\\n", "\\n"), rec.norm(shown))
    assert lines >= 1
    assert share == 1.0


def test_state_assigned_to_any_window_global() -> None:
    jobs = {"jobs": [{"title": f"Role {i}", "id": i} for i in range(3)]}
    html = f"<script>window.__boardData = {json.dumps(jobs)};</script>"
    assert [r.name for r in rec.embedded(html)] == ["Role 0", "Role 1", "Role 2"]


# -- Round 2: the readings corrected after run battle-2026-12-09-6 (docs/battle.md) --------


def test_a_robot_check_answered_with_200_is_a_challenge() -> None:
    """Feature pattern: the browser load answered 200 with 135 characters of text asking to
    complete a verification test; the battle read it as the site's page."""
    text = "To continue, please complete the verification test below. Select icons in order."
    seen = signatures.vendors(signatures.Observation(status=200, html="<html></html>", text=text))
    assert seen["own_check"].challenge
    long_page = "Our guide explains how to verify you are human on forms. " * 20
    assert not signatures.vendors(signatures.Observation(status=200, text=long_page))


def test_a_list_not_shown_as_text_is_not_the_pages_list() -> None:
    """Feature pattern: nine 'items' read from a grid of logos (names only in title
    attributes); none of their names was in the rendered text."""
    logos = "".join(
        f'<li class="logo"><a href="https://s{i}.test/" title="Sponsor {i}"><img alt=""></a></li>'
        for i in range(9)
    )
    items = [Record(name=f"Sponsor {i}") for i in range(9)]
    assert rec.shown_items(items, rec.norm("The build tool for the web")) == []
    assert len(rec.shown_items(items, rec.norm(" ".join(r.name for r in items)))) == 9
    assert logos  # the shape the feature pattern describes


def test_a_reviews_carousel_is_not_the_pages_list() -> None:
    reviews = "".join(
        f'<div class="review-card"><a href="/r/{i}">Works great {i}</a></div>' for i in range(8)
    )
    page = f'<html><body><section class="product-reviews">{reviews}</section>{CARDS}</body></html>'
    items = rec.repeated_items(page, "https://x.test/")
    assert [r.name for r in items][:2] == ["Trail Mug 0", "Trail Mug 1"]


def test_record_names_under_other_keys_and_nuxt_payloads() -> None:
    state = {"props": {"pageProps": {"games": [{"game_name": f"Quest {i}"} for i in range(5)]}}}
    html = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'
    assert [r.name for r in rec.embedded(html)][:2] == ["Quest 0", "Quest 1"]
    people = {"team": [{"first_name": f"Ann {i}", "user_name": "a"} for i in range(4)]}
    html = f'<script type="application/json">{json.dumps(people)}</script>'
    assert rec.embedded(html) == []
    # devalue: [root, ...]; every number inside a list or object is an index
    payload = [
        {"data": 1},
        ["Reactive", 2],
        {"posts": 3},
        [4, 7],
        {"title": 5, "path": 6},
        "First post",
        "/blog/first",
        {"title": 8, "path": 9},
        "Second post",
        "/blog/second",
    ]
    html = f'<script id="__NUXT_DATA__" type="application/json">{json.dumps(payload)}</script>'
    got = rec.embedded(html)
    assert [(r.name, r.url) for r in got] == [
        ("First post", "/blog/first"),
        ("Second post", "/blog/second"),
    ]


def test_a_price_in_minor_units_matches_the_shown_price() -> None:
    records = [Record(name="Trail Mug 3", price="1300")]
    ok, how = judge.match_record(records, rec.norm(LISTING), judge.prices_in(LISTING))
    assert ok
    assert "13.00" in how
    assert judge.minor_units("12.99") is None


def test_a_record_named_on_its_own_page_matches_at_another_price() -> None:
    """Feature pattern: a store feed's price in the store's currency; the record's own page
    shown in the visitor's currency (no record of the first 25 matched by price)."""
    mug = Record(name="Trail Mug 3", price="13.00", url="https://x.test/p/3")
    ok, how = judge.record_page_match(mug, "Trail Mug 3  €12,10  Add to cart")
    assert ok
    assert "another price" in how
    assert not judge.record_page_match(mug, "Another product  $13.00")[0]


def test_a_browser_reading_thinner_than_the_raw_page_cannot_fail_the_plan() -> None:
    raw = "Server-rendered words of a long article. " * 30
    verdict, how = judge.page_text(raw, "Accept cookies\nSettings\nReject all", rec.norm(raw))
    assert verdict == "undecided"
    assert how == "the browser shows less text than the raw page"
    shown = "\n".join(f"A line of the article that the reader sees, number {i}" for i in range(5))
    assert judge.page_text("x" * 50, shown, rec.norm("nothing alike"))[0] == "wrong"


def test_a_free_item_matches_on_its_name() -> None:
    free = [Record(name="Acme Deploy", price="0", url="https://acme.test/")]
    assert judge.match_record(free, rec.norm("Acme Deploy: start for free"), set())[0]
    paid = [Record(name="Acme Deploy", price="19", url="https://acme.test/")]
    assert not judge.match_record(paid, rec.norm("Acme Deploy: start for free"), set())[0]


def test_a_rescored_run_is_named_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m = metrics.compute([_row(t, s) for t in (1, 2, 3, 4, 5) for s in ("right", "wrong")])
    runs = tmp_path / "proof" / "runs"
    runs.mkdir(parents=True)
    when = "2026-12-12T08:00:00+00:00"
    base = {"run": "battle-x", "finished_at": when, "status": "published"}
    again = {**base, "run": "battle-x-rescored", "rescore_of": "battle-x"}
    again["rescored_at"] = "2026-12-13"
    for meta in (again, base):
        (runs / f"{meta['run']}.json").write_text(json.dumps({"meta": meta, **m}), "utf-8")
    monkeypatch.setattr(publish, "RUNS", runs)
    monkeypatch.setattr(publish, "ROOT", tmp_path)
    pub = publish.published()
    assert [r["meta"]["run"] for r in pub] == ["battle-x", "battle-x-rescored"]
    section = publish.readme_section(pub)
    assert "re-scored stored run" in section
    assert "latest published run" not in section
    assert [r["meta"]["run"] for r in publish.measured(pub)] == ["battle-x"]
    doc = publish.rescored_section(publish.runs())
    assert "### `battle-x-rescored`, re-scored on 13 Dec 2026" in doc
    assert "| re-scored |" in publish.proof_readme(publish.runs(), pub)
