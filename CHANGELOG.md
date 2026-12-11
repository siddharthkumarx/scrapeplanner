# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). The JSON output has its own
`schema_version`; a breaking change to it is a major version.

## [Unreleased]

Round 2 of the rules learned from the battle: the wrong claims and the review queue of run
`battle-2026-12-09-6` (9 Dec 2026), each rule generic and tested on a case rebuilt from the
recorded features.

### Added

- `python -m battle.rescore --run <run>`: judges a stored battle run again with the current
  planner and readings, without a request, and publishes it as a re-scored stored run
  (docs/battle.md, Re-scored stored runs). The README section and proof/ show the re-score
  of `battle-2026-12-09-6`, named as such.
- A review label `undecided`, with its reason, for a case the reviewer's readings cannot
  decide: it stays open and counts as not worked.

### Fixed

- Rendering: a page with under 700 characters of text whose `<noscript>` asks for
  JavaScript, or that runs a client-side library (React, Vue, Lit, Angular) as its platform,
  is planned for a browser. Such pages were planned as server-rendered HTML, and their lists
  appeared only after JavaScript ran.
- Embedded state: inline JSON named as a widget's or the site's settings (a reviews
  widget's settings, a site builder's viewer model, translations, globals) is no longer
  planned as the page's records.
- A React Server Components payload on a page rendered on the server ranks after the HTML:
  the payload is React's own wire format, and the HTML carries the same records.
- A hosted job board's or a data portal's own API is probed before the sitemap, so a board
  URL that redirects over several hosts no longer uses up the request budget first.

### Changed

- The battle's second reading (docs/battle.md, the truth table): a robot-check page that
  answers 200 is a challenge, and no plan is judged against it; the rendered page's list
  must be shown as text and is never a reviews carousel; inline state is read under more
  name keys and Nuxt 3 payloads are decoded; prices kept in cents match, and a free item
  matches on its name; a record's own page that names it at another price (the visitor's
  currency) matches; the battle records the rendering inputs (links, script bytes,
  `<noscript>`) so a stored run can be planned again.

## [0.2.0] - 2026-12-11

The first release measured by the battle: the rules below came from its first runs, and
the before and after on the same 1,000 sites are in `proof/README.md` (runs of 9 Dec 2026).
The `--json` output keeps `schema_version` 1; a feed kind was added (`socrata_api`).

### Added

- The battle: every Saturday a GitHub Actions run checks scrapeplanner's plan on 1,000
  public sites in five tiers (practice sites, platform stores, JavaScript-heavy sites,
  public data sources, protected sites) and checks every claim by a second method: the
  cheapest method in the plan is run and one record is matched against a plain browser
  load. Rates with 95% intervals per tier and per category are in `proof/`; the README
  section "Battle-tested on real sites" shows the latest run. The per-site data is private.
- Socrata portals: the catalog API (`/api/catalog/v1`) is probed and planned, as CKAN's
  `package_search` is.
- Embedded state: a JSON value of 5 KB or more assigned to any `window` global that holds
  records (a list of objects with a title or name) is planned as embedded JSON, so a page
  that draws its list from such state no longer needs a browser.
- Anti-bot signals: Akamai's `server: AkamaiNetStorage`, `akamai-cache-status` and
  `akamai-request-bc` headers (CDN only), HUMAN's `_pxAppId` in any script, the AWS WAF
  JavaScript SDK. Platform: React Router's framework context (`__reactRouterContext`)
  is Remix.

### Changed

- A hosted Greenhouse, Lever or Ashby board URL that redirects to the company's own
  careers page keeps its board: the board API is still probed.
- A feed that answers with no records (an empty products.json, posts API or RSS feed) is
  no longer recommended; a job board or catalog that reports zero records still is.
- Structured data: the page's own records (Product, JobPosting, Article...) come before
  the items that accompany them (Review, VideoObject, FAQPage...).
- A page that answers 4xx or 5xx without a block gets no plan (verdict unknown), never a
  headless browser; the browser row of a blocked page says so.
- `docs/results.md` holds aggregates by category; the per-site files of the earlier runs
  are private.

## [0.1.1] - 2026-12-08

A documentation and packaging release: the detectors, the planner and the `--json`
output (`schema_version` 1) are unchanged.

### Changed

- README rebuilt: one quotable first sentence, quick start and "A real run" from the
  recorded run `009-practice` on scraping practice sites (8 Dec 2026), the 30-site results
  of run `008-sites` (4 Nov 2026) with their dates and links, an honest comparison with
  Wappalyzer, wafw00f and extruct, an FAQ, and See also (scrapewatch, the live price
  monitor).
- README visuals in the light look shared with scrapewatch: #F3F8F7 canvas, white cards,
  Plus Jakarta Sans and IBM Plex Mono embedded; the hero shows the webscraper.io practice
  store. Reduced motion shows the final frame. Badges in #0B7468.
- The PyPI page shows the README with images and links pinned to the release tag, so the
  visuals display there.
- Author line: Siddharth Kumar, Founder of SteadyData (README, pyproject.toml,
  CITATION.cff).
- Two titles in `docs/report.schema.json` reworded; field names unchanged.
- Dependencies: httpx 0.29.0, typer 0.29.3, pydantic 2.14.4, PyYAML 6.0.4 in the lock file
  (the floors in `pyproject.toml` are unchanged); astral-sh/setup-uv 10.4.0 in CI.

### Added

- `tests/test_public_words.py`, `tests/test_canvas.py`, a reduced-motion test of the
  visuals and a test of the pinned PyPI README.

## [0.1.0] - 2026-11-22

First release on PyPI. `scrapeplanner URL` reads a site's robots.txt and
first page, probes the public feeds its platform is known to have, names any
anti-bot vendor, and prints a collection plan: methods from cheapest to most
expensive, a polite rate, and the number of requests N records will take. It
detects and recommends only; it never tries to get past a block.

### Added

- `scrapeplanner URL`: terminal report, `--json`, `--profile PATH`.
- Polite fetcher: robots.txt read first and checked for every URL, 10 requests
  per run by default (every redirect hop counts), at least 1 s between
  requests or the robots.txt crawl-delay, clear User-Agent, stop at the
  first block or challenge, no cookie jar, no proxies.
- Detectors: robots.txt, sitemaps, platform (Shopify, WooCommerce, Magento,
  BigCommerce, Wix, Squarespace, Next.js, Nuxt), public feeds (Shopify
  products.json and product .js, WooCommerce Store API, WordPress REST,
  RSS/Atom/JSON feeds linked from the page), JSON-LD and microdata,
  embedded state, rendering (raw HTML or browser), anti-bot vendor
  (Cloudflare, Akamai, DataDome, HUMAN, Imperva, Kasada).
- Planner: methods cheapest first, polite rate, request and time estimate
  for N items, risks and next steps.
- `--record DIR` saves every exchange for offline replay.
- Platforms: WordPress, Drupal, Webflow, Salesforce Commerce Cloud, Greenhouse,
  Lever, Ashby, CKAN, Socrata, Hugo, Sphinx, Docusaurus, Gatsby, Remix,
  SvelteKit, Astro, Angular, React, Vue, Lit. "not checked" when no page was
  served.
- Feeds: Greenhouse, Lever and Ashby job-board APIs; CKAN `package_search`.
- Anti-bot: AWS WAF, and a site's own CAPTCHA / "are you a robot" page.
- Stacked report layout for terminals narrower than 80 columns.
- JSON Schema of the `--json` output in `docs/report.schema.json`.

[Unreleased]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/siddharthkumarx/scrapeplanner/tree/v0.1.0
