<h1 align="center">scrapeplanner</h1>

<p align="center"><b>A free, open-source Python CLI that reads a site's robots.txt, sitemaps, public feeds, structured data and anti-bot signals, and tells you the cheapest polite way to scrape it: which method, at what rate, and how many requests.</b></p>

<p align="center">
  <a href="#battle-tested-on-real-pages"><img alt="Newest battle run: number of public pages reached, and the date" src="https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Fsiddharthkumarx%2Fscrapeplanner%2Fmain%2Fproof%2FREADME.md&search=%5C%7C%20%28%5Cd%7B4%7D-%5Cd%7B2%7D-%5Cd%7B2%7D%29%20%5C%7C%20published%20%5C%7C%20%28%5B%5Cd%2C%5D%2B%29%20of&replace=%242%20public%20pages%20on%20%241&label=battle%20tested%20on&color=0B7468"></a>
  <a href="https://pypi.org/project/scrapeplanner/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/scrapeplanner?style=flat&color=0B7468&label=PyPI"></a>
  <a href="https://github.com/siddharthkumarx/scrapeplanner/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/siddharthkumarx/scrapeplanner/ci.yml?branch=main&style=flat&label=CI"></a>
  <a href="pyproject.toml"><img alt="Python 3.11 to 3.14" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-0B7468?style=flat"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-0B7468?style=flat"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/hero-still.svg">
    <img src="assets/hero.svg" width="480" alt="Recorded run 009-practice on the scraping practice site webscraper.io, 8 Dec 2026. A terminal types 'scrapeplanner https://webscraper.io/test-sites/e-commerce/static'; the report says verdict GOOD FIT, best method Structured data, platform unknown, 4 of 10 requests used. The plan lists five methods cheapest first and highlights Structured data: about 334 requests for 1,000 records.">
  </picture>
</p>

## Install scrapeplanner

scrapeplanner is on [PyPI](https://pypi.org/project/scrapeplanner/) and needs Python 3.11 or
newer. Install it as a standalone command with pipx or uv, or into an environment with pip:

```bash
pipx install scrapeplanner
uv tool install scrapeplanner
pip install scrapeplanner
```

The latest code on `main`, from source:

```bash
pipx install git+https://github.com/siddharthkumarx/scrapeplanner
```

**Until 0.2.2 is on PyPI.** `pip install scrapeplanner` gives 0.2.1 (18 December 2026). This
page describes `main`, which will be released as 0.2.2 ([CHANGELOG](CHANGELOG.md)); until
then, install it from source as above.

## Quick start

```bash
scrapeplanner https://webscraper.io/test-sites/e-commerce/static                        # terminal report
scrapeplanner https://webscraper.io/test-sites/e-commerce/static --json > report.json   # full report as JSON
scrapeplanner https://webscraper.io/test-sites/e-commerce/static --profile profile.yaml # starter config
```

The outputs below replay the responses recorded from that page on 8 Dec 2026
([`checks/results/009-practice/webscraper-io-static/`](checks/results/009-practice/webscraper-io-static/))
through the current code, with the timings of that run. `scripts/real_run.py` writes them,
and a test fails when the code would print something else.

**Report** (first panel; the plan is in the picture above):

```text
╭─ scrapeplanner 0.2.2  ·  https://webscraper.io/test-sites/e-commerce/static ─────────────────────╮
│ Verdict      GOOD FIT                                                                            │
│ In short     Read the schema.org data in the pages: 3 records on this one, and no link to more   │
│              was seen: they may be all of them. No browser needed.                               │
│ Best method  Structured data (JSON-LD / microdata)                                               │
│ Platform     unknown                                                                             │
│ Anti-bot     none seen                                                                           │
│ Browser      no: the data is in the page's HTML                                                  │
│ Polite rate  1 request every 1s                                                                  │
│ This run     4 of at most 10 requests, 3.3s                                                      │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
```

<details>
<summary>The same run as JSON (<code>--json</code>) and as a starter config (<code>--profile</code>)</summary>

**`--json`**, a few of the fields (`jq` filter shown):

```bash
scrapeplanner https://webscraper.io/test-sites/e-commerce/static --json \
  | jq '{platform: .platform.name, verdict: .plan.verdict, recommended: .plan.recommended,
         requests_used, records: (.structured.items[0] | {type, source, count, fields})}'
```

```json
{
  "platform": "unknown",
  "verdict": "good",
  "recommended": "structured_data",
  "requests_used": 4,
  "records": {
    "type": "Product",
    "source": "microdata",
    "count": 3,
    "fields": [
      "name",
      "image",
      "description",
      "offers.price",
      "offers.priceCurrency"
    ]
  }
}
```

**`--profile profile.yaml`**, what the profile writer makes of that report:

```yaml
# Starter profile written by scrapeplanner. Review before use.
# Every value comes from one analysis run; re-run to refresh it.
profile_version: 1
generated_by: scrapeplanner 0.2.2
generated_at: '2026-12-08T22:56:35+00:00'
site: https://webscraper.io
verdict: good
method: structured_data
source:
  urls:
  - https://webscraper.io/test-sites/e-commerce/static
  discover_from_sitemap: https://webscraper.io/pages_sitemap.xml
fields:
- name
- image
- description
- offers.price
- offers.priceCurrency
rate:
  delay_seconds: 1.0
  concurrency: 1
  max_requests_per_day: null
  reason: default 1s between requests
politeness:
  user_agent: scrapeplanner/0.2.2 (+https://github.com/siddharthkumarx/scrapeplanner)
  respect_robots_txt: true
  crawl_delay: null
  stop_on:
  - challenge page
  - HTTP 401
  - HTTP 403
  - HTTP 429
  - HTTP 503
  'no':
  - proxies
  - CAPTCHA solving
  - logins
  - personal data
estimate:
  items: 1000
  requests: 334
  hours: 0.09
notes:
- '3 records on the analysed page, and no link to a next page: these may be all of them; if not, 1,000
  would take about 334 such pages'
- no known shop or blog system was recognised, so none of their feeds was tried
```

</details>

Useful options: `--items N` (records to estimate for, default 1000), `--delay S` (seconds
between requests, minimum 1), `--max-requests N` (default 10, hard cap 50), `--timeout S`.
Run `scrapeplanner --help` for all.

<sub>Built by Siddharth Kumar, Founder of [SteadyData](https://steadydata.co). SteadyData is a founder-led e-commerce price and stock monitoring service for DTC brands, Shopify stores and online retailers. [Want this for your competitors?](https://steadydata.co/contact/)</sub>

## A real run

The web-scraping.dev practice product page: the responses recorded on 8 Dec 2026
([`checks/results/009-practice/web-scraping-dev-product/`](checks/results/009-practice/web-scraping-dev-product/))
replayed through the current code, with that run's timings (100-column terminal; scroll
sideways on a phone). What the version of that day printed is kept in its `report.txt`. Its
robots.txt asks for 2 seconds between requests, and the plan follows it:

<details>
<summary>The full report: plan, rules, data found, risks, request log</summary>

```text
╭─ scrapeplanner 0.2.2  ·  https://web-scraping.dev/product/1 ─────────────────────────────────────╮
│ Verdict      GOOD FIT                                                                            │
│ In short     Read the schema.org data in the pages: 1,000 requests for up to 1,000 records, 34   │
│              min at the polite rate. No browser needed.                                          │
│ Best method  Structured data (JSON-LD / microdata)                                               │
│ Platform     unknown                                                                             │
│ Anti-bot     none seen                                                                           │
│ Browser      no: the data is in the page's HTML                                                  │
│ Polite rate  1 request every 2s                                                                  │
│ This run     3 of at most 10 requests, 4.4s                                                      │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭─ Plan (cheapest first) ──────────────────────────────────────────────────────────────────────────╮
│                                                                                                  │
│   #   Method            Status        Req. for 1,000     Time   Details                          │
│  ──────────────────────────────────────────────────────────────────────────────────────────────  │
│   1   Feed / API        no                         -        -   no public feed found             │
│   2   Structured data   recommended            1,000   34 min   Product in json-ld (1 on the     │
│                                                                 page)                            │
│                                                                 - one detail page per record;    │
│                                                                 URLs from listing pages (count   │
│                                                                 not measured)                    │
│   3   Embedded JSON     no                         -        -   no data in the page's scripts    │
│   4   HTML              usable                 1,000   34 min   CSS selectors on                 │
│                                                                 server-rendered HTML (1,611      │
│                                                                 chars of text)                   │
│                                                                 - one detail page per record;    │
│                                                                 URLs from listing pages (count   │
│                                                                 not measured)                    │
│                                                                 - breaks when the site changes   │
│                                                                 its layout                       │
│   5   Browser           no                         -        -   not needed: data is available    │
│                                                                 without JavaScript               │
│                                                                                                  │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭──────────────────────────────────────────────────────────────────────────────────────────────────╮
│ Next steps                                                                                       │
│ - Check the site's terms of service for data collection and reuse                                │
│ - Write a starter profile with --profile profile.yaml and review it                              │
│                                                                                                  │
│ Risks                                                                                            │
│ - robots.txt asks for 2s between requests                                                        │
│ - no known shop or blog system was recognised, so none of their feeds was tried                  │
│ - reviews and job posts can name people: collect only the fields you need                        │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭─ Rules ──────────────────────────────────────────────────────────────────────────────────────────╮
│ robots.txt      found (HTTP 200)                                                                 │
│ crawl-delay     2s                                                                               │
│   /product/1    allowed                                                                          │
│   /sitemap.xml  allowed                                                                          │
│ Sitemap         not XML                                                                          │
│                 https://web-scraping.dev/sitemap.xml                                             │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭─ Data found ─────────────────────────────────────────────────────────────────────────────────────╮
│ Review x5            json-ld: -                                                                  │
│ Product x1           json-ld: name, brand, image, description, offers.lowPrice,                  │
│                      offers.priceCurrency, offers.availability, aggregateRating.ratingValue      │
│ script#reviews-data  708 bytes                                                                   │
│ In the page          schema.org records in the HTML: Product, Review; one record in the raw HTML │
│                      (its heading is the name in its data)                                       │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯

 #   Status   Purpose    ms   URL
 ─────────────────────────────────────────────────────────────────
 1      200   robots    231   https://web-scraping.dev/robots.txt
 2      200   page      104   https://web-scraping.dev/product/1
 3      200   sitemap    52   https://web-scraping.dev/sitemap.xml


GOOD FIT  Read the schema.org data in the pages: 1,000 requests for up to 1,000 records, 34 min at
the polite rate. No browser needed.
```

</details>

What each part of the report means: [docs/reading-a-report.md](docs/reading-a-report.md).

## How it picks a scraping method

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/ladder-still.svg">
    <img src="assets/ladder.svg" width="640" alt="Five methods from cheapest to most expensive: feed or API, structured data, embedded JSON, HTML, headless browser. The first one that works and reaches every record is recommended. Best method per page in battle run battle-2026-12-26 (811 pages reached, 26 Dec 2026): Feed / API 100, Structured data 55, Embedded JSON 136, HTML 351, Browser 52; 97 of 811 pages were not a fit.">
  </picture>
</p>

1. **Method ladder.** Feed / API → structured data → embedded JSON → HTML → browser. The
   first method that works and can reach all N records is recommended.
2. **Polite rate.** At least 1 second between requests, more if robots.txt asks for it, and 5
   seconds with bot management in front of the site. One request at a time.
3. **Request estimate.** Pages needed for N records at the method's page size, plus the
   sitemap files needed to find them. Time is requests × delay.

What it detects (28 platforms and frameworks, public feeds, structured data, embedded state,
anti-bot vendors) and every threshold: [docs/detection.md](docs/detection.md).

## Battle-tested on real pages

A GitHub Actions workflow runs scrapeplanner on 1,000 public pages on 704 hosts, sorted into five tiers that are kinds of site (from scraping practice sites to sites behind bot management), and checks each claim by a second method: it runs the recommended method on one listing page and looks for one of its records in a plain browser load of the same page ([how](docs/battle.md)). It runs every Saturday; the first scheduled run is [`battle-2026-12-12`](proof/runs/battle-2026-12-12.json). The latest published run is [`battle-2026-12-26`](proof/runs/battle-2026-12-26.json) (26 Dec 2026); every run is in **[proof/](proof/)**.

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/battle-still.svg">
    <img src="assets/battle.svg" width="760" alt="Battle run battle-2026-12-26, 26 Dec 2026: on 691 judged pages on 424 hosts, the recommended method returned records with one shown in the browser on 72.4% (95% interval 68.9 to 75.6% over pages, 63.9 to 78.9% over domains); 5 wrong claims and 186 undecided cases. Measured on the pages the rules were written from. Per tier: practice sites 85.9%; platform stores 37.2%; javascript-heavy sites 83.8%; public data sources 92.8%; protected sites 57.1%.">
  </picture>
</p>

**Read these numbers with care.**

- **Measured on known pages.** The rules of 0.2.0 and of the second round of fixes were written from the failures of runs on these same pages, and no page was held out, so every rate here is measured on pages the code was tuned on. It is not yet measured on pages the code has not seen; the first run on pages added after the rules will be.
- **Pages are not independent.** The 691 judged pages sit on 424 hosts and 416 registrable domains; the 7 largest domains hold 245 of them, and 140 are pages on one platform (shopify) that the tool reads alike. The Wilson interval treats every page as independent; resampling whole domains gives 63.9 to 78.9% for the first row.
- **Undecided cases are shown, never counted as right.** 186 cases could not be decided by the two readings or a review: the first row counts them as not worked, and wrong claims are 5 of 691 (0.7%) if none of them is wrong and 191 (27.6%) if every one is.

| Measure | Run `battle-2026-12-26`, 26 Dec 2026 | Undecided | 95% interval |
|---|---|---|---|
| Plan worked: the recommended method returned records, and one of them is shown in the browser load | **72.4%** (500 of 691) | 186 | 68.9 to 75.6% (pages); 63.9 to 78.9% (domains) |
| Wrong claims: the method returned nothing or no matching records while the page shows some | **5 of 691** (0.7%) | 186 | 0.3 to 1.7%; up to 27.6% if every undecided case is wrong |
| Rendering: pages that need a browser, found as such | **52.8%** (19 of 36) | 148 | 37.0 to 68.0% |
| Platform right, on pages where either reading names one | **91.7%** (397 of 433) | 24 | 88.7 to 93.9% |
| Anti-bot vendor right, on pages where the browser load saw one | **94.1%** (257 of 273) | 10 named but not seen | 90.7 to 96.4% |

All rendering answers together are right on 92.5%, but always answering "raw HTML" would score 93.4%: the row above is the part that tells them apart. Two checks are not shown as rates because most of their cases compare the tool with itself: the request estimate (the battle reuses the tool's page sizes and formula) and the honest stop on protected sites (most cases are the tool's own stop or its own delay). Their counts stay in proof/runs/.

Pages: 1,000 listed, 65 skipped because robots.txt disallows the page, 121 because their Terms forbid automated access, 811 reached on 528 hosts. Requests: 3,997 in total (3,275 by scrapeplanner, at most 10 on a page; 722 to verify), 4.93 per page on average, two seconds apart per host. The battle's browser loads also made 35,418 requests of their own (the scripts and data the pages load), which are counted but not paced.

| Tier (a kind of site) | Pages reached | Hosts reached | Judged | Plan worked (95% interval) | Undecided | Wrong claims |
|---|---|---|---|---|---|---|
| 1. Practice sites | 170 of 173 | 16 | 163 | 85.9% (79.7 to 90.4%) | 22 | 1 |
| 2. Platform stores | 190 of 190 | 190 | 180 | 37.2% (30.5 to 44.5%) | 110 | 3 |
| 3. JavaScript-heavy sites | 133 of 133 | 131 | 111 | 83.8% (75.8 to 89.5%) | 18 | 0 |
| 4. Public data sources | 197 of 197 | 70 | 181 | 92.8% (88.1 to 95.8%) | 12 | 1 |
| 5. Protected sites | 121 of 121 | 121 | 56 | 57.1% (44.1 to 69.2%) | 24 | 0 |

The site list and the per-site results are kept in a private repository ([privacy](docs/battle.md#privacy)): this repository keeps the aggregates of every run ([proof/](proof/), per tier and per kind of site) and the method. 370 cases of this run are open: neither the two readings nor a review has decided them.

## Rules it follows

- **robots.txt for every request**, with no option to ignore it.
- **At most 10 requests per site** by default, and 1 second or more between them.
- **Stops at the first block or challenge**: any 401, 403, 429, 503 or challenge page.
- **A clear User-Agent**: `scrapeplanner/<version> (+https://github.com/siddharthkumarx/scrapeplanner)`.
- **Detection only, never evasion.** No proxies, no CAPTCHA solving, no logins, no
  fingerprint tricks, no personal data collected.

Every rule in full: [docs/politeness.md](docs/politeness.md).

## Output formats

`--json` writes the full report ([JSON Schema](docs/report.schema.json)); `--profile PATH`
writes a starter `profile.yaml` for a collector. Fields and exit codes:
[docs/output-formats.md](docs/output-formats.md).

## FAQ

**Is it legal to scrape a site?**
It depends on the country, the site's terms, and what the data is (personal data has its own
rules). This tool reads only public pages, follows robots.txt and stops at the first refusal,
and its report tells you to check the terms of service. It is not legal advice.

**Does it bypass anti-bot protection?**
No. It names the vendor from public signals (headers, cookie names, block pages) and plans
around it: a slower rate, fewer pages, asking the owner, or "not a fit". It contains no
evasion code and gives no evasion advice.

**What does "not a fit" mean?**
The site blocked or challenged the tool, or robots.txt disallows the page. The honest next
step is to ask the owner for access, an API key or a data export.

**Does it run JavaScript or a browser?**
No. It reads the raw HTML and tells you when a browser would be needed, as it did for
quotes.toscrape.com/js/ in run `009-practice` (8 Dec 2026).

**Why did a run stop early?**
It stops at the first 401, 403, 429, 503 or challenge page, even on an optional probe. The
report says which URL refused and why; the plan keeps what was already learned.

**How does it compare with Wappalyzer, BuiltWith, wafw00f and extruct?**
They profile a technology stack, name a firewall or extract structured data. scrapeplanner
combines the parts of each that decide how to collect the data. An honest table:
[docs/comparison.md](docs/comparison.md).

### Known limits

- It looks at one page per run. Point it at the listing or detail page you care about, not
  only the homepage.
- Estimates follow stated rules (page sizes, sitemap counts); a site can paginate
  differently. The report shows the inputs.
- Results depend on where it runs from: these numbers come from GitHub Actions runners,
  which some sites treat differently from a home connection.
- Platform detection covers the platforms in [docs/detection.md](docs/detection.md); anything
  else is `unknown`.

## Contributing

Bug reports, new platform signals and detection fixes are welcome: see
[CONTRIBUTING.md](CONTRIBUTING.md) for the steps and [docs/architecture.md](docs/architecture.md)
for the design.

[Security policy](SECURITY.md) · [Changelog](CHANGELOG.md) ·
[Code of conduct](CODE_OF_CONDUCT.md) · [Results](docs/results.md) · To cite scrapeplanner,
use [CITATION.cff](CITATION.cff).

## License

MIT, see [LICENSE](LICENSE). Fonts and logos in the visuals are listed in
[assets/LICENSES.md](assets/LICENSES.md).

## See also

- [scrapewatch](https://pypi.org/project/scrapewatch/) watches the runs after the plan: it
  catches block and captcha pages that look like success and holds bad data back.
- [ecommerce-price-monitor](https://github.com/siddharthkumarx/ecommerce-price-monitor), a
  live price monitor by the same author ([see it live](https://steadydata.co/live-data/)).
