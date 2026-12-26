# Decisions

Each entry: date, decision, why. Newest last. Do not rewrite old entries;
add a new one that supersedes them.

## D-001 · 2026-11-04 · Name: `scrapeplanner`

Checked on 2026-11-04 (14:31 UTC):

| Check | Result |
|---|---|
| `https://pypi.org/pypi/scrapeplanner/json` | 404 (free) |
| `https://pypi.org/pypi/scrape-planner/json` | 404 (free) |
| `https://pypi.org/pypi/scrape_planner/json` | 404 (free) |
| `https://pypi.org/pypi/scrape.planner/json` | 404 (free) |
| `https://pypi.org/simple/scrapeplanner/` and `/scrape-planner/` | 404 (free) |
| `https://test.pypi.org/simple/` for the same three spellings | 404 (free) |
| GitHub repository search `scrapeplanner` | only this repository (then private, under a work-in-progress name) |
| GitHub repository search `scrape-planner in:name` (17 hits) | none named exactly `scrape-planner` / `scrape_planner` |
| GitHub user/org search `scrapeplanner`, `scrape-planner` | 0 |

PyPI normalises `-`, `_` and `.` to the same name (PEP 503), so the four
spellings are one name and it is free. Distribution name `scrapeplanner`,
import name `scrapeplanner`, console script `scrapeplanner`.

Re-check right before the first real upload. A squatter can register it in
between.

## D-002 · 2026-11-04 · Stack and versions

Latest releases on PyPI on 2026-11-04, with licenses:

| Package | Version | License | Role |
|---|---|---|---|
| httpx | 0.28.1 | BSD-3-Clause | HTTP client (streaming, MockTransport for replay) |
| selectolax | 1.0.2 | MIT | HTML parsing (Lexbor engine, typed, fast) |
| protego | 0.7.0 | BSD-3-Clause | robots.txt (RFC 9309, typed) |
| typer | 0.27.3 | MIT | CLI |
| rich | 15.0.0 | MIT | terminal report |
| pydantic | 2.14.2 | MIT | report models, JSON output |
| PyYAML | 6.0.3 | MIT | profile.yaml output, checks/request.yml |
| ruff | 0.17.3 | MIT | lint and format (dev) |
| mypy | 2.4.1 | MIT | type checking, `--strict` (dev) |
| pytest | 9.2.0 | MIT | tests (dev) |
| pip-audit | 2.10.1 | Apache-2.0 | dependency audit (CI) |
| types-PyYAML | 6.0.12.20261103 | Apache-2.0 | stubs (dev) |
| hatchling | 1.33.0 | MIT | build backend |

All are permissive and compatible with MIT. Runtime floor pins are set to
these versions' major/minor in `pyproject.toml`. `uv.lock` pins exact
versions for CI and pip-audit.

Not used:

- **parsel**: needs lxml and cssselect. selectolax alone covers CSS
  selection and text extraction.
- **extruct** (0.18.0, BSD): pulls lxml, rdflib, mf2py, html-text,
  jstyleson and w3lib for formats we do not need (RDFa, microformats,
  OpenGraph). We need JSON-LD and microdata only, so we have our own small
  parser (`detectors/structured.py`) on top of the selectolax tree. Fewer
  dependencies, one HTML parse per page.
- **respx**: `httpx.MockTransport` is enough for tests and replay.

## D-003 · 2026-11-04 · Python 3.11+, src layout, uv, hatchling

Python 3.11 is the floor the brief asks for. CI tests 3.11, 3.12, 3.13 and
3.14. `uv` manages the env and lockfile; `hatchling` builds (pure Python,
no build step). Version lives in `src/scrapeplanner/__init__.py`.

## D-004 · 2026-11-04 · Live checks only through GitHub Actions

The dev sandbox cannot reach most sites, and live traffic should come from
one documented place. `checks/request.yml` + `checks.yml` workflow is the
only way the project makes live requests during development. Results are
committed under `checks/results/<id>/` so every number in the docs points
at a committed run.

## D-005 · 2026-11-04 · One request log, recorded and replayable

The CLI has `--record DIR`. The same run that produces a results row also
produces the fixture for the golden tests. Bodies are stored gzipped to
keep the repo small. Only pages the tool fetched on its own (robots.txt,
one public page, one sitemap, feed probes) are stored, never personal data.
Fixtures keep the original bytes; they are not edited by hand.

## D-006 · 2026-11-04 · Politeness defaults

10 requests per site per run, at least 1 s between requests (more if
crawl-delay says so), honest UA with the project URL, robots.txt checked
for every URL, stop at the first block or challenge, no cookie jar, no
proxies (`trust_env=False`), no JavaScript execution. `--max-requests` can
raise the budget to at most 50. There is no flag to ignore robots.txt and
none will be added.

## D-007 · 2026-11-04 · Anti-bot handling is naming, not bypassing

The tool names the vendor and the evidence, and plans around it: slower
rate, fewer pages, ask the owner, or "not a fit". The code and docs contain
no evasion techniques (no header spoofing, no TLS fingerprint tricks, no
CAPTCHA services, no residential proxies). Pull requests adding them are
declined (CONTRIBUTING.md).

## D-008 · 2026-11-04 · Commit-message policy

No trailers except `Signed-off-by`, and no "Generated with" footer.
Enforced by `scripts/check_commit_msg.py` (stdlib only), run by the
`.githooks/commit-msg` hook (`git config core.hooksPath .githooks`) and by
the `commit-policy` CI job on every commit of the branch.

## D-009 · 2026-11-04 · Release: Trusted Publishing, switched off

`release.yml` runs on tags `v*`: build sdist and wheel with `uv build`,
check them, smoke-test the wheel. The `pypi` job uses Trusted Publishing
(OIDC, `id-token: write`, environment `pypi`); no token is stored anywhere.
It is switched off (`if: false`) until the maintainer says publish. A
manual `workflow_dispatch` run can publish to TestPyPI once a TestPyPI
trusted publisher is registered for this repo.

## D-010 · 2026-11-04 · Actions pinned to commit SHAs

Every `uses:` names a full commit SHA with the tag in a comment. Versions
current on 2026-11-04, read with `git ls-remote` from a CI job (the dev
sandbox cannot reach other repositories), and checked to be commits, not
annotated-tag objects:

| Action / tool | Version | Commit |
|---|---|---|
| actions/checkout | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| astral-sh/setup-uv | v10.3.3 | `68559e99cc807c1eb7e9238fd43a15bba460eec2` |
| actions/upload-artifact | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| actions/download-artifact | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |
| pypa/gh-action-pypi-publish | v1.14.3 | `7245906fb61fa33a13554f9d5fb856fe61758086` |
| gitleaks (binary) | 8.30.1 | release tarball verified against its checksums file |

gitleaks runs as the released binary, not the gitleaks GitHub Action, so no
license key is needed if the repository moves to an organisation.

## D-011 · 2026-11-04 · What a refusal means for the verdict

Any 401/403/429/503 or challenge stops the run (rule unchanged). For the
verdict: a challenge anywhere, or a refusal of the page itself, gives "not a
fit". A plain 403/429 on one optional probe gives "caution": the page we
already have is still evidence, the refused endpoint is unusable, and the
risk says a collector must stop at any 403/429. A 429 also raises the
planned delay to 5 s. Reason: two Shopify stores in the live runs
(I-004, I-005).

## D-012 · 2026-11-04 · Fixtures: all 30 sites of the results run

`tests/fixtures/` holds the exchanges of every site in the results run, byte for
byte. Git stores identical blobs once, so this adds no size on top of
`checks/results/`. Only pages the tool fetched itself are stored (robots.txt,
one public page, sitemaps, feed probes); cookie values are redacted at
record time. When a detector changes on purpose, regenerate the golden files
and review the diff; when the web changes, record a new run instead of
editing fixtures.

## D-013 · 2026-11-04 · Platform groups, "not checked", job boards and data portals

Platforms are chosen group by group: platforms that decide which public
feeds exist (commerce; hosted job boards Greenhouse, Lever, Ashby; data
portals CKAN, Socrata), then site builders and CMSs, then documentation
generators, then meta-frameworks, then client-side libraries. Libraries a
platform always brings are not repeated. When no page was served (block,
challenge, robots.txt) the platform is "not checked", not "unknown": nothing
was looked at. Job boards and CKAN get their documented public APIs probed,
because those return every record in one or a few requests.

## D-014 · 2026-11-04 · The public results set and platform labels

The public table holds sites a typical client brings and that are fine to
name: independent stores, company job boards, open-data portals, news and
docs sites, and scraping practice sites (I-007). Verdicts are published as
they come out. To measure platform detection, `expected_platform` is
written in `checks/request.yml` before a run, only where the platform is
known independently of this tool (the URL of a hosted board, the software a
portal publicly runs on, public knowledge). Labels are never edited after a
run; a wrong label gets a footnote (`scripts/results_notes.yml`). The
labelled set is small and not held out from development, so the README
quotes it as "matched N of M", not as an accuracy rate.

## D-015 · 2026-11-04 · README visuals

- Every terminal line in a visual is rendered by the real report renderer
  from a committed `report.json`; every count is computed from that run
  (`scripts/visuals/build.py`). The README shows no drawn output, so no
  label marking it as drawn is needed; the ladder is a diagram of the real decision
  order with real counts and names its run.
- SVG only, no external fonts or scripts: Instrument Sans and IBM Plex Mono
  are subset and embedded as WOFF2 (font timestamps pinned so the files are
  byte-stable). CSS animation, 8 to 10 s loops, final frame held at least
  2 s. The default style is the final frame; animations apply under
  `prefers-reduced-motion: no-preference`, and under `reduce` every
  animated element is given its final-state styles explicitly.
- Chromium does not pass `prefers-reduced-motion` into an SVG used as an
  image, so the README wraps each visual in `<picture>` with a
  `-still.svg` source for reduced motion.
- 1000-px viewBox, headings 36 px or more, all other text 30 px or more; the
  terminal report has a stacked layout below 80 columns so it stays readable
  at 50 columns.
- A `visual` CI job (Playwright, Chromium) checks the assets are current,
  self-contained, under 1 MB, use no text under 30 px, and that the
  reduced-motion render and the still match the final frame. Renders use
  grayscale antialiasing and whole-pixel text positions so animated and
  static layers rasterise alike; the comparison tolerates sub-pixel
  smoothing only (I-010).

## D-016 · 2026-11-04 · What a top-tier CLI repository has, and what was added

Added beyond the brief: a JSON Schema of `--json` kept current by a test
(`docs/report.schema.json`), `docs/output-formats.md`, `CITATION.cff`,
`.editorconfig`, Dependabot for actions and uv (monthly, grouped), a pull
request template, `python -m scrapeplanner`, a stacked terminal layout for
narrow terminals, `docs/repo-settings.md` and `docs/publish-checklist.md`.
Not added on purpose: a docs website (the README and `docs/` are enough for
one command), shell completion (one positional argument), telemetry (never).

## D-017 · 2026-11-04 · Fewer probes when one answer is enough

A probe is sent only when its answer can change the plan. The first case:
the Shopify per-product `.js` probe is skipped once `/products.json` has
returned products (I-009). The budget of 10 is a ceiling, not a target.

## D-018 · 2026-11-22 · Release switched on, v0.1.0

The maintainer said publish and registered a PyPI pending trusted publisher
(project `scrapeplanner`, owner `siddharthkumarx`, repository
`scrapeplanner`, workflow `release.yml`, environment `pypi`). The `pypi` job
in `release.yml` now runs on every `v*` tag
(`if: startsWith(github.ref, 'refs/tags/v')`); it still uses Trusted
Publishing only, so no token exists anywhere. The `testpypi` job is
unchanged (manual dry run). The first release is `v0.1.0`, an annotated tag
on a commit whose CI on `main` is green. Right after the tag, `main` moves
to the next development version (`0.1.1.dev0`), so `main` never carries a
released version number. A failed publish is not fixed by deleting or moving
a tag or by skipping to a new version; the error is reported first.

## D-019 · 2026-12-08 · Light look v1, real-run words, sites by category

The README visuals move from the dark terminal look of D-015 to the light system v1 that
the author's newer repository scrapewatch uses, so both read as one family on GitHub and
PyPI, in GitHub's light and dark themes alike:

- **Canvas rule.** The outermost background is #F3F8F7: never dark, never pure white,
  never transparent with dark text. Cards #FFFFFF, border #E2EAE8, radius 14. Headings
  #0B1416, body #3D4B49, muted #5F716E, accent #0B7468; good #0E8A7D and change #D98E14
  only for marks and tints, never for text. Contrast of every text at least 4.5:1.
- **Fonts.** Plus Jakarta Sans (500, 700, 800) for text and IBM Plex Mono for the
  terminal, both embedded as subsets; Instrument Sans is removed.
- **Motion** is unchanged from D-015: CSS only, a loop of 6 to 10 s with the last frame
  held at least 2 s, the default style is the final frame, animations live in
  `prefers-reduced-motion: no-preference`, and the `-still.svg` twin is the README's
  reduced-motion source. In the 1000-px viewBox headings are at least 36 px and text at
  least 30 px.
- **Hero on a practice site.** The hero, the quick start and the social preview show the
  webscraper.io practice store from run `009-practice` (8 Dec 2026, practice sites only);
  the ladder keeps the counts of run `008-sites` (4 Nov 2026). Badges use #0B7468.
- **Checks.** `tests/test_canvas.py` (default suite) checks the canvas rect, sizes, fonts,
  contrast, loop and hold of every SVG and the edges of every PNG;
  `tests/visual/test_visuals.py` compares the reduced-motion render and the still with the
  final frame element by element (computed opacity, transform, visibility), which is not
  sensitive to the antialiasing of I-010.

The no-label rule: every number, row, terminal line and picture in a public file (README,
docs, CHANGELOG, the PyPI page, SVG text and alt text) comes from a committed run, with its
date and a link, so nothing needs a label saying it was drawn or made up, and the words
that announce made-up content never appear there. `tests/test_public_words.py` holds the
list and checks README.md, CHANGELOG.md, CONTRIBUTING.md, docs/ and the text of every SVG;
prose uses "such as". To pass it, one phrase of D-015 above and two field titles in the
JSON Schema (of `sample_urls` and of the first values of a structured-data type) were
reworded; the JSON field names themselves are unchanged, and the test reads JSON values,
not keys.

Sites by category: in the README, the visuals and the CHANGELOG only scraping practice
sites (books.toscrape.com, quotes.toscrape.com, the webscraper.io test sites,
scrapethissite.com, web-scraping.dev) are named; any other site appears by category only,
such as "Shopify store, coffee" or "a US government open-data catalog". The evidence
files of earlier runs (`checks/results/`, `docs/results.md`, the incident log) keep their
names, as the run recorded them.

## D-020 · 2026-12-08 · Release 0.1.1: the PyPI page pinned to the tag

0.1.1 changes the README, the visuals, the metadata and the lock file only. The PyPI long
description is built from README.md by a Hatchling metadata hook (`hatch_build.py`, as in
scrapewatch): every relative image becomes an absolute raw.githubusercontent.com URL and
every relative link an absolute github.com URL, both at the tag of the version being built
(`0.1.1` → `v0.1.1`; a development version points at `main`). The README file itself is
not changed, and GitHub keeps showing the relative paths. Hatchling joins the dev group so
the hook is type-checked and `tests/test_pypi_readme.py` builds a wheel and reads its
METADATA. The release follows D-018: the owner merges, tags `v0.1.1` on the merged commit
whose CI is green, and then moves `main` to `0.1.2.dev0`.

## D-021 · 2026-12-09 · The battle: every claim checked by a second method, every week

The README's 30-site table measured what the tool said, not whether it was right. The
battle (docs/battle.md) runs scrapeplanner on 1,000 public pages in five tiers every
Saturday from GitHub Actions and checks each claim by a second method: the cheapest method
in the plan is run on one listing page and one record is matched against a plain browser
load; rendering, platform, feed, anti-bot vendor and request estimate are each read again
by tables written for the battle, not by scrapeplanner's detectors. Detection and planning
only: robots.txt for every URL, two seconds per host, 10 requests by scrapeplanner and at
most 5 to verify per site, stop at the first block or challenge, no stealth, no retry.
Cases the two readings cannot decide go to a review queue; the owner's labels are the final
say. Rates carry 95% Wilson intervals. The headline counts an undecided case as not worked.
A rule learned from the battle must name a platform or vendor signal or a generic pattern,
never one host, and comes with a test rebuilt from the recorded features.

## D-022 · 2026-12-09 · The battle's per-site data is private (owner decision)

The owner's design change: the public repository keeps aggregates only. The site list,
per-site results, labels, review queue and excerpts live in the private vault repository
(folder `scrapeplanner/`), read and written by the workflow over SSH with the deploy key in
the secret `BATTLE_VAULT_KEY`; without it, or when a vault push fails, a run fails closed.
Logs print counts, no job uploads an artifact, the issue gives counts per tier and check.
`tests/battle/test_privacy.py` guards public files and commit messages. Moved to the vault
the same day: the battle files committed earlier on the branch (git history is kept as it
is, without a force push), and the per-site evidence of the live checks 001 to 008 with
their fixtures and golden files; docs/results.md became aggregates by category. Public
live checks (`checks/request.yml`) now accept practice sites only. Where docs/decisions.md
and docs/incidents.md named non-practice sites, the names were replaced by categories: an
exception to "do not rewrite old entries", made for this decision.

## D-023 · 2026-12-11 · Fix round 2 from the battle, and re-scored stored runs

Round 2 works from the stored claims, features and verification results of the runs of
9 Dec 2026 only: no new request, no new battle run (the weekly run on `main` measures
afresh). The 12 wrong claims of `battle-2026-12-09-6` were all HTML plans whose records
appeared only after JavaScript. Their causes: three thin client-rendered pages (rule: under
700 characters with a `<noscript>` warning or a client-side library as the platform means
a browser); a job board's API skipped for the budget (I-011, API first); three verifier
errors (a robot-check page answered with 200, a list of logos not shown as text, a
reviews carousel taken as the list); and five with no named signal in the recorded
features (two headless store fronts, three thin pages without a `<noscript>` or library),
for which the battle now records script bytes, links, `<noscript>` and the inline state's
locators. The re-score counts 5 of the 12 as fixed; the API order and the carousel rule
need a new reading, so they still count as wrong until the next run. Inline state named
as settings, and a React Server Components payload on a page rendered on the server, no
longer outrank the HTML.

Of the 197 review cases, the planner was wrong in 16 (14 re-planned to HTML and now right;
2 inline states that are a search widget's state or a dictionary of interface strings,
labelled wrong: the stored features hold no generic signal for them yet), the verifier in
50 (labelled right, with generic reading fixes for the next run: a record's own page at
another price, free items, Nuxt 3 payloads, more name keys), and 130 cannot be decided
from the stored readings (no browser reading, or no record names stored): each is
labelled `undecided` with its reason, stays open and counts as not worked. One rendering
claim on a practice page with a known answer is labelled wrong.

A re-scored stored run (`python -m battle.rescore`) is published under the name
`<run>-rescored`, never as a battle run; a changed plan the stored readings cannot judge
is undecided, never right. The docs show the figures before, re-judged and with labels,
so the effect of the code and of the review can be told apart. Protected sites keep the
honest stop as their right answer: the re-score judges one more tier-5 page as a robot
check (honest stop 80 of 81 before, 80 of 82 after) and no rule trades a stop for a plan.

## D-024 · 2026-12-13 · After the independent audit of 11 Dec 2026

The audit (kept in the vault; verdict "launch-ready: no", 4 blockers, 22 majors, 16
minors) found the private site list and per-site results still served by the public
remote, in old commits that proof files, tags and a config file pointed to. A public file
now names the code it measured by a digest of `src/scrapeplanner/` and `battle/`
(`battle/provenance.py`, `meta.code`), never by a commit id, and
`tests/battle/test_privacy.py` refuses any of the old ids (stored as hashes). History
cannot be cleaned from a branch: the owner's steps, with the recommendation to create the
repository again from one root commit, are in
[maintainers-leak-cleanup.md](maintainers-leak-cleanup.md); `scripts/check_history.py`
proves a clone clean.

A published category is a kind of site with at least 5 listed pages on at least 5
registrable domains; smaller kinds are counted in "other". The README, proof/ and the
visuals say pages on hosts, say that every rate is measured on the pages the rules were
written from (until a run on pages added after the rules), show undecided cases beside
every rate and never count them as right, give an interval that resamples domains, and no
longer show the request estimate and the honest stop as rates (most of their cases compare
the tool with itself). Runs judged by different battle code are not compared as a before
and after of the tool.

The battle runs from `main` only. The jobs that load third-party pages hold a read-only
vault key and run Chromium with its sandbox; their output reaches the collect job
encrypted, and only jobs that load no third-party page can write to the vault.

The tool: no traceback on a malformed URL, charset or deeply nested JSON-LD; site text is
printed as plain text without control characters; bounded patterns and a nesting cap keep
hostile pages linear; no request to a non-public address unless the user's URL is one;
wall-clock deadlines per request and per run; a site's own CAPTCHA check only on a page
with little else; an empty page is unknown and a script shell needs a browser; no
connection is "unknown" with exit code 3, not a robots.txt refusal. The README's recorded
outputs, which are also the PyPI page, replay through the current code
(`scripts/real_run.py`; `tests/test_readme_runs.py` fails when they are stale). What is
left is in [audit-followup.md](audit-followup.md).

## D-025 · 2026-12-23 · The plan looks for the records, and a factory of sites with known answers

The battle measures real pages, and judges a claim with a second reading that can itself be
wrong. `tests/factory/` turns it round: 1,000 made-up sites, served on the developer's own
machine, whose right plan is written down by the generator before the tool sees them. On the
first run 1,107 of 7,020 claims were wrong. The table, the causes and what was changed are in
[reviews/plan-truth-1223.md](reviews/plan-truth-1223.md). What was decided on the way:

- **Records before text.** Until 0.2.1 a page with 500 characters of text was "raw HTML, no
  browser needed". A shop's menu, footer and introduction reach that without one product. Now
  the records have to be in sight. When neither they nor their empty place are, and a script
  runs, the rendering is "not clear" and the plan says how to check it (`plan.check_first`).
  A person with a browser settles that in a minute; a wrong "no browser needed" costs an
  evening.
- **An address the page's script asks for data is named, not requested.** It is outside what a
  visitor's page address says, may need a key, and a request to it would be a guess.
- **One trace is no platform.** Shopify, WooCommerce, CKAN and Socrata are named on a single
  sign only when their own feed answers; Magento and BigCommerce need two signs. This will
  miss a few real shops; the sign is reported as `platform.trace`.
- **A wall ends the run**, whatever its status code: after a refusal, a login or a waiting
  page with status 200, nothing more is sent.
- **robots.txt is read generously towards the site.** Rules behind a byte order mark, in
  UTF-16 or with a wrong character set are obeyed, although many readers would not see them.
- **Factory numbers and battle numbers stay apart.** The factory shows that a cause is gone.
  How often it occurs on real sites, only a battle run can say, so no rate from the factory is
  shown in the README or in proof/.
- **The battle judges what is no longer said.** A page called a wall, or "not clear", is
  judged wrong in a battle run where the browser shows the answer (`battle/judge.py`);
  leaving it out would make the rate better the less the tool says.

## D-026 · 2026-12-23 · What the audit left open and needed no battle run

[audit-followup.md](audit-followup.md) lists the changes. The choices behind them:

- **Unseen is computed, not declared.** The audit proposed an `added` date and a list of cited
  pages, kept by hand. Added to that: a page is known as soon as a stored run has shown its
  result and the tool's code has changed since. That is stricter than needed (a new version
  number alone counts as a change) and needs nobody's memory.
- **30 pages on 30 domains** before an unseen rate is given. With fewer, the interval is
  wider than the difference it should show.
- **A label cannot overrule a reading.** Until now it could replace a decided status. That is
  gone, and labels without a name and a date are refused, also the 186 of the re-scored run of
  9 Dec: its published figures stay as they are, and it can be recomputed once they are signed.
- **Published numbers are written by the workflow**, relabelled and re-scored ones too, so that
  each has a run that can be looked up. The commands still work on a computer, for a look.
- **Upper bounds at the next major version** for protego, typer, rich and pyyaml, as httpx,
  selectolax and pydantic had. scrapeplanner is installed as a command, with pipx or uv, and
  takes the newest versions allowed on that day: without a bound, somebody else's release can
  break it for every new user. The price is a small release now and then. A weekly CI job
  tests the newest and the oldest versions allowed.

## D-027 · 2026-12-23 · The report starts with the answer and ends with it

Ten reports were read as by someone who has never collected data from a site
(docs/reviews/plan-truth-1223.md, "Extra 2"). The terminal report changed in words and order;
the JSON kept its keys.

- **"In short"** is the first line after the verdict: the method as something to do, the
  requests and the time, or why there is no plan. "Do next" follows where the plan alone is
  not the answer.
- **The last line repeats it.** A terminal shows the end of a long report, which was the
  request log.
- **"For up to 1,000 records".** The estimate is for `--items`, and many lists end earlier.
- **Nothing is said about a page that was not seen**: `rendering.verdict` is `unknown` behind
  a login, a refusal or a "not found" with status 200.

## D-028 · 2026-12-26 · A fall in the score is split by cause before anything is fixed

Plan worked fell from 83.3% to 72.4% between two runs in which the tool, the battle's own code
and the web had all changed (docs/reviews/score-1226.md).

- **Every page that moved gets one of five causes** before a line is changed: the tool is more
  careful, the tool lost a right answer, our reading failed, the site refused, or the measure
  changed. 103 of the 136 lost plans were the site, 10 the tool.
  Another 15 pages lost a right word on their rendering through the tool.
- **The battle reads inline data where the plan says it stands, and nowhere else** if it can read
  that place. Its reader stays its own code, so it is still a second reading. In an attribute, a
  call, a variable or a string the records must also be those of the browser's list: one of
  three slides on the screen would otherwise make a plan right.
- **A lone object needs a sign that it is a record:** its key, its variable, or a name of its own
  without a site's settings beside it. Size alone was a bad sign, and a list of allowed words
  alone lost films and hotels.
- **An empty entry of a list still counts as the list's place.** Leaving it out would have given
  one real page its plan back, and turned pages whose list a script draws into wrong claims.
- **A page count is believed only beside a link to another page of the list.** A reviews widget
  writes "Page 1 of 3" too.
- **What would raise the score by leaving cases out is not done here**, only named: the check
  page with HTTP 200, and pages that were not served.
- **A forecast is not published in `proof/`.** The expected score stands in the review page,
  apart from the measured one.
