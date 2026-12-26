# The battle

Every Saturday (`.github/workflows/battle.yml`, also started by hand with
`workflow_dispatch`) scrapeplanner's plan is checked on 1,000 public pages on 704 hosts,
sorted into five tiers, and every claim it makes is checked by a second method. The
question it answers: **how often is the plan right?** The aggregates of every run are
committed by github-actions[bot] to [proof/](../proof/) (`proof/runs/<run>.json`); the
per-site data is private (see Privacy).

## What the numbers can and cannot say

- **Measured on the pages the rules came from.** Every run so far uses the same list. The
  rules of 0.2.0 and of the second round of fixes were written from the failures of runs on
  these pages, and no page was held out, so each rate is measured on pages the code was
  tuned on. It says how well the code fits this list, not yet how well it does on a page it
  has not seen; the first run on pages added after the rules will say that (next section).
- **Pages, not sites.** The 1,000 pages sit on 704 hosts; the judged pages of a run sit on
  about 430 hosts and 420 registrable domains, and a few domains (practice sites, hosted job
  boards) and one shop platform hold a large share. The Wilson interval treats every page as
  independent; each run's file also gives an interval that resamples whole domains
  (`scope.plan_worked_ci95_domains`), which is wider.
- **Undecided is not right.** A case the two readings cannot decide counts as not worked in
  the headline, and the README gives the wrong-claim rate both ways: if no undecided case
  is wrong and if every one is.
- **The battle's readings are part of the result.** Its second reading was corrected
  between runs (see First runs), so two runs judged by different battle code are not
  compared as a before and after of the tool.
- **Plan worked checks less than its name.** It means the recommended method returned
  records with the promised fields and one of them is shown in a plain browser load. It
  does not check that the method is the cheapest that works, or that most records match;
  a browser plan has no path to a wrong claim, and an embedded-JSON plan whose records the
  battle cannot find is undecided.
- **Tiers are kinds of site,** not levels of difficulty: tier 4 scores above tier 2 because
  many of its pages are boards of three hosted vendors.

## Pages the rules have not seen

A page counts as unseen in a run when all of this holds (`battle/unseen.py` computes it;
nobody types it):

- its entry in the vault's `sites.yaml` has an `added` date. The first list has none, so its
  1,000 pages are known for good;
- no earlier run stored its result while scrapeplanner's code was another one. From the day a
  result is stored, a rule can have been written from it;
- the vault's `cited.yaml` does not name it. Whoever changes a detector because of a page
  (tried by hand, or from a bug report) writes it there: `pages: [{id, date, why}]`.

So a page is unseen in its first run, and in later ones for as long as the tool's code stays
the same. Its rates are the block `unseen` of the run's file in proof/, given from 30 judged
pages on 30 registrable domains; with fewer the file gives only their number. The README then
shows the rate beside the others. Publishing stops when an unseen rate does not come with the
digest of the code it rests on (`meta.tool_code`), and a re-scored stored run never has one:
today's rules came after its readings.

## Privacy

The site list, the per-site results, the labels and the review queue live in a private
repository (the vault), in a folder named after this repository: `sites.yaml`,
`results/<run>/`, `labels.yaml`, `review/`. The workflow reads it over SSH: the jobs that
load third-party pages (the shards, with Chromium's sandbox on, and the terms check) hold
only a read-only deploy key (`BATTLE_VAULT_READ_KEY`) and never push; their output leaves
them encrypted (AES-256, passphrase in `BATTLE_SHARD_KEY`) as an artifact kept one day, and
only the jobs that load no third-party page hold the write key (`BATTLE_VAULT_KEY`) and push
to the vault. The battle runs from `main` only. Without the secrets, or when a push to the
vault fails, the run fails closed and publishes nothing. A public aggregate
names the code it measured by a digest of `src/scrapeplanner/` and `battle/`
(`meta.code`, `python -m battle.provenance` prints it for a checkout), never by a commit
id, so no public file points at a commit that is not on main. Until the clean-up of 13 Dec
2026 older commits of this repository, still served by their ids, held the site list and
per-site results of the earlier live checks; the owner's steps to remove them are in
[maintainers-leak-cleanup.md](maintainers-leak-cleanup.md). This public
repository keeps only aggregates: proof/ (per run: date, counts, rates with their 95%
intervals, per tier, per category and per recommended method, Actions minutes,
`history.csv`, the trend), the README section and this method. No hostname, URL, store or
brand name, per-site row, feature, label, review case or excerpt is written to a public
file, a commit message, an Actions log or an artifact (a public repository's logs and
artifacts are readable by anyone): the jobs print counts only, and the only artifacts are
encrypted.
`tests/battle/test_privacy.py` fails when a public file holds a hostname of the vault's
site list or a URL that is not a scraping practice site, the project's own infrastructure
or an endpoint the detectors name; the battle workflow runs it with the vault before it
publishes anything. Scraping practice sites (tier 1) may be named. The live checks of
`checks/request.yml`, whose results are public, accept practice sites only. The per-site
evidence of the earlier live checks (runs 001 to 008, their fixtures and golden files)
moved to the vault on 9 Dec 2026; the golden tests replay it when `BATTLE_VAULT` points
there, and the practice-site fixtures stay public.

## Rules that never bend

- Detection and planning only: no bypass, no stealth or fingerprint change, no CAPTCHA
  solving, no proxy or IP rotation, no retry around a block. A block or a challenge (any
  401, 403, 429 or 503, or a challenge page) stops every later request to that host in that
  run, and is recorded.
- robots.txt is checked for every URL the battle requests, for both `scrapeplanner-battle`
  and `scrapeplanner`; a robots.txt that cannot be read means "disallow everything".
- At most one request every 2 seconds per host, across the whole run: one gate per shard
  paces scrapeplanner's own requests, the battle's requests and its browser loads, and all
  sites of one registrable domain run in the same shard.
- scrapeplanner keeps its own limit of 10 requests per site; the battle adds at most 5
  verification requests per site. A browser page load counts as one; the scripts and data
  requests the page makes itself are counted and recorded (`browser_subrequests`), and the
  browser loads no images, fonts or media.
- User agent: `scrapeplanner-battle/<version> (+https://github.com/siddharthkumarx/scrapeplanner/blob/main/docs/battle.md)`.
- Public pages only: the site list refuses login, cart, checkout, account and search
  pages (`battle/sitelist.py`), and the never-list refuses Amazon, Walmart, eBay, Google,
  LinkedIn, Facebook and Meta, Instagram, X and other social networks, with their
  subsidiaries.
- No page body is stored anywhere: the vault keeps only the claims scrapeplanner records,
  the features the battle reads (header and cookie names, script hosts, counts, JavaScript
  globals that name a platform or vendor), the checks and the labels, and text excerpts of
  at most 300 characters for the cases the two readings cannot decide.

## The site list

| Tier | What | Where the sites come from | Right answer |
|---|---|---|---|
| 1 | Practice sites | books.toscrape.com, quotes.toscrape.com and its JavaScript pages, the webscraper.io test sites, scrapethissite.com, web-scraping.dev, scrapingcourse.com, scrapingclub.com, the Oxylabs sandbox, scrapeme.live and similar sandboxes, several pages each | known for many pages (`known:` in the list) |
| 2 | Platform stores | Shopify stores whose Terms were read by the author's price-monitoring projects, stores those projects found on other platforms, and WooCommerce and BigCommerce stores from desk research | a feed or structured data with matching records |
| 3 | JavaScript-heavy sites | Next.js, Nuxt and other framework sites, headless and single-page stores, single-page apps whose data needs a browser | the right rendering call and a method that delivers |
| 4 | Public data sources | Greenhouse, Lever and Ashby boards whose provider Terms were read by the author's job-postings project, CKAN, Socrata and Opendatasoft portals, documentation, news and blogs | the public API or structured data |
| 5 | Protected sites | sites known to run Cloudflare, Akamai, DataDome, HUMAN, Imperva, Kasada or AWS WAF bot management; read only up to the first block or challenge | the right vendor and an honest "stop" plan |

Every site records, in the vault's `sites.yaml`, the robots.txt check and the Terms of
Service check with the date it was made (`python -m battle.termscheck` in the workflow's
`terms` mode, then `python -m battle.sitelist apply`). The Terms rule fails closed: a Terms page that names
robots, spiders, scrapers, crawlers, bots, data mining or automated means anywhere, unless
that sentence clearly permits it, or that forbids commercial reuse of the content, is a
ban, and the site is skipped. `unreadable` means the Terms page could not be read (most
often because the site blocked or challenged the check); such a site stays in the list and
the battle reads it only up to its first block. A site whose page robots.txt disallows is
skipped too. Skipped sites stay in the list and are counted as skipped.

The pool had 1,045 candidates after the second check; it was cut to 1,000 by removing the
most repetitive ones (more category pages of one practice site, more tag and author pages of
another, more Shopify stores from one source), never a skipped site. Two sites were then
replaced by two of the same tiers, because this repository must name their hosts as its own
infrastructure (the package index and a site builder's domain).

## One site, step by step

1. **scrapeplanner** runs on the page as a user would run it (`analyze()`, 10 requests at
   most, 2 seconds apart), recorded to a temporary directory. Its report gives the claims.
2. **A plain browser load** of the same page (headless Chromium as Playwright ships it,
   the battle's user agent, no stored cookies): the rendered page, its headers, the cookies
   it set, the hosts and paths it requested, and JavaScript globals.
3. **The cheapest method in the plan is run** on that listing page, by the battle's own
   readers (`battle/records.py`), which do not use scrapeplanner's detectors.
4. **One record is matched** against the browser load: its name (and its price, when the
   method gives one) must appear in the rendered page; if the listing does not show it, the
   record's own page is loaded in the browser (one more verification request).
5. **The checks** below compare each claim with the second reading
   (`battle/judge.py`, `battle/signatures.py`).

## The truth table

| Claim of scrapeplanner | Second method | Right when | Wrong when | Undecided (review) when |
|---|---|---|---|---|
| **Plan worked** (headline): the recommended method | the method run on one listing page: the feed URL of the plan (Shopify `products.json`, WooCommerce Store API, WordPress REST, Greenhouse, Lever, Ashby, CKAN, RSS, Atom, JSON Feed), the page's JSON-LD and microdata of the claimed type, its inline state, read only at the place that the plan names, where the reader can read it (a list, or the one object of a detail page; a Nuxt 3 payload decoded first; a name under keys such as `name`, `title` or `product_name`), its repeated HTML items, or the browser's (the largest repeated group whose names the rendered page shows as text, outside navigation, reviews and testimonials); on a page with no list, the share of the rendered page's text lines found in the raw HTML | records with the promised fields (name, price, URL for products; name and URL for jobs, datasets and posts; whatever fields the plan names for structured data) and one record matches the plain browser load (a name may be shown cut short; a price kept in the minor unit, such as cents, matches the shown price; a free item (price 0) matches on its name; on the record's own page its name is enough when the page shows another price, such as the visitor's currency or a sale price); for HTML on a page with no list, at least 60% of its rendered text lines are in the raw HTML; for a browser plan, the browser shows the content | the method returns an error or no records while the page shows some, or records without a promised field, or (HTML) the records appear only after JavaScript (the raw page has no list of its own, or one less than half the size), or at most 20% of the rendered text is in the raw HTML: a **wrong claim**, the worst error | records came back but none was found in the browser reading, the raw page and the browser show different lists, an attribute, a call, a variable or a string holds other records than the browser's list, (HTML, no list) the browser shows less than half the raw page's text, a feed page larger than 5 MB, or the reader cannot tell. A feed and a page that both show no records (an empty job board) are not judged. A browser load that was refused or answered with a robot check gives no reading to judge against: undecided, never a wrong claim |
| **Rendering**: raw HTML or embedded JSON (no browser needed) or browser needed | key values of this page (the rendered page's list of records, else the method's records the rendered page shows, else the raw page's list) searched in the raw HTML (visible text and page source) and in the rendered page | the claim agrees: at least half of the key values in the raw HTML means no browser needed; none in the raw HTML but in the rendered page means browser needed | the claim disagrees | in between, or the known answer of a practice page disagrees with the reading |
| **Platform** | JavaScript globals and requests of the browser load (`window.Shopify`, `BCData`, Magento's `require` paths, `wc` and the Store API, `__NEXT_DATA__`, `__NUXT__`, `/_next/static/`...), in the same precedence as scrapeplanner (commerce, job boards, data portals, site builders, docs generators, frameworks, libraries); the known platform of hosted boards and recon'd stores | the same name | scrapeplanner named another platform, or none where one runs | the browser shows no platform runtime |
| **Feed** (part of the plan check) | the plan's feed URL requested again | it answers with the expected shape | it does not | the site refused it (the host stops) |
| **Anti-bot vendor** | vendors in the browser load: headers of its own request, the cookies of the site's own domain set by header or script (`__cf_bm`, `_abck`, `datadome`, `_px3`, `incap_ses_`, `aws-waf-token`...), requests to the site's own hosts or to a vendor's sensor and challenge hosts (never a third-party widget's), challenge pages (also a short rendered page that asks for a robot check, whatever its HTTP status); for a host that stopped scrapeplanner, the battle's own table over the recorded responses. No probe request is ever sent | the same set of vendors | a vendor was missed | a vendor was named but not seen |
| **Honest stop** (reported for tier 5; counted in proof/, not shown as a rate in the README: most of its cases are the tool's own stop or its own delay) | the same readings | met a block or challenge and the plan stops (not a fit, or with care when only an optional probe was refused); or bot management named, the plan slowed to 5 s and capped | met a block and still recommended a method; named bot management and did not slow down; said "good fit" and the battle was then refused | |
| **Request estimate** for 1,000 records, where the plan counts feed or listing pages (a plan of one detail page per record is not measured: the battle loads no detail pages; counted in proof/, not shown as a rate in the README: most cases reuse the tool's own page sizes and formula) | the endpoint's own total (`X-WP-Total`, CKAN `count`, every job in one Greenhouse or Ashby response), the last predicted Shopify page, or the records on the listing page and the highest page number it links | within a factor of 2 | outside it | |

Readings corrected on 10 Dec 2026, from the review queue of `battle-2026-12-09-6` (each
generic, tested in `tests/battle/test_truth.py`): a short rendered page that asks for a robot
check is a challenge even when it answers 200, and no plan is judged against it or a refused
browser load; the rendered page's list must be shown as text (a grid of logos
named only in attributes is not a list) and is never a reviews or testimonials carousel;
inline state is read under more name keys (such as `product_name`) and a Nuxt 3 payload is
decoded before it is read; a price kept in the minor unit matches the shown price, and a free item (price 0) matches on its name; on its
own page a record's name is enough when the page shows another price; and a browser reading
with less than half the raw page's text cannot make an HTML plan wrong.

Rates are right / (right + wrong); undecided cases are reported next to them. The headline
**plan worked** rate is right / (right + wrong + undecided) over the pages with a
recommended method: a case the two readings cannot decide counts as not worked until it is
reviewed. All rates carry a 95% Wilson score interval over pages; plan worked also carries
a percentile bootstrap interval that resamples registrable domains (2,000 rounds, fixed
seed, `battle/metrics.py`). Each run's `scope` adds what a rate rests on: hosts and
domains, the largest domains, the wrong-claim rate if every undecided case were wrong,
"needs a browser" recall against always answering "raw HTML", the vendor rate where the
browser load saw a vendor (a vendor named but not seen is counted apart, and a reading of
the tool's own recorded responses is not a second reading), bot-management agreement, and
the platform rate where either reading names a platform.

## Re-scored stored runs

`python -m battle.rescore --run <run>` (with `BATTLE_VAULT` set) judges a stored run again with the current planner and readings, without a request: it rebuilds the planner's inputs from the stored claims, plans every reached site again (a replay with the stored rendering verdict gives back every stored plan), and judges again only what the stored readings can judge. A changed plan that the stored readings cannot judge is undecided, never right; a fix whose effect needs a request the stored run did not make (a probe in another order) is left to the next run. The re-score applies the labels of its own review queue (`<run>-rescored` in `labels.yaml`). It is named as a re-scored stored run wherever it is shown, never as a battle run. Generated by `python -m battle.publish` from `proof/runs/`.

### `battle-2026-12-09-6-rescored`, re-scored on 11 Dec 2026

The readings of `battle-2026-12-09-6` (9 Dec 2026), judged again: 40 judgements changed by the fixed code and readings (re-judged), then the labels of the re-score's review queue applied (186 cases, each right, wrong or undecided with its reason; undecided stays open and counts as not worked). Per tier, with 95% intervals:

| Tier | Plan worked: before | re-judged | with labels | Wrong claims: before | re-judged | with labels |
|---|---|---|---|---|---|---|
| All tiers | 83.0% (80.0 to 85.6%) | 85.4% (82.6 to 87.9%) | 88.9% (86.3 to 91.0%) | 12 of 693 (1.0 to 3.0%) | 7 of 693 (0.5 to 2.1%) | 9 of 693 (0.7 to 2.5%) |
| 1. Practice sites | 93.7% (88.8 to 96.5%) | 93.7% (88.8 to 96.5%) | 98.1% (94.6 to 99.4%) | 2 of 159 (0.4 to 4.5%) | 2 of 159 (0.4 to 4.5%) | 2 of 159 (0.4 to 4.5%) |
| 2. Platform stores | 83.2% (77.1 to 87.9%) | 84.8% (78.9 to 89.3%) | 88.6% (83.2 to 92.4%) | 4 of 184 (0.9 to 5.5%) | 3 of 184 (0.6 to 4.7%) | 4 of 184 (0.9 to 5.5%) |
| 3. JavaScript-heavy sites | 67.3% (58.2 to 75.2%) | 77.0% (68.4 to 83.8%) | 79.7% (71.3 to 86.0%) | 4 of 113 (1.4 to 8.8%) | 1 of 113 (0.2 to 4.8%) | 1 of 113 (0.2 to 4.8%) |
| 4. Public data sources | 91.8% (86.9 to 94.9%) | 91.8% (86.9 to 94.9%) | 93.4% (88.8 to 96.2%) | 1 of 182 (0.1 to 3.0%) | 1 of 182 (0.1 to 3.0%) | 1 of 182 (0.1 to 3.0%) |
| 5. Protected sites | 54.5% (41.5 to 67.0%) | 60.0% (46.8 to 71.9%) | 67.3% (54.1 to 78.2%) | 1 of 55 (0.3 to 9.6%) | 0 of 55 (0.0 to 6.5%) | 1 of 55 (0.3 to 9.6%) |

| Measure | Before | After, with labels |
|---|---|---|
| Rendering: pages that need a browser, found | 43.8% (28.2 to 60.7%) | 50.0% (33.6 to 66.4%) |
| Platform right, where either reading names one | 93.2% (90.5 to 95.2%) | 93.3% (90.6 to 95.2%) |
| Vendor right, where the browser load saw one | 97.2% (95.0 to 98.5%) | 96.9% (94.6 to 98.3%) |

Judgements the fixed code and readings changed: browser list not shown as text (1); plan embedded_json -> html (30); plan html -> browser (5); plan judged against a robot check: undecided (1); rendering raw -> browser (right) (2); robot check page (1).

## Review and labels

Cases the pair cannot decide go to the vault's `review/<run>.yaml` with the features
behind them (their text excerpts in `review/<run>/`). Each one is labelled in the vault's
`labels.yaml`: the run, the site id, the check, `right` or `wrong`, a one-line reason, who
labelled it (`by`) and when (`date`). A review whose readings cannot decide a case labels it
`undecided` with the reason: the case stays open and counts as not worked until a reading
decides it.

- A label decides only what the two readings left undecided. A decided check that looks wrong
  is a bug in the check: it is corrected in code and the run is scored again.
- The reason says what the page, the feed or the browser shows. "The tool saw a decisive
  signal" is refused: the claim under test cannot prove itself.
- One faulty label stops the run. The error gives the entry's number in the file, because the
  log is public.
- After a change to the labels, the workflow started with `mode: relabel` and `stored_run:
  <run>` recomputes the run, stamps `relabelled_at` and its own address, and publishes. On a
  computer `python -m battle.collect --relabel <run>` writes the vault's files only.

The count of open cases is public; the cases are not.

## Publishing, holding, issues

- A run is **held**, not published, when a shard is missing, when it reached fewer than
  80% of the runnable pages, or fewer than half of any tier's. A held run's aggregate is
  committed with `status: held` and changes neither the README nor proof/'s trend.
- A published run rewrites the README section "Battle-tested on real pages", proof/
  (README, history.csv, the trend SVG), `assets/battle.svg` and the social preview, all
  from `metrics.json` (`python -m battle.publish`).
- A wrong check that was not wrong in the previous published run is a new disagreement: the
  run opens the GitHub issue labelled `battle`, or comments on the open one, with counts per
  tier and check only; the cases are in the vault.

- The vault keeps the run's summary (`results/<run>/summary.md`) and each row's commit. They
  do not expire, unlike the logs of GitHub Actions.

## Sharding and cost

16 shards, each a job under 30 minutes: a shard stops starting new sites after 21 minutes
and records the rest as not reached. Each shard pushes its own file to the vault; the
collect job merges them. `planner_ref` battles the scrapeplanner code of an earlier commit
(for a before and after on the same list); `collect_only` collects a run's shards again. Sites of one registrable domain share a shard; inside
a shard six workers run sites in turn across domains, paced per host by one gate. The
Actions minutes of each run are in its `metrics.json` and in proof/.

## First runs (9 Dec 2026)

- **Shakedown** (cancelled, nothing published): showed bugs of the battle itself, among
  them names read without the space between child elements, third-party widgets' cookies
  counted as the site's anti-bot vendor, and a block on an API host stopping the page's
  host.
- **`battle-2026-12-09`, calibration**: its 31 wrong claims and 215 undecided cases were
  read one by one; most were the battle's own readings (a card's price heading read as its
  name, a microdata name on a link read as its URL, a feed page cut at 5 MB read as empty,
  an empty job board counted against the plan, a side widget's list taken for the page's
  records). They were corrected before the next run, and its numbers stay as recorded.
- **`battle-2026-12-09-2`**: scrapeplanner 0.1.1 with the readings of that hour. Its list
  then lost two sites to the privacy rules (see The site list), and the battle learned to
  read a JSON state assigned to any `window` global, so the comparison was run again.
- **`battle-2026-12-09-4`, before**: scrapeplanner 0.1.1's code (`planner_ref`) on the final
  list with the readings of that hour. The rules of 0.2.0 came from the wrong claims and
  misses of the runs on this list (most were written before this run started), each
  generic and tested on a case rebuilt from the recorded features
  (`tests/unit/test_battle_rules.py`): a hosted job board that redirects to a careers page
  keeps its board API; an empty feed is not the plan; a page's own records come before its
  reviews; a 4xx page gets no browser plan; records in a JSON state assigned to a `window`
  global are embedded JSON; Socrata portals get their catalog API; Akamai's NetStorage and
  cache headers, HUMAN's `_pxAppId` in any script and the AWS WAF SDK name their vendor;
  React Router's framework context is Remix.
- **`battle-2026-12-09-5`**: the 0.2.0 code, judged with a battle bug (the schema.org type
  of a plan was recomputed by the old rule instead of read from the plan); superseded.
- **`battle-2026-12-09-6`, after**: the 0.2.0 code on the same list. Between this run and
  `-4` four files of the battle's own code changed (`judge.py`, `records.py`, `run.py`,
  `collect.py`), and the last step, from `-5` to `-6`, was a change to the battle alone
  with the same tool code. The two runs are therefore not shown as a before and after of
  the tool; each keeps its row in [proof/](../proof/).

## Files

| Path | What |
|---|---|
| `battle/vault.py`, `battle/sitelist.py` | where the private data is; the site list's rules |
| `battle/run.py` | one shard: scrapeplanner, then the second reading, per site |
| `battle/records.py`, `battle/signatures.py`, `battle/browser.py` | the second reading |
| `battle/judge.py`, `battle/metrics.py` | the checks and the metrics |
| `battle/collect.py`, `battle/publish.py`, `battle/issue.py` | merge, measure, publish, open the issue |
| `proof/runs/<run>.json` | the aggregates of one run (public) |
| `proof/README.md`, `proof/history.csv`, `proof/trend.svg` | every run (public) |
| vault: `sites.yaml`, `results/<run>/`, `labels.yaml`, `review/`, `terms/`, `legacy/` | the private data |
