<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/hero-still.svg">
    <img src="assets/hero.svg" width="760" alt="Recorded run 009-practice on the scraping practice site webscraper.io, 8 Dec 2026. A terminal types 'scrapeplanner https://webscraper.io/test-sites/e-commerce/static'; the report says verdict GOOD FIT, best method Structured data, platform unknown, 4 of 10 requests used. The plan lists five methods cheapest first and highlights Structured data: about 334 requests for 1,000 records, against 1,008 for HTML parsing.">
  </picture>
</p>

<h1 align="center">scrapeplanner</h1>

<p align="center"><b>scrapeplanner is a free, open-source Python CLI that reads a site's robots.txt, sitemaps, public feeds, structured data and anti-bot signals, and tells you the cheapest polite way to scrape it: which method, at what rate, and how many requests.</b></p>

<p align="center">
  <a href="https://pypi.org/project/scrapeplanner/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/scrapeplanner?style=flat&color=0B7468&label=PyPI"></a>
  <a href="https://github.com/siddharthkumarx/scrapeplanner/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/siddharthkumarx/scrapeplanner/ci.yml?branch=main&style=flat&label=CI"></a>
  <a href="pyproject.toml"><img alt="Python 3.11 to 3.14" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-0B7468?style=flat"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-0B7468?style=flat"></a>
</p>

<p align="center">
  <a href="#install-scrapeplanner">Install</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#a-real-run">A real run</a> ·
  <a href="#what-scrapeplanner-detects">What it detects</a> ·
  <a href="#how-it-picks-a-scraping-method">How it decides</a> ·
  <a href="#battle-tested-on-real-pages">Battle-tested</a> ·
  <a href="#how-it-compares-with-wappalyzer-wafw00f-and-extruct">How it compares</a> ·
  <a href="#faq">FAQ</a>
</p>

Give it one URL. It reads robots.txt, one page and one sitemap, tries the public feeds the
platform is known to have, names any anti-bot vendor, and prints a plan: collection methods
from cheapest to most expensive, a polite rate, and how many requests N records will take.
It stays within 10 requests per site and never tries to get past a block.

## Why plan before you scrape

Most of the time lost on a scraping job goes into the wrong method: a browser fleet for a
store that publishes `products.json`, CSS selectors for a job board with a public API, or a
week of work on a site that blocks every automated request anyway. Those answers are usually
on the first page.

In the battle run of 12 Dec 2026 ([`battle-2026-12-12`](proof/runs/battle-2026-12-12.json),
version 0.2.0) scrapeplanner sent 3,402 requests to the 810 public pages it reached, never
more than its cap of 10 on a page. On the webscraper.io practice store (run
[`009-practice`](checks/results/009-practice/), 8 Dec 2026) it found Product records in
microdata: about 334 requests for 1,000 products, against 1,008 for page-by-page HTML.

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

**Report** (first panel; the plan is in the hero above):

```text
╭─ scrapeplanner 0.2.2.dev0  ·  https://webscraper.io/test-sites/e-commerce/static ────────────────╮
│ Verdict      GOOD FIT                                                                            │
│ Best method  Structured data (JSON-LD / microdata)                                               │
│ Platform     unknown                                                                             │
│ Anti-bot     none seen                                                                           │
│ Rendering    data in the raw HTML                                                                │
│ Polite rate  1 request every 1s                                                                  │
│ This run     4/10 requests, 3.3s                                                                 │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
```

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
generated_by: scrapeplanner 0.2.2.dev0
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
  user_agent: scrapeplanner/0.2.2.dev0 (+https://github.com/siddharthkumarx/scrapeplanner)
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
- '3 records on the analysed page: about 334 listing pages'
- 'platform not recognised: no platform-specific feed was probed'
```

Useful options: `--items N` (records to estimate for, default 1000), `--delay S` (seconds
between requests, minimum 1), `--max-requests N` (default 10, hard cap 50), `--timeout S`.
Run `scrapeplanner --help` for all.

## A real run

The web-scraping.dev practice product page: the responses recorded on 8 Dec 2026
([`checks/results/009-practice/web-scraping-dev-product/`](checks/results/009-practice/web-scraping-dev-product/))
replayed through the current code, with that run's timings (100-column terminal; scroll
sideways on a phone). What the version of that day printed is kept in its `report.txt`. Its
robots.txt asks for 2 seconds between requests, and the plan follows it:

```text
╭─ scrapeplanner 0.2.2.dev0  ·  https://web-scraping.dev/product/1 ────────────────────────────────╮
│ Verdict      GOOD FIT                                                                            │
│ Best method  Structured data (JSON-LD / microdata)                                               │
│ Platform     unknown                                                                             │
│ Anti-bot     none seen                                                                           │
│ Rendering    data in the raw HTML                                                                │
│ Polite rate  1 request every 2s                                                                  │
│ This run     3/10 requests, 4.4s                                                                 │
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
│   3   Embedded JSON     no                         -        -   no large inline state            │
│   4   HTML              usable                 1,000   34 min   CSS selectors on                 │
│                                                                 server-rendered HTML (1,611      │
│                                                                 chars of text)                   │
│                                                                 - one detail page per record;    │
│                                                                 URLs from listing pages (count   │
│                                                                 not measured)                    │
│                                                                 - selectors break on redesigns;  │
│                                                                 prefer the methods above when    │
│                                                                 usable                           │
│   5   Browser           no                         -        -   not needed: data is available    │
│                                                                 without JavaScript               │
│                                                                                                  │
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
│ Review x5   json-ld: -                                                                           │
│ Product x1  json-ld: name, brand, image, description, offers.lowPrice, offers.priceCurrency,     │
│             offers.availability, aggregateRating.ratingValue                                     │
│ Rendering   schema.org records in the HTML: Product, Review; 1,611 characters of text, 28 links  │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭──────────────────────────────────────────────────────────────────────────────────────────────────╮
│ Risks                                                                                            │
│ - robots.txt asks for 2s between requests                                                        │
│ - platform not recognised: no platform-specific feed was probed                                  │
│ - reviews and job posts can name people: collect only the fields you need                        │
│                                                                                                  │
│ Next steps                                                                                       │
│ - Check the site's terms of service for data collection and reuse                                │
│ - Write a starter profile with --profile profile.yaml and review it                              │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯

 #   Status   Purpose    ms   URL
 ─────────────────────────────────────────────────────────────────
 1      200   robots    231   https://web-scraping.dev/robots.txt
 2      200   page      104   https://web-scraping.dev/product/1
 3      200   sitemap    52   https://web-scraping.dev/sitemap.xml
```

**How to read it**

- **Verdict**: `GOOD FIT` (a usable method and no bot management in the way),
  `POSSIBLE, WITH CARE` (bot management in front, a refused request, or only a browser
  works), `NOT A FIT` (blocked, challenged, or disallowed by robots.txt).
- **Plan**: every method, cheapest first. *Recommended* is the first one that can reach all
  N records; *usable* ones are fallbacks. "Req. for 1,000" is the number of requests for
  1,000 records (`--items`). Here both are 1,000: the page holds one product, so either
  method reads one detail page per record, 34 minutes at the 2 s robots.txt asks for.
  Structured data comes earlier in the plan's order, so it is the one recommended.
- **Rules**: what robots.txt allows for the paths the plan would use, its crawl-delay, and
  the sitemap it found. A disallowed path is never requested.
- **Data found**: the evidence: feeds that answered, schema.org records with their filled
  fields, embedded JSON, and how much text the raw HTML holds.
- **Risks / Next steps**: what to watch and what to do. Reviews can name people, so the
  report says to collect only the fields you need; on a blocked site it says to ask the
  owner for access or an export.
- **Request log**: every request the tool itself sent.

## What scrapeplanner detects

| Check | What it looks at | Why it matters |
|---|---|---|
| robots.txt and sitemaps | Rules for every path the plan would use, crawl-delay, request-rate; one sitemap or sitemap index (URL count, newest `lastmod`) | Decides what may be collected at all, the minimum delay, and how detail URLs can be found without crawling |
| Platform | Headers, cookies, generator tags, asset paths, the page URL: Shopify, WooCommerce, Magento 2, BigCommerce, Salesforce Commerce Cloud, Greenhouse, Lever, Ashby, CKAN, Socrata, Wix, Squarespace, Webflow, WordPress, Drupal, Hugo, Sphinx, Docusaurus, Next.js, Nuxt, Gatsby, Remix, SvelteKit, Astro, Angular, React, Vue, Lit | The platform says which public feeds exist and which page structure to expect |
| Public feeds and APIs | Shopify `/products.json` and `/products/<handle>.js`, WooCommerce Store API, WordPress REST, Greenhouse / Lever / Ashby job-board APIs, CKAN `package_search`, RSS / Atom / JSON feeds linked from the page; each is requested once and its shape checked | A working feed is usually the cheapest and most stable source, often all records in one or a few requests |
| Structured data | JSON-LD and microdata: Product, Offer, JobPosting, Article, Event, Recipe, LocalBusiness, ItemList and more, with which key fields are filled | Clean, typed fields straight from the HTML, no selectors to maintain |
| Embedded state | `__NEXT_DATA__`, Next.js flight data, Nuxt state, Apollo / Redux state, large `application/json` scripts | The full data model behind a page, often richer than what is shown |
| Raw HTML or browser | Visible text without JavaScript, empty app shells (`#root`, `#__next`), `<noscript>` warnings | Whether a plain HTTP client is enough or a headless browser is needed |
| Anti-bot vendor (detection only) | Headers, cookie names and block-page markers of Cloudflare, Akamai, DataDome, HUMAN/PerimeterX, Imperva, Kasada, AWS WAF, and a site's own CAPTCHA page; CDN-only vs bot management vs challenge | Sets a slower rate, caps requests per day, or says "not a fit". It never explains how to get past them |
| The plan | Methods cheapest first, polite rate, requests and hours for N records, risks, next steps | The decision you need before writing a scraper |

## How it picks a scraping method

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/ladder-still.svg">
    <img src="assets/ladder.svg" width="640" alt="Five methods from cheapest to most expensive: feed or API, structured data, embedded JSON, HTML, headless browser. The first one that works and reaches every record is recommended. Best method per page in battle run battle-2026-12-12 (810 pages reached, 12 Dec 2026): Feed / API 201, Structured data 81, Embedded JSON 120, HTML 261, Browser 33; 101 of 810 pages were not a fit.">
  </picture>
</p>

1. **Method ladder.** Feed / API → structured data → embedded JSON → HTML → browser. The
   first method that works and can reach all N records is recommended. A feed that only
   holds the latest entries (an RSS feed of 24 posts) is listed but marked partial.
2. **Polite rate.** At least 1 second between requests; more if robots.txt asks for it
   (`Crawl-delay`, `Request-rate`). With bot management in front of the site, or after a 429
   during the run, 5 seconds and at most 5,000 requests a day. One request at a time.
3. **Request estimate.** Pages needed for N records at the method's page size (250 per
   Shopify `products.json` page, 100 per WooCommerce or WordPress page, 1,000 per CKAN
   page, the records seen per listing page for structured data), plus the sitemap files
   needed to find detail pages. Time is requests × delay. When a feed reports its total, the
   estimate stops there.

The rules and thresholds are in [docs/architecture.md](docs/architecture.md) and the
reasons behind them in [docs/decisions.md](docs/decisions.md).

## Battle-tested on real pages

A GitHub Actions workflow runs scrapeplanner on 1,000 public pages on 704 hosts, sorted into five tiers that are kinds of site (from scraping practice sites to sites behind bot management), and checks each claim by a second method: it runs the recommended method on one listing page and looks for one of its records in a plain browser load of the same page ([how](docs/battle.md)). It runs every Saturday; the first scheduled run is [`battle-2026-12-12`](proof/runs/battle-2026-12-12.json). The latest published run is [`battle-2026-12-12`](proof/runs/battle-2026-12-12.json) (12 Dec 2026); every run is in **[proof/](proof/)**.

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/battle-still.svg">
    <img src="assets/battle.svg" width="760" alt="Battle run battle-2026-12-12, 12 Dec 2026: on 693 judged pages on 429 hosts, the recommended method returned records with one shown in the browser on 83.3% (95% interval 80.3 to 85.9% over pages, 77.2 to 87.7% over domains); 11 wrong claims and 105 undecided cases. Measured on the pages the rules were written from. Per tier: practice sites 93.7%; platform stores 82.6%; javascript-heavy sites 69.0%; public data sources 92.9%; protected sites 52.7%.">
  </picture>
</p>

**Read these numbers with care.**

- **Measured on known pages.** The rules of 0.2.0 and of the second round of fixes were written from the failures of runs on these same pages, and no page was held out, so every rate here is measured on pages the code was tuned on. It is not yet measured on pages the code has not seen; the first run on pages added after the rules will be.
- **Pages are not independent.** The 693 judged pages sit on 429 hosts and 420 registrable domains; the 7 largest domains hold 246 of them, and 147 are pages on one platform (shopify) that the tool reads alike. The Wilson interval treats every page as independent; resampling whole domains gives 77.2 to 87.7% for the first row.
- **Undecided cases are shown, never counted as right.** 105 cases could not be decided by the two readings or a review: the first row counts them as not worked, and wrong claims are 11 of 693 (1.6%) if none of them is wrong and 116 (16.7%) if every one is.

| Measure | Run `battle-2026-12-12`, 12 Dec 2026 | Undecided | 95% interval |
|---|---|---|---|
| Plan worked: the recommended method returned records, and one of them is shown in the browser load | **83.3%** (577 of 693) | 105 | 80.3 to 85.9% (pages); 77.2 to 87.7% (domains) |
| Wrong claims: the method returned nothing or no matching records while the page shows some | **11 of 693** (1.6%) | 105 | 0.9 to 2.8%; up to 16.7% if every undecided case is wrong |
| Rendering: pages that need a browser, found as such | **45.7%** (16 of 35) | 69 | 30.5 to 61.8% |
| Platform right, on pages where either reading names one | **92.8%** (410 of 442) | 26 | 90.0 to 94.8% |
| Anti-bot vendor right, on pages where the browser load saw one | **96.7%** (347 of 359) | 12 named but not seen | 94.2 to 98.1% |

All rendering answers together are right on 96.2%, but always answering "raw HTML" would score 94.5%: the row above is the part that tells them apart. Two checks are not shown as rates because most of their cases compare the tool with itself: the request estimate (the battle reuses the tool's page sizes and formula) and the honest stop on protected sites (most cases are the tool's own stop or its own delay). Their counts stay in proof/runs/.

Pages: 1,000 listed, 65 skipped because robots.txt disallows the page, 121 because their Terms forbid automated access, 810 reached on 528 hosts. Requests: 4,378 in total (3,402 by scrapeplanner, at most 10 on a page; 976 to verify), 5.4 per page on average, two seconds apart per host. The battle's browser loads also made 51,045 requests of their own (the scripts and data the pages load), which are counted but not paced.

| Tier (a kind of site) | Pages reached | Hosts reached | Judged | Plan worked (95% interval) | Undecided | Wrong claims |
|---|---|---|---|---|---|---|
| 1. Practice sites | 169 of 173 | 16 | 159 | 93.7% (88.8 to 96.5%) | 8 | 2 |
| 2. Platform stores | 190 of 190 | 190 | 184 | 82.6% (76.5 to 87.4%) | 29 | 3 |
| 3. JavaScript-heavy sites | 133 of 133 | 131 | 113 | 69.0% (60.0 to 76.8%) | 31 | 4 |
| 4. Public data sources | 197 of 197 | 70 | 182 | 92.9% (88.2 to 95.8%) | 12 | 1 |
| 5. Protected sites | 121 of 121 | 121 | 55 | 52.7% (39.8 to 65.3%) | 25 | 1 |

The site list and the per-site results are kept in a private repository ([privacy](docs/battle.md#privacy)): this repository keeps the aggregates of every run ([proof/](proof/), per tier and per kind of site) and the method. 217 cases of this run are open: neither the two readings nor a review has decided them.

## How it compares with Wappalyzer, wafw00f and extruct

| | scrapeplanner | Wappalyzer, BuiltWith | wafw00f | extruct | By hand in browser devtools |
|---|---|---|---|---|---|
| Recommends a collection method | Yes, cheapest first | No | No | No | Yes, by judgement |
| Estimates requests and time for N records | Yes | No | No | No | No |
| Names the platform | 28 platforms and frameworks | Far more technologies (their main job) | No | No | When you recognise it |
| Tries the platform's public feeds | Yes, each once | No | No | No | If you know them |
| Reads structured data | JSON-LD, microdata | No | No | JSON-LD, microdata, RDFa, microformats, OpenGraph | Yes |
| Names the anti-bot vendor | Yes, from ordinary requests | Some, as a technology | Yes, more vendors, by sending probe requests | No | Sometimes |
| Runs as | CLI | Browser extension, web service | CLI | Python library | Your browser |
| Licence | MIT | Proprietary | BSD-3-Clause | BSD-3-Clause | |

Wappalyzer and BuiltWith are the better fit to profile a site's full technology stack,
wafw00f to identify a web application firewall, and extruct to extract every structured-data
format. scrapeplanner combines the parts of each that decide how to collect the data, within
10 polite requests.

## Rules it follows

- **robots.txt for every request.** Each host's robots.txt is read before its first URL, and
  every URL is checked for the `scrapeplanner` user agent. If robots.txt cannot be read
  (401, 403, 5xx, timeout), everything is treated as disallowed. There is no option to
  ignore it.
- **At most 10 requests per site** by default, every redirect hop included
  (`--max-requests` up to 50).
- **A delay between requests**: 1 second or more, or the site's crawl-delay.
- **A clear User-Agent**: `scrapeplanner/<version> (+https://github.com/siddharthkumarx/scrapeplanner)`.
- **Stops at the first block or challenge.** Any 401, 403, 429 or 503, or a challenge page,
  ends the run; nothing more is sent.
- **Public addresses only.** A redirect or a sitemap URL that points to a loopback,
  private, link-local or reserved address is not followed, unless the URL you gave is on
  one.
- **Time limits.** A request is cut off after four times `--timeout`, however slowly the
  server sends, and a run spends at most 3 minutes on the network.
- **Detection only, never evasion.** No proxies, no CAPTCHA solving, no logins, no
  fingerprint tricks, no cookies sent back, no JavaScript executed, no personal data
  collected. Pull requests that add any of these are declined
  ([CONTRIBUTING.md](CONTRIBUTING.md)). It connects directly and ignores `HTTP_PROXY` and
  `HTTPS_PROXY`: behind a proxy that every connection must use it cannot reach a site, and
  says so (verdict unknown, exit code 3).

## Output formats

- **`--json`**: the full report. Top-level sections: `page`, `robots`, `sitemap`,
  `platform`, `antibot`, `structured`, `embedded`, `rendering`, `feeds`, `plan`, plus the
  request log (`requests`, `skipped`, `stopped`). It carries `schema_version`; the JSON
  Schema is [docs/report.schema.json](docs/report.schema.json).
- **`--profile PATH`**: a starter `profile.yaml` for a collector: `method`, `source.urls`
  (with pagination), `fields`, `rate`, `politeness` (user agent, robots, stop rules),
  `estimate` and `notes`. Review it before use.

Field-by-field description: [docs/output-formats.md](docs/output-formats.md).

Exit codes: 0 a plan (good fit, or possible with care); 1 the run failed; 2 a bad URL or
option; 3 unknown, nothing to plan from (no connection, or the page was not served); 4 not a
fit (blocked, challenged, or disallowed by robots.txt). The report is printed for 0, 3
and 4.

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
step is to ask the owner for access, an API key or a data export. In the battle run of
12 Dec 2026 ([`battle-2026-12-12`](proof/runs/battle-2026-12-12.json), version 0.2.0), 101 of
the 810 pages reached were not a fit.

**How accurate is platform detection?**
In the battle run of 12 Dec 2026 ([`battle-2026-12-12`](proof/runs/battle-2026-12-12.json),
version 0.2.0), on the 442 decided pages where the tool or the browser load named a platform,
the two agreed on 410 (92.8%, 95% interval 90.0 to 94.8%), measured on the pages the rules
were written from. Pages with no public marker are reported as `unknown` rather than
guessed.

**Does it run JavaScript or a browser?**
No. It reads the raw HTML and tells you when a browser would be needed, as it did for
quotes.toscrape.com/js/ in run `009-practice` (8 Dec 2026).

**Why did a run stop early?**
It stops at the first 401, 403, 429, 503 or challenge page, even on an optional probe. The
report says which URL refused and why; the plan keeps what was already learned.

**How is it different from scrapewatch?**
scrapeplanner runs once, before you write a scraper, and tells you how to collect the data.
[scrapewatch](https://pypi.org/project/scrapewatch/) runs with the scraper afterwards and
checks every run.

### Known limits

- It looks at one page per run. Point it at the listing or detail page you care about, not
  only the homepage.
- Estimates follow stated rules (page sizes, sitemap counts); a site can paginate
  differently. The report shows the inputs.
- Results depend on where it runs from: these numbers come from GitHub Actions runners,
  which some sites treat differently from a home connection.
- Platform detection covers the platforms listed above; anything else is `unknown`.

## Contributing

Bug reports, new platform signals and detection fixes are welcome; see
[CONTRIBUTING.md](CONTRIBUTING.md).

- **Architecture**: one polite fetcher, pure detectors (one module each), a planner, three
  outputs. See [docs/architecture.md](docs/architecture.md).
- **Adding a detector signal**: add a row to the signal table at the top of the module in
  `src/scrapeplanner/detectors/`, add a unit test with a minimal input, run
  `./scripts/check.sh`.
- **Tests and golden files**: `uv run pytest` runs everything offline. `tests/fixtures/`
  holds the recorded HTTP exchanges of the results run; `tests/golden/` replays them through
  the real analyzer and compares every report section. After an intended change, run
  `uv run python scripts/update_golden.py` and explain the diff.
- **Live checks** run only in GitHub Actions: edit `checks/request.yml`, push, and the
  workflow commits the results.
- **Releases**: tag `vX.Y.Z`; the release workflow tests, builds and publishes to PyPI
  through Trusted Publishing (no tokens in the repository).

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
  live price monitor by the same author.

Want this run for you? SteadyData: https://steadydata.co · hello@steadydata.co

---

<p align="center">Built and maintained by Siddharth Kumar, Founder of SteadyData · <a href="https://steadydata.co">https://steadydata.co</a></p>
