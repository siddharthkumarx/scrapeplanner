# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). The JSON output has its own
`schema_version`; a breaking change to it is a major version.

## [Unreleased]

Fixes from the battle of 26 Dec 2026, where plan worked fell from 83.3% to 72.4%. Most of the
fall is not the tool's: 87 plans are undecided because the stores refused their product feed
that day (docs/reviews/score-1226.md, D-028).

### Fixed

- A settings object or an analytics call is no longer taken for the page's one record. A lone
  object counts when its key or its variable names a record, or when it has a title of its
  own and no settings of a site beside it.
- JSON in an attribute, or in a string without a name, no longer comes before the HTML when
  the raw HTML shows as many records, and an attribute that speaks of one record is not taken
  for the list.
- The front page of a Shopify store is planned from the store's feed again, also when the page
  lists sections and no product.
- "Page 1 of 4" in a pager and "1 2 3 ... 19 20" are read as the length of the list, so the
  estimate is 4 requests and not 50. "7 8 [9] 10" is no longer read as its end.
- An empty entry of a list, or the spinner of a search field, no longer sends a page to a
  browser.
- A number of more than 4,300 digits in a page's inline data no longer ends in an error.

## [0.2.2] - 2026-12-23

Finished on `main` on this day; not on PyPI yet, where the newest version is 0.2.1.

Fewer wrong claims, and a report that starts with the answer. Every claim was checked on
1,000 made-up sites whose right plan is known (`tests/factory/`, D-025): in 0.2.1 about one
claim in six was wrong there, the worst of them "no browser needed" for a page that a script
fills. The causes are fixed. How much this helps on real sites is not measured yet: the
battle's numbers in the README are from version 0.2.0 and stay as they were measured.

If a program reads `--json`: `schema_version` stays 1 and no key went away, but
`rendering.verdict` is `unknown` and `plan.verdict` is `caution` or `unknown` more often than
before. Look at the new `plan.check_first` before you act on a plan.

### Added

- The report looks for the page's records: how many are in the raw HTML, where they stand,
  the empty place where a script puts them, and how the list goes on. In `--json` this is the
  new key `listing`; `schema_version` stays 1 (docs/output-formats.md lists all new keys).
- "Check first": when the raw page does not show whether a browser is needed, the report says
  so and how to find out. It said "no browser needed" there.
- A login form, a refusal, a "not found", a consent, country, age or waiting page is named as
  such when the site answers with status 200, and nothing more is sent. It was planned as if
  it were the page.
- The address a page's own script asks for data is named. It is not requested.
- The report starts with the answer in a sentence or two ("In short"), says what to do next
  where there is no plan, and repeats the answer in its last line. Next steps come before the
  rules and the evidence, in plainer words.
- Another page for phones or for other languages is said, when the site's answer says so.
- `tests/factory/`: the 1,000 sites, the judge and the two results.

### Fixed

- "No browser needed" on pages with much text whose records are drawn by a script.
- "Needs a browser" on pages whose records are in a small script tag, such as `var data = …`,
  in a call, in a string or in an attribute.
- A date or a price near the heading ("Updated 18 December", "Free delivery over €50") made
  any page a page of one record, and an empty list on it went unseen. Tiles for other pages
  under an empty list are no longer taken for the list.
- One record with related cards below it is planned as one record; several tables with the
  same columns are one list; a folded row is not a record.
- Words in a menu, a login box in the header or a cookie bar no longer count as a login page
  or a consent wall, and a product called "404" is not a "not found". A "not found" with
  suggestions below it is one.
- A WordPress site's posts are no longer the plan for a page of flats, events or anything
  else that is not a post.
- A sitemap of `/about` and `/contact` is no longer counted as a list of the records, and a
  news sitemap is read only where the site names no other.
- "Next chapter" and "next article" are not the next page of a list; "January →" under a
  calendar is. Events sorted by day are counted one by one.
- The CSS selector in the plan is tried on the page before it is printed: it finds the
  records that were counted.
- "8 requests for all 8 pages of the list" or "for the 432 records its sitemap lists",
  where 0.2.1 said "for up to 1,000 records".
- Few records and "log in to see all of them": the plan says that it is for the public part.
- The number of requests for a list: about 40 for 1,000 records when a page shows 25, not
  1,000; the end of the pager and of the sitemap are respected.
- Settings, translations and menus in a script tag are no longer taken for the page's data,
  nor a feed or structured data that holds other records.
- A shop is no longer named Shopify, WooCommerce, Magento or BigCommerce by one image or one
  path; a second sign or the platform's own feed is needed.
- robots.txt: rules behind a byte order mark or a wrong character set are read,
  `Request-rate` slows the run like a crawl-delay, a web page sent as plain text is no
  robots.txt, and the plan names no address that robots.txt disallows.
- A sitemap that breaks off, or lists another site's addresses, is said to do so and is not
  counted on.
- The battle: pages no rule had seen get a rate of their own, a reviewer's label carries a
  name and a date and can no longer replace a decided check, and published figures are written
  by the workflow only (D-026).
- Dependencies stop below their next major version, so that a release of somebody else cannot
  break a new installation.
- An address that is a file (a PDF, a ZIP, an image) or an empty page gets verdict
  `unknown` and a sentence that says what it is; it was planned for a headless browser.
- An address that answers with JSON, RSS or Atom is read as the feed it is, with its
  records counted; it was planned for a headless browser too.
- A login page, a refusal, a "not found" and a page that robots.txt forbids are no longer
  described as if they had been read ("data in the raw HTML", "no public feed found").
- Connection problems say what happened and what to try: a name that cannot be found, a
  refused connection, a certificate that is not valid, https on a site that only speaks
  http, no answer in time. The report no longer claims that robots.txt disallows a path
  when robots.txt was never read.
- Mistyped addresses are caught before anything is sent, with a suggestion: `https//host`,
  `https:/host`, a space, a port that does not exist, two dots in a name.
- A console without UTF-8 gets the report; it got a traceback. `--json` is plain ASCII
  there.
- `scrapeplanner` without an address shows the help. Ctrl+C says that there is no report.
- `--delay` and `--timeout` take at most 3600 seconds; an infinite value stopped the run
  with an internal error.
- `--record` and `--profile` paths that cannot be written say why, before any request.
- A page larger than 5 MB says that only its first 5 MB was read.
- The plan's details are readable in a terminal of 80 columns.
- For contributors: `mypy` passes after a plain `uv sync`, and
  `python scripts/visuals/build.py` runs from a clean checkout.

## [0.2.1] - 2026-12-18

The fixes after the independent audit of 11 Dec 2026 (docs/decisions.md D-024; what is left
is in docs/audit-followup.md), and round 2 of the rules learned from the battle: the wrong
claims and the review queue of run `battle-2026-12-09-6` (9 Dec 2026), each rule generic
and tested on a case rebuilt from the recorded features. The `--json` output keeps
`schema_version` 1: it gains two skip reasons and one key (docs/output-formats.md says
which additions keep the version).

### Security

- Internal addresses: a redirect, a sitemap entry or a link that leads to a loopback,
  private, link-local or other non-public address is not requested, and the addresses a
  host resolves to are checked before every request. A run started on such an address
  itself may still use it. Skipped requests carry the reason `address`.
- Time limits: every request has a deadline as a whole (four times `--timeout`), not only
  per socket read, and a run stops sending after 180 seconds of transfer; a server that
  sends one byte at a time can no longer hold a run. Skipped requests carry the reason
  `deadline`.
- Hostile pages: HTML nested deeper than 512 elements is read to that depth; the patterns
  that took quadratic time on repeated tags are bounded; JSON-LD nested deeper than 100
  levels is skipped; a DOCTYPE anywhere in a sitemap is refused, not only in its first 2 KB.
- Text from a page or from the command line is printed as text: rich markup in it is shown
  as written, and terminal control characters are removed.
- The battle workflow: the jobs that load third-party pages hold a read-only key to the
  private data and run Chromium with its sandbox; their output reaches the job that writes
  as an encrypted artifact; a push starts the battle on `main` only.

### Fixed

- One malformed URL on a page (a link, a redirect, a sitemap entry) is skipped; it stopped
  the run with a traceback after requests were sent.
- A charset the codec cannot use (`charset=undefined`) falls back to the page's
  `<meta charset>`, then UTF-8; it stopped the run.
- Challenge pages: a page that answers 2xx with a challenge widget or marker among ordinary
  content is not called a challenge page; a challenge needs an error status or a page that
  is the check and little else.
- A page shell with almost no text and an external script is planned for a browser,
  whatever the id of its root element; a page with no text, script or link gets rendering
  `unknown`.
- A host that cannot be reached (no DNS answer, a TLS failure, a refused connection) gets
  verdict `unknown` and the risk "could not connect", not "not a fit" from a robots.txt
  treated as disallow-all; the risk says proxy settings are not used.
- A page that redirects to a URL robots.txt disallows is not a fit, as the README says; it
  was `unknown`.
- The profile keeps `http://` for a site served over http only.
- An unwritable `--profile` path is reported before any request is sent; it raised a
  traceback after the run.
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

- Exit codes: 0 for a good fit or a fit with care, 3 for unknown, 4 for not a fit, 2 for a
  usage error, 1 for a failure. Every verdict exited 0 before; a script that treats any
  non-zero code as a failure now sees 3 and 4 for those verdicts (README, Rules).
- `--json`: the skip reasons `address` and `deadline`, and `rendering.external_scripts`
  (the number of external scripts on the page).
- The README section is now "Battle-tested on real pages": 1,000 pages on 704 hosts, not
  "1,000 sites". Every rate is marked as measured on the pages the rules were written from
  until a run measures pages added after them. Undecided cases are shown and never counted
  as right; wrong claims are also given with every undecided case counted wrong; the plan
  rate has a second interval over whole domains; rendering is shown against the score of
  always answering "raw HTML"; the vendor and platform rows count only pages where one is
  named. The request estimate and the honest stop are no longer shown as rates: most of
  their cases compare the tool with itself.
- proof/ holds aggregates only: every category spans at least 5 pages on 5 registrable
  domains (smaller ones are folded into "other"), no label names a site, and the proof files
  carry a digest of the battle's code instead of a commit id.
- The README's recorded outputs (quick start and "A real run") replay the responses
  recorded on 8 Dec 2026 through the current code (`scripts/real_run.py`; a test fails when
  they are stale). "A real run" still showed what 0.1.1.dev0 printed: 200 requests from five
  Review records, where 0.2.0 plans 1,000 from the page's one Product.
- The README intro and FAQ quote the battle run of 12 Dec 2026 instead of run `008-sites`
  of 4 Nov 2026, whose per-site files are private.
- The battle's second reading (docs/battle.md, the truth table): a robot-check page that
  answers 200 is a challenge, and no plan is judged against it; the rendered page's list
  must be shown as text and is never a reviews carousel; inline state is read under more
  name keys and Nuxt 3 payloads are decoded; prices kept in cents match, and a free item
  matches on its name; a record's own page that names it at another price (the visitor's
  currency) matches; the battle records the rendering inputs (links, script bytes,
  `<noscript>`) so a stored run can be planned again.
- The live checks workflow runs on a push to `main` only, and only its one job may write.

### Added

- `python -m battle.rescore --run <run>`: judges a stored battle run again with the current
  planner and readings, without a request, and publishes it as a re-scored stored run
  (docs/battle.md, Re-scored stored runs). proof/ shows the re-score of
  `battle-2026-12-09-6`, named as such.
- A review label `undecided`, with its reason, for a case the reviewer's readings cannot
  decide: it stays open and counts as not worked.
- docs/output-formats.md: which additions keep `schema_version` 1, and that the command
  line and the two output formats are the only stable interface.

## [0.2.0] - 2026-12-11

The first release measured by the battle: the rules below came from its first runs, on
1,000 pages on 704 hosts (runs of 9 Dec 2026). Corrected in 0.2.1: the before and after
this release showed were judged by different versions of the battle's own code, and every
rate was measured on the pages the rules were written from.
The `--json` output keeps `schema_version` 1; a feed kind was added (`socrata_api`).

### Added

- The battle: every Saturday (the first scheduled run was on 12 Dec 2026) a GitHub
  Actions run checks scrapeplanner's plan on 1,000 public pages on 704 hosts in five tiers
  (practice sites, platform stores, JavaScript-heavy sites, public data sources, protected
  sites) and checks every claim by a second method: the recommended method is run and one
  record is matched against a plain browser load. Rates with 95% intervals per tier and per
  category are in `proof/`; the README section (named "Battle-tested on real pages" since
  0.2.1) shows the latest run. The per-site data is private.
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

[Unreleased]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.2.2...HEAD
[0.2.2]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/siddharthkumarx/scrapeplanner/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/siddharthkumarx/scrapeplanner/tree/v0.1.0
