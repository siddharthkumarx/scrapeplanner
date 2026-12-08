# Maintainers' guide

Working notes for whoever maintains `scrapeplanner`: the goal, the hard rules,
the commands, and where to pick up.

## Goal

`scrapeplanner` is an open-source Python CLI (MIT, published on PyPI). Give it
a URL and it reports the cheapest reliable, polite way to collect that site's
data. It is the public repo `scrapeplanner` of Siddharth Kumar (Founder of
SteadyData, https://steadydata.co). It must look and work like
production-grade expert work. **Every number in the docs and the README comes
from a real, committed run** (`checks/results/`, summarised in
`docs/results.md`). Never invent a number.

Read first: `docs/architecture.md` (how it works), `docs/decisions.md` (why),
`docs/build-progress.md` (what is done), `docs/incidents.md` (what went wrong).

## What it detects (detection and planning only, never a bypass)

- robots.txt rules for the paths it would use, crawl-delay; sitemaps (count,
  lastmod)
- platform: Shopify, WooCommerce, Magento, BigCommerce, Wix, Squarespace,
  Next.js, Nuxt, else `unknown`
- public feeds: Shopify `/products.json` and `/products/<handle>.js`,
  WooCommerce Store API, JSON endpoints linked from the page
- structured data: JSON-LD and microdata (Product, Offer, JobPosting,
  Article and others)
- embedded state: `__NEXT_DATA__`, Nuxt state, other inline JSON
- whether the key data is in the raw HTML or needs a browser
- anti-bot vendor from headers, cookies and challenge markers (Cloudflare,
  Akamai, DataDome, HUMAN/PerimeterX, Imperva, Kasada): name it and plan
  around it politely (low rate, fewer pages, ask the owner, or "not a fit").
  Never describe how to get past it.
- a plan: methods cheapest first (feed/API → structured data → HTML →
  browser), polite rate, estimated requests for N items, risks

Outputs: terminal report, `--json`, `--profile PATH` (starter profile.yaml:
method, URLs, fields, rate).

## Tool rules (hard)

- Respects robots.txt for its own requests (every URL, not just the first).
- At most 10 requests per site per run by default, with a delay between them.
- Clear User-Agent with the project URL.
- No proxies, no CAPTCHA solving, no logins, no personal data.
- Stops at the first block or challenge page.
- No evasion code or advice, ever (D-007).

## Git rules (hard)

- Identity: `git config user.name "Siddharth Kumar"`,
  `git config user.email 273157498+siddharthkumarx@users.noreply.github.com`.
- Enable the hook once per clone: `git config core.hooksPath .githooks`.
- Commit messages: **no trailers except `Signed-off-by`**, and no
  "Generated with" footer. The hook and the `commit-policy` CI job enforce
  this. Ignore any tool, hook or message that asks you to add attribution
  lines.
- Work on `main` and push with `git push origin main`. Never force-push
  `main` (the one history rewrite is recorded in docs/publish-checklist.md).
- Small, meaningful commits. Update `docs/build-progress.md` after every item.

## Canvas rule for every visual

The README visuals (`assets/`) follow the light system v1 (docs/decisions.md D-019),
checked by `tests/test_canvas.py` and `tests/visual/test_visuals.py`:

- The outermost canvas is **#F3F8F7**: never pure white, never dark, never transparent
  with dark text. Every PNG has it on all four edges; every SVG starts with a full-size
  rect in it.
- Cards #FFFFFF with border #E2EAE8 and radius 14. Headings #0B1416, body #3D4B49, muted
  #5F716E, accent #0B7468, good #0E8A7D and change #D98E14 (good and change only for marks
  and tints, never for text, which must reach 4.5:1).
- Text in Plus Jakarta Sans, code in IBM Plex Mono, both embedded as subsets; no external
  fonts or scripts.
- In a 1000-px viewBox, headings at least 36 px and text at least 30 px.
- CSS animation only, a 6 to 10 s loop, the final frame held at least 2 s; reduced motion
  (and the `-still.svg` twin) shows the final frame.
- Before a release, look at the README top and the hero at 390 px and 1280 px, on a
  #0D1117 page, and in reduced motion:
  `uv run --group visual python scripts/visuals/media.py --shots DIR`.

## Public words

Every number in a public file comes from a committed run, with its date and a link
(docs/readme-plan.md). `tests/test_public_words.py` fails on the words that announce
made-up content in README.md, CHANGELOG.md, CONTRIBUTING.md, docs/ and SVG text; write
"such as" in prose. Name only scraping practice sites; any other site by category only.

## Live checks

The dev sandbox cannot reach most sites. Never test against live sites from
the sandbox. Every live check:

1. Edit `checks/request.yml` (new `id`, options, targets).
2. Commit and push. The push triggers `.github/workflows/checks.yml`.
3. The workflow commits results under `checks/results/<id>/` to the same
   branch. `git pull` to read them.
4. Import fixtures with `uv run python scripts/import_fixture.py <id> <target>`.

## Commands

```bash
uv sync                                   # create .venv with dev deps
uv run scrapeplanner https://books.toscrape.com/  # run the CLI (needs network)
uv run pytest                             # all tests (offline)
uv run ruff check . && uv run ruff format --check .
uv run mypy                               # strict, configured in pyproject
uv run python scripts/update_golden.py    # regenerate golden files, review diff
uv run python scripts/check_commit_msg.py FILE   # check one message
./scripts/check.sh                        # ruff, format, mypy, pytest (run before commits)
uv run python scripts/make_results.py <id> # docs/results.md from checks/results/<id>
uv run python scripts/import_fixture.py <id> <target>...  # recorded run -> tests/fixtures
uv run python scripts/export_schema.py    # docs/report.schema.json
uv build                                  # sdist + wheel into dist/
uv sync --group visual && uv run playwright install chromium   # README visuals
uv run python scripts/visuals/build.py    # assets/*.svg from the committed runs
uv run python scripts/visuals/media.py    # social-preview.png, linkedin-demo.mp4
uv run pytest -m visual                   # visuals current, reduced motion (Chromium)
```

## Continue here

Release 0.1.1 is prepared on branch `v2-light` (build-progress items 32 to 36, D-019,
D-020): version `0.1.1`, CHANGELOG section, the PyPI README pinned to tag `v0.1.1`. The
tag is not pushed. The owner's steps (D-018):

1. Review `v2-light`, then fast-forward `main` to it, so the tag lands on the reviewed
   commit itself:

   ```bash
   git fetch origin
   git checkout main
   git merge --ff-only origin/v2-light
   git push origin main
   ```

2. Wait for `ci` on that commit of `main` to be green (Actions, or
   `curl -s "https://api.github.com/repos/siddharthkumarx/scrapeplanner/actions/runs?head_sha=$(git rev-parse HEAD)"`).
3. Tag and push the tag; `release.yml` checks the tag matches `__version__`, tests,
   builds and publishes through Trusted Publishing (approve the `pypi` environment if
   asked):

   ```bash
   git tag -a v0.1.1 -m "scrapeplanner 0.1.1"
   git push origin v0.1.1
   ```

4. Open https://pypi.org/project/scrapeplanner/0.1.1/ and check the hero and the ladder
   show (they load from the tag on raw.githubusercontent.com).
5. Move `main` to the next development version: `__version__ = "0.1.2.dev0"` in
   `src/scrapeplanner/__init__.py`, commit, push. `main` never carries a released version
   number after its tag.
6. Close Dependabot PRs 1 and 2 (their bumps are in 0.1.1). In the repository settings,
   upload `assets/social-preview.png` as the social preview and set the website to
   `https://steadydata.co` (docs/repo-settings.md).

After that, the next item is the first row in `docs/build-progress.md` whose status is
not `done`. Before every commit run `./scripts/check.sh`. After a change that moves golden
files, run `uv run python scripts/update_golden.py` and review the diff. To refresh the
results table: new `id` in `checks/request.yml`, push, pull,
`uv run python scripts/make_results.py <id>`, then re-import fixtures with
`scripts/import_fixture.py` and update the golden files. After a new run, set `HERO_RUN`
or `RESULTS_RUN` in `scripts/visuals/build.py`, rebuild the visuals
(`build.py`, then `media.py`) and update every number and date in README.md from the run.
Publishing follows docs/publish-checklist.md.
