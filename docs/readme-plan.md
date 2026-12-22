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

1. Name, one quotable first sentence with the keywords, badges in #0B7468 (the battle badge
   reads its number and date from proof/README.md, so it follows every published run).
2. The hero SVG of a recorded run on a practice site (`009-practice`).
3. Install and a quick start (report panel; `--json` with a `jq` filter and `--profile`
   folded), from the recorded run. Then one small line on who builds it.
4. A real run: the full report, folded; how to read it is in docs/reading-a-report.md.
5. How it picks a method (the ladder SVG); what it detects is in docs/detection.md.
6. The battle section, written by `python -m battle.publish`.
7. Rules in short (all of them in docs/politeness.md), output formats, FAQ, known limits.
   The honest comparison table is in docs/comparison.md.
8. Contributing, security, licence, citation, see also.

## Visuals

- `assets/hero.svg`, `assets/ladder.svg`, their `-still.svg` twins, and
  `assets/social-preview.png` (1280 x 640), built by `scripts/visuals/build.py` and
  `scripts/visuals/media.py` from committed runs only.
- Canvas rule and motion: docs/maintainers.md "Canvas rule", docs/decisions.md D-019.

## The PyPI page

The long description is the README with image and link URLs made absolute and pinned to
the release tag at build time (`hatch_build.py`), so the PyPI page of a release shows that
release's visuals.
