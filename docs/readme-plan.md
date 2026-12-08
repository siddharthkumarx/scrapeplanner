# README plan

The owner's README rules for v0.1.1 (2026-12-08), the same standard as the author's
scrapewatch. The README follows them; the reasons are in docs/decisions.md D-019.

## Readers and goal

Python developers and data teams who are about to write a scraper come first; buyers of a
managed data service second. Plain English, professional, with motion. No "expert",
"industry-leading", "AI-powered" or "100%": the numbers speak.

## The real-data rule (permanent)

- Every number, row, terminal line and picture in a public file (README, docs, CHANGELOG,
  the PyPI page, SVG text and alt text) comes from a committed run under
  `checks/results/<id>/`, with its date and a link.
- The words that announce made-up content never appear in public files;
  `tests/test_public_words.py` holds the list. Write "such as" in prose.
- Scraping practice sites (books.toscrape.com, quotes.toscrape.com, the webscraper.io test
  sites, scrapethissite.com, web-scraping.dev) can be named. Every other site appears by
  category only, such as "Shopify store, coffee".
- Detection only, polite requests; never a word on getting past a block.

## Order

1. Animated hero SVG of a recorded run on a practice site (`009-practice`).
2. Name, then one quotable first sentence with the keywords: "scrapeplanner is a free,
   open-source Python CLI that reads a site's robots.txt, sitemaps, public feeds,
   structured data and anti-bot signals, and tells you the cheapest polite way to scrape
   it: which method, at what rate, and how many requests." Badges in #0B7468: PyPI, CI,
   Python versions, MIT.
3. Why plan before you scrape, with dated, linked numbers.
4. Install and a quick start (report panel, `--json` with a `jq` filter, `--profile`),
   from the recorded run.
5. A real run: a full report from the recorded run, and how to read it.
6. What it detects; how it picks a method (the ladder SVG).
7. Results on 30 public sites, dated and linked; the December practice run.
8. How it compares: an honest table, with what each other tool does better.
9. Rules it follows, output formats, FAQ (a one-sentence answer first), known limits.
10. Contributing, security, licence, citation.
11. See also: scrapewatch (https://pypi.org/project/scrapewatch/, watches the runs after
    the plan) and the live price monitor siddharthkumarx/ecommerce-price-monitor.
12. One line: "Want this run for you? SteadyData: https://steadydata.co ·
    hello@steadydata.co".
13. Footer: "Built and maintained by Siddharth Kumar, Founder of SteadyData ·
    https://steadydata.co". The same author line is in pyproject.toml and CITATION.cff.

## Visuals

- `assets/hero.svg`, `assets/ladder.svg`, their `-still.svg` twins, and
  `assets/social-preview.png` (1280 x 640), built by `scripts/visuals/build.py` and
  `scripts/visuals/media.py` from committed runs only.
- Canvas rule and motion: docs/maintainers.md "Canvas rule", docs/decisions.md D-019.

## The PyPI page

The long description is the README with image and link URLs made absolute and pinned to
the release tag at build time (`hatch_build.py`), so the PyPI page of a release shows that
release's visuals.
