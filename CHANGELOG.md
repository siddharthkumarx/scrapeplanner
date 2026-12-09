# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). The JSON output has its own
`schema_version`; a breaking change to it is a major version.

## [Unreleased]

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

[Unreleased]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/siddharthkumarx/scrapeplanner/tree/v0.1.0
