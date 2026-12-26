# Architecture

`scrapeplanner` takes one URL, makes a small number of polite HTTP requests
(10 by default), and reports the cheapest reliable way to collect that site's
data. It detects and plans. It never bypasses anything.

## Data flow

```
URL
 │
 ▼
PoliteFetcher  (fetch.py)    robots gate · per-site budget · delay · UA ·
 │                           manual redirects · size cap · stop on block
 │  every response is a FetchedPage (models.py); optional Recorder saves it
 ▼
Analyzer  (analyze.py)       decides which URLs to request, in this order:
 │   1. /robots.txt                       → detectors/robots.py
 │   2. the target page                   → platform, antibot, structured,
 │                                          listing, embedded, rendering, wall
 │   3. one sitemap (from robots or /sitemap.xml) → detectors/sitemaps.py
 │   4. feed probes picked from the platform     → detectors/feeds.py
 │      (stops early when the budget or a block says so)
 ▼
Planner  (planner.py)        ranks methods cheapest first, sets the polite
 │                           rate, estimates requests and time for N items,
 │                           lists risks, gives a fit verdict
 ▼
Report (models.Report, pydantic)
 ├── output/terminal.py   rich report (default)
 ├── output/json_out.py   --json  (Report.model_dump_json, schema_version)
 └── output/profile.py    --profile PATH  (starter profile.yaml)
```

Detectors are pure functions. They take parsed inputs (a `FetchedPage`, an
`HtmlDoc`, robots text) and return a pydantic model. They never do I/O.
Only the analyzer talks to the fetcher. That keeps every detector testable
offline against saved pages.

## Package layout

```
src/scrapeplanner/
  __init__.py        __version__
  py.typed
  cli.py             typer app, console script `scrapeplanner`
  config.py          defaults: USER_AGENT, PROJECT_URL, MAX_REQUESTS=10,
                     DELAY=1.0s, TIMEOUT, MAX_BODY_BYTES
  models.py          all pydantic models (the JSON schema of --json)
  fetch.py           PoliteFetcher, Budget, BlockedError, BudgetExceeded,
                     RobotsDisallowed
  record.py          Recorder (write exchanges) and ReplayTransport (read them)
  html.py            HtmlDoc: one selectolax parse shared by detectors,
                     helpers for scripts, links, visible text
  analyze.py         analyze(url, options, transport=None) -> Report
  planner.py         build_plan(...) -> Plan
  detectors/
    robots.py        parse robots.txt (protego): allowed paths, crawl-delay,
                     sitemaps listed
    sitemaps.py      parse a sitemap or sitemap index (count, newest lastmod)
    platform.py      Shopify, WooCommerce, Magento, BigCommerce, Wix,
                     Squarespace, Next.js, Nuxt, else unknown
    antibot.py       Cloudflare, Akamai, DataDome, HUMAN/PerimeterX,
                     Imperva, Kasada, AWS WAF: CDN only, present, or
                     active challenge
    structured.py    JSON-LD and microdata (own parser, see decisions)
    listing.py       the page's records in the raw HTML, the empty place where a
                     script puts them, and how the list goes on
    embedded.py      __NEXT_DATA__, Next flight data, Nuxt state, other
                     inline JSON state blobs, with their records counted
    rendering.py     is the key data in the raw HTML, or does it need a
                     browser
    wall.py          a login, a refusal, "not found", a consent or country page
                     that was answered with status 200
    feeds.py         candidate feeds per platform plus feeds linked from the
                     page; validates probe responses
  output/
    terminal.py  json_out.py  profile.py
```

## The polite fetcher (fetch.py)

All network I/O goes through one `PoliteFetcher` per run.

- **User-Agent**: `scrapeplanner/<version> (+https://github.com/siddharthkumarx/scrapeplanner)`.
- **robots.txt first**: the first request of every run is `/robots.txt`.
  Every later URL is checked with protego for our UA token `scrapeplanner`
  before it is requested. Disallowed URL: no request, the analyzer records
  `skipped: robots`. A robots.txt of 401/403 means "assume everything is
  disallowed" (the conservative reading of RFC 9309 §2.3.1.3). 404 or other
  4xx means no rules. 5xx or a network error means "assume disallowed".
- **Budget**: `max_requests` (default 10) per site per run, counted per
  HTTP request, including each redirect hop. Raising it is a CLI flag
  (`--max-requests`), capped at 50.
- **Delay**: at least `delay` seconds (default 1.0) between requests to the
  same site. If robots.txt sets `Crawl-delay` higher, that wins (capped at
  30 s; above the cap the run stops and says so).
- **Redirects**: handled by hand, at most 5 hops. Each hop is counted and
  checked against robots. Cross-site redirects are followed for the target
  page only (such as a bare domain → its `www.` host); the site key moves to
  the final host.
- **Size and time caps**: bodies are streamed and cut at `MAX_BODY_BYTES`
  (5 MB); timeout 15 s per request.
- **Pace**: `Request-rate` counts like a crawl-delay (its seconds divided by its requests).
- **Stop at the first block**: after each response, `detectors.antibot`
  classifies it. A challenge page, a 403/429 with vendor markers, or any
  429 sets `fetcher.blocked`. Every later `fetch()` raises `BlockedError`
  without touching the network. The report says where and why it stopped.
- **No cookies sent back**: the client keeps no cookie jar between requests
  (cookies are read for detection only). No proxies (`trust_env=False`),
  no logins, no CAPTCHA, no JavaScript execution.

## Recording and replay (record.py)

`--record DIR` writes each exchange: `DIR/exchanges.json` (method, URL,
status, headers, elapsed, body file name) plus gzipped bodies. Requests
that got no response (timeouts) are stored with the exception name and are
raised again on replay. Replay feeds
these back through an `httpx.MockTransport`, keyed by URL, so the analyzer
runs offline exactly as it did live. A URL that was not recorded returns a
made-up status 599 and fails tests loudly. Golden tests use replay. Live runs
happen only in GitHub Actions (see Live checks).

## Detection rules (summary)

Each detector returns `evidence`: short strings naming the signal that
fired (e.g. `header x-shopid`, `script cdn.shopify.com`). Confidence comes
from signal weights: `high` (one decisive signal or 2+ strong ones),
`medium`, `low`. The full signal tables live in the detector modules as
data, so they can be extended without touching the logic.

- Platform: commerce platforms win over frameworks (a headless Shopify on
  Next.js reports `shopify`, with `nextjs` listed under `frameworks`).
- Anti-bot: `present` (sensor, cookie or header seen, page served) or
  `challenge` (block or interstitial page). `bot_management` is false when
  only CDN headers were seen (Cloudflare `cf-ray` / `server: cloudflare`,
  Akamai `server: AkamaiGHost`, `akamai-grn`); the report labels that
  "CDN only" and the planner does not slow down for it. Challenge markers in
  a large 2xx page are an embedded sensor script, not a block.
- Listing: elements with the same tag and class that stand side by side and hold a link and
  a price, a date or an image are the page's records (three, or five without such a value).
  Menus, footers, breadcrumbs, filters and "related" boxes are left out. An empty element
  with a list's name, a skeleton, or a value every card has a place for and none has, is a
  place a script fills. The next page, a pager that ends, "load more" and a scroll listener
  say how the list goes on.
- Rendering verdict: the records decide first, the amount of text only where they do not
  answer. `raw_html` (the records are in the HTML), `embedded_json` (they are in an inline
  state blob), `browser_likely` (their place is empty, or an empty app shell), `unknown`
  (page not fetched, or no record in sight on a page whose scripts run).
- Wall: the shape first (a password field and little else, links to countries only), the
  wording second (about 15 languages), and never on a page that shows records.

## Planner (planner.py)

Candidate methods, cheapest first:

1. `feed_api`: a public feed or JSON endpoint that responded with valid
   data (Shopify products.json, WooCommerce Store API, JSON/RSS feed).
2. `structured_data`: JSON-LD or microdata of the key type.
3. `embedded_json`: `__NEXT_DATA__`, Nuxt payload, other inline state. After `html` where the
   raw HTML shows as many records and the data is a Next.js flight payload, sits in an attribute,
   or is a string without a name.
4. `html`: CSS selectors on the raw HTML.
5. `browser`: a headless browser. Last resort, highest cost.

Only methods with evidence are listed as usable. Others appear as `not
found`. A method that reaches only part of N (an RSS feed of the latest 24
posts) is marked `partial` and is recommended only when no full method
exists. The request estimate for N items (`--items`, default 1000) uses the
page size of the method (e.g. 250 per products.json page, 100 per Store API
page, the records of one listing page for what is read from the page, or 1 detail
page per item plus the sitemap files when the list does not go on). Time = requests ×
polite delay.

Polite delay: max(1 s, crawl-delay). With an anti-bot vendor present it is
raised to 5 s and the plan caps requests per day. With a challenge seen
anywhere, or the page itself blocked (401/403/429), the verdict is
`not_a_fit`: the advice is to ask the site owner for access or a data
export, never to get past the check. A plain 403/429 on one optional probe
(e.g. a store that switched off `/products.json`) also stops the run, but
the plan still uses the page already fetched; the verdict drops to
`caution` and the refusal is listed as a risk.

## Live checks

The dev sandbox cannot reach most sites. Live runs go through
`.github/workflows/checks.yml`:

1. Edit `checks/request.yml` (an `id`, options, a list of targets) and push to `main`
   (or dispatch the workflow by hand on another branch).
2. The workflow runs `checks/run_checks.py`, which calls the CLI on each
   target with `--json --record`, and writes `checks/results/<id>/`:
   `summary.json`, `summary.md`, and per target `report.json`,
   `report.txt`, `exchanges/`.
3. It commits the results to the same branch (`permissions: contents:
   write`). Pull to read them.

Fixtures for tests are copied from `checks/results/<id>/<target>/exchanges`
into `tests/fixtures/<target>/` with `scripts/import_fixture.py`.

## Tests

- `tests/unit/`: small hand-written inputs, one file per module.
- `tests/golden/`: real saved pages from `tests/fixtures/`, each detector's
  output compared with `tests/golden/expected/<site>.json`. Regenerate with
  `uv run python scripts/update_golden.py` and review the diff.
- `tests/factory/`: 1,000 made-up sites, each with its right plan written down before the
  tool sees it. `uv run python -m tests.factory.run` serves them on this machine, runs the
  command on each and prints the claims that are right, wrong, missed and unsure; the first
  and the present result are in `tests/factory/results/`. About a hundred of the sites run
  with the other tests, without a socket (`test_small.py`). Say what a rule gets wrong there
  before changing it for one real site. These numbers are never mixed with the battle's.
- `tests/test_commit_policy.py`: the commit-message checker.

## CI (.github/workflows/ci.yml)

ruff check, ruff format --check, mypy --strict, pytest on 3.11 to 3.14,
gitleaks (full history), pip-audit (locked deps), commit-message policy on
every commit of the branch. `release.yml` builds on tags `v*` and publishes
with PyPI Trusted Publishing. The publish job is switched off until the
maintainer says publish.
