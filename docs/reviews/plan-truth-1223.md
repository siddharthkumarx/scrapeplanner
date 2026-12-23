# Plan truth, 23 Dec 2026

**Continue here:** stages A to D, the three extras, the fresh reviewer and a blind check of
15 ordinary sites are done; what they found is fixed with tests. 0.2.2 is prepared and not
tagged. The gate is done: 812 tests pass on Python 3.11 to 3.14, coverage 95% (main: 91%),
main (86370c7) had nothing new to merge. What is left is Siddharth's: read the decisions at
the end, merge, and tag once a fixed Pillow is out (lines in `docs/publish-checklist.md`, not
rehearsed).

Branch `plan-truth-1223`, from main at 0.2.2.dev0. The question: how often is the plan
wrong, measured on 1,000 made-up sites whose right plan is written down before the tool
sees them (`tests/factory/`). These numbers say how the code behaves on sites built for the
purpose. They are not the battle's numbers and are never mixed with them (docs/battle.md).

No request was sent to any site on the internet: every run happened on this machine, in a
network namespace without a way out. The only outside hosts used were the package index and
the code host, for the install commands.

## Stage A: the new user

The wheel was built and installed into empty environments on Python 3.11, 3.12, 3.13 and
3.14. Every `scrapeplanner` command of the README ran as written on all four, against the
responses recorded on 8 Dec 2026, served over TLS under their own names on this machine. The install commands
(`pipx`, `uv tool`, `pip`, and `pipx` from the repository) ran for real; all work. The
wrong uses ran on 3.11 and 3.14 with the same exit codes on both.

| What the user did | What the tool said (main) | Now |
|---|---|---|
| Gave it a PDF, a ZIP of 200 MB, an image | "POSSIBLE, WITH CARE", best method: headless browser | "UNKNOWN": "this address is a PDF document, not a web page", and to give it the page that links the files |
| Gave it an address that answers with JSON | the same: headless browser | the feed itself is the plan, with its records counted; one request after robots.txt |
| Gave it a page that leads to a login form | the same: headless browser | "NOT A FIT": "the page asks for a login", and to ask the site for an export or an API key (stage C) |
| Gave it an empty page | the same: headless browser | "UNKNOWN": "the page is empty: no text, no script, no link" |
| Has no network, or mistyped the name | "could not connect ... [Errno -3]", and "robots.txt disallows: /", which was never read | "no such host", check the spelling and the connection; no word about robots.txt rules |
| Typed `https//host` or `https:/host` | tried to connect to a host called "https" | "Did you mean https://host?", before anything is sent, exit code 2 |
| Typed a space, or a port above 65535 | tried to connect | refused with the reason, exit code 2 |
| Typed two dots in the name | "the run failed (UnicodeEncodeError ...); please report it" | refused with the reason, exit code 2 |
| Typed https for a site that only speaks http | an SSL error text, no hint | "try the same page with http://", with the address |
| Has a console without UTF-8 | a traceback, for the report and for `--json` | the report, with a `?` for a character the console lacks; `--json` in plain ASCII |
| Gave no address | "Missing argument 'url'" instead of the help | the help |
| Has a terminal of 80 columns, the usual width | the plan's details in a column 12 characters wide | the plan's details below each method, at full width |
| Pressed Ctrl+C | nothing at all, exit code 130 | "stopped with Ctrl+C: no report. Run the same command again to start over", exit code 130 |
| A site that never answers | "ReadTimeout" | "no answer within 15 seconds", and `--timeout` to wait longer |
| `--record` to a folder it cannot write | "the run failed ...; please report it" | "cannot write to", with the reason, exit code 2 |
| `--delay inf` | "the run failed (OverflowError ...); please report it" | refused: at most 3600 seconds |
| `--profile` into a folder that does not exist | "cannot write", without the reason | the reason, before any request is sent |
| Read `--help` | `--json <bool>`, as if it took a value | `--json` without a value |

The contributors' commands (CONTRIBUTING.md, docs/maintainers.md) ran too, from a clean
checkout. Two did not work and do now: `uv run mypy` failed after a plain `uv sync`, so
`scripts/check.sh` never reached the tests; `python scripts/visuals/build.py` could not
import `battle`. `python -m battle.sitelist stats` needs the private vault and says so.
Not run: anything that starts a live check, and the two commands of the release section.

Not tried on a real Windows machine: there is none here. A folder with a space in its name,
the Windows code pages 437 and 1252, and a closed pipe were tried on Linux.

## Stage B: the factory

1,000 made-up sites in [tests/factory/](../../tests/factory/README.md), each with its right
plan in `sites.jsonl`, committed before the tool was run against them. 850 cover every pair of
two properties that can exist together (1,997 pairs); 150 are odd addresses of 49 kinds.

The right plans were checked against Chromium, not against scrapeplanner: on 976 sites the
records are where the plan says (the other 24 are files, feeds and the like). That check found
five mistakes in the made-up sites and in the checker itself before the first run.

## Stage C: before

The code of main (0.2.2.dev0 at 86370c7) against the 1,000 made-up sites, on 23 Dec 2026.
Every claim that is not right is in `tests/factory/results/before.json`, by site.

| Claim | Right | Wrong | Missed | Unsure |
|---|---:|---:|---:|---:|
| verdict | 687 | 313 | 0 | 0 |
| method | 506 | 117 | 40 | 0 |
| browser | 531 | 126 | 0 | 0 |
| requests | 331 | 215 | 0 | 0 |
| next pages | 112 | 68 | 0 | 0 |
| platform | 462 | 195 | 0 | 0 |
| feed | 190 | 0 | 6 | 3 |
| robots.txt | 944 | 56 | 0 | 0 |
| rate | 657 | 0 | 0 | 0 |
| sitemap | 634 | 17 | 3 | 3 |
| anti-bot | 657 | 0 | 0 | 0 |
| other readers | 0 | 0 | 147 | 0 |
| **all claims** | 5,711 | 1,107 | 196 | 6 |

| Kind of site | Sites | Right | Wrong | Missed | Unsure |
|---|---:|---:|---:|---:|---:|
| a crawl-delay of a minute or more | 34 | 68 | 0 | 0 | 0 |
| forbidden by robots.txt | 72 | 138 | 6 | 0 | 0 |
| half and half | 42 | 287 | 67 | 16 | 0 |
| listings drawn by a script | 26 | 207 | 19 | 14 | 0 |
| listings from the server | 91 | 790 | 106 | 19 | 1 |
| look like a shop platform | 195 | 1,478 | 404 | 70 | 1 |
| odd addresses | 150 | 695 | 168 | 15 | 0 |
| pages of one record | 50 | 408 | 28 | 12 | 1 |
| shops on a platform | 169 | 1,483 | 124 | 50 | 3 |
| walls with status 200 | 171 | 157 | 185 | 0 | 0 |

| Manners, from the servers' logs | |
|---|---:|
| requests | 3,186 |
| most per site | 7 |
| after a refusal | 48 |
| elsewhere | 0 |
| forbidden | 9 |
| over ten | 0 |
| too fast | 158 |

What stands behind the wrong claims, largest group first:

1. **"Good fit" for a page that is a wall** (about 180 sites): a login form, a consent wall, a
   refusal, a "not found" or a country picker with status 200 is planned as if it were the
   page. After a refusal the run even goes on asking (48 requests).
2. **1,000 requests for a list that needs 42**: the plan reads one page per record although
   the list itself carries them, and it does not see how the list goes on (a link, a button, a
   script), nor that robots.txt forbids the next page.
3. **"No browser needed" for half and half pages** (83 sites): the text comes from the server,
   so the page counts as readable, but the records are drawn by a script. The worst claim: it
   costs the reader an evening.
4. **A shop platform named from one trace**: an image on the platform's host is enough.
5. **"Needs a browser" although the records are in the page**: inline state under 5 KB.
6. **Records that are something else**: one featured product, the shop's own address, a menu
   or the site's settings are taken for the page's records; so is a blog's posts API.
7. **robots.txt**: one that starts with a byte order mark is read as if it had no rules, so 9
   forbidden addresses were requested on 3 sites. `Request-rate` is told to the reader but
   not kept by the run itself (about 160 requests came too soon). A web page sent as `text/plain` counts as robots.txt.
   The plan can name addresses that robots.txt forbids.
8. **Not said**: that a phone or another country gets another page.

One made-up site type was corrected after the first run and before this table: the look-alike
of Magento carried two traces that together are Magento; now it has one. No count changed.

## Stage C: after

The same 1,000 sites, the same right plans, the code of this branch. Every claim that is not
right is in `tests/factory/results/after.json`.

| Claim | Right | Wrong | Missed | Unsure |
|---|---:|---:|---:|---:|
| verdict | 687 → 1,000 | 313 → 0 | 0 → 0 | 0 → 0 |
| method | 506 → 653 | 117 → 0 | 40 → 5 | 0 → 5 |
| browser | 531 → 647 | 126 → 0 | 0 → 4 | 0 → 6 |
| requests | 331 → 589 | 215 → 0 | 0 → 0 | 0 → 59 |
| next pages | 112 → 180 | 68 → 0 | 0 → 0 | 0 → 0 |
| platform | 462 → 657 | 195 → 0 | 0 → 0 | 0 → 0 |
| feed | 190 → 196 | 0 → 0 | 6 → 0 | 3 → 3 |
| robots.txt | 944 → 1,000 | 56 → 0 | 0 → 0 | 0 → 0 |
| rate | 657 → 657 | 0 → 0 | 0 → 0 | 0 → 0 |
| sitemap | 634 → 654 | 17 → 0 | 3 → 0 | 3 → 3 |
| anti-bot | 657 → 657 | 0 → 0 | 0 → 0 | 0 → 0 |
| other readers | 0 → 147 | 0 → 0 | 147 → 0 | 0 → 0 |
| **all claims** | 5,711 → 7,037 | 1,107 → 0 | 196 → 9 | 6 → 76 |

| Kind of site | Sites | Right | Wrong | Missed | Unsure |
|---|---:|---:|---:|---:|---:|
| a crawl-delay of a minute or more | 34 | 68 → 68 | 0 → 0 | 0 → 0 | 0 → 0 |
| forbidden by robots.txt | 72 | 138 → 144 | 6 → 0 | 0 → 0 | 0 → 0 |
| half and half | 42 | 287 → 375 | 67 → 0 | 16 → 0 | 0 → 12 |
| listings drawn by a script | 26 | 207 → 238 | 19 → 0 | 14 → 0 | 0 → 2 |
| listings from the server | 91 | 790 → 915 | 106 → 0 | 19 → 0 | 1 → 1 |
| look like a shop platform | 195 | 1,478 → 1,950 | 404 → 0 | 70 → 6 | 1 → 25 |
| odd addresses | 150 | 695 → 894 | 168 → 0 | 15 → 0 | 0 → 15 |
| pages of one record | 50 | 408 → 453 | 28 → 0 | 12 → 0 | 1 → 5 |
| shops on a platform | 169 | 1,483 → 1,658 | 124 → 0 | 50 → 3 | 3 → 16 |
| walls with status 200 | 171 | 157 → 342 | 185 → 0 | 0 → 0 | 0 → 0 |

| Manners, from the servers' logs | Before | Now |
|---|---:|---:|
| requests | 3,186 | 2,924 |
| most per site | 7 | 7 |
| after a refusal | 48 | 0 |
| elsewhere | 0 | 0 |
| forbidden | 9 | 0 |
| over ten | 0 | 0 |
| too fast | 158 | 0 |

What was changed, by cause:

1. **The records decide, not the amount of text.** A new detector (`detectors/listing.py`)
   looks for elements that repeat with a link and a price, a date or an image; for the empty
   element where a script puts them; and for the way the list goes on. A page with text, no
   record in sight and a script that runs is "not clear", with a way to check it by hand
   (`plan.check_first`), and never "no browser needed".
2. **A wall is no page** (`detectors/wall.py`): not found, refused, login, consent, country, age,
   queue, sent on, nothing there. The shape comes first (a password field, links to countries
   only), the wording second, in about 15 languages. Nothing more is asked of the site.
3. **Requests are counted as the list is built**: the next page, a pager that ends, a button or a
   scroll listener, or the sitemap record by record; a file that breaks off or lists another
   host is not counted on.
4. **Inline data counts by its records**, not by its size, and only if it holds the records the
   page shows. The same for structured data and for a feed.
5. **One trace does not name a platform.** Shopify and WooCommerce need two, or their own feed to
   answer; Magento and BigCommerce need two. The trace is reported.
6. **robots.txt** is read as UTF-8 whatever the server says, a byte order mark is skipped, a web
   page is no robots.txt whatever its type, and `Request-rate` is kept like a crawl-delay. The
   plan names no address that robots.txt forbids.
7. **Another page for phones or for a language** is said when the answer itself says so.

The judge was made clearer in two places after the baseline, and the baseline was run again
with it (no count of it changed): "how many page loads" without an answer is a miss only where
the raw page or the sitemap tells it, and "the first page and no more" is not a wrong number
but an open one.

**Is it only learned by heart?** The rules were written while looking at these 1,000 sites, so
the table alone proves little. Four other sets of 1,000 sites, from seeds the code had not
seen: at first 8 and 3 wrong claims in about 7,250 and 7,100 (seeds 7 and 99), all from one cause (a
list under 800 characters of text), then fixed; after the fix 0, 0, 0 and 0 (seeds 7, 99,
2024 and 31415). They still come from the same workshop, and what that is worth the gate
showed: a reviewer who aimed at the code's weak spots got a wrong claim on 14 of 15 sites,
and 15 ordinary sites judged blind had one on 3 (both below). The nine runs recorded on practice sites
(8 Dec 2026) are the only real pages used: the plan is better on three and worse on none.
How the new rules do on real sites, only a battle run can tell; none was started.

What is still open, and said as open:

- 59 times the number of page loads is "not known": a page drawn by a script does not say how
  many records one load shows.
- 10 pages with text, an unnamed empty element and a script file: "not clear", and how to check.
- 5 sites answered 429 after three requests: the feed or the sitemap was not read, and the
  report says so.

## Stage D: what the audit left open

P-03, P-12, P-13, P-32, P-35 and P-39 are closed; docs/audit-followup.md says how and where
each is held, D-026 why. Two things were found on the way: a label's key must not be called
`on`, which YAML reads as "true", and an error about a label printed the page's id into a
public log. The new workflow modes (`relabel`, `rescore`) are read and syntax-checked only:
they need the vault and were not started.

## Extra 1: the factory in the normal tests

`tests/factory/test_small.py` runs about a hundred of the 1,000 sites in every test run, without
a socket or a pause, in 15 seconds: every kind of claim that was wrong or missed at first, for
every kind of site it was found on, every value of every property, and the sites that were
wrong on an unseen seed. With the code of 86370c7, 96 of its 111 tests fail. The whole factory,
over real connections: `python -m tests.factory.run`.

## Extra 2: ten reports read as a newcomer

Ten kinds of site at 80 columns: a shop with a feed, a paged list, data in a script tag, a page
drawn by a script (with and without a known API), a login, a refusal, a page robots.txt
forbids, a "not found", and one that is not settled. What was in the way, and now:

| Read | Now |
|---|---|
| The first panel held labels, not an answer; why and what to do stood 40 lines below | "In short" and, without a plan, "Do next" are its second and third line |
| A terminal ends on the request log, so the answer had scrolled away | the last line repeats the verdict and the answer |
| Login, refusal and "not found" pages: "Rendering: data in the raw HTML" (wrong) | "Browser: not known"; `rendering.verdict` is `unknown` there |
| A page robots.txt forbids: "no public feed found", "Next steps: none" (nobody had looked) | "the page was not read", and whom to ask |
| "14 requests for 1,000 records" on a list that ends at page 14 | "for up to 1,000 records" |
| Only a browser: the page's own API stood in the last note of the last method | it is the first thing to try |
| "no large inline state", "selectors break on redesigns", "platform-specific feed was probed" | said in plain words |
| Rules and evidence before the next steps | next steps and risks right after the plan |

The JSON keeps its keys. The factory's result is the same after the change: 7,037 right, 0
wrong, 9 missed, 76 unsure.

## Extra 3: 0.2.2 prepared, not tagged

Version, dated CHANGELOG, CITATION (it still said 0.2.0), README outputs and pictures. The
package builds with the locked, hashed tools as the release workflow does it, passes
`twine check --strict`, and its wheel ran every README command and the wrong uses of stage A
on Python 3.11 to 3.14 without a traceback. The step to `0.2.3.dev0` was tried and undone. The
merge and tag lines in docs/publish-checklist.md were not rehearsed: they are the owner's.

## Gate: a reader who wanted a wrong claim

A fresh reviewer, who had not seen this work, read the code, wrote down the right plan for
sites of their own (a checksum of the list was taken first) and ran the tool against them.
Most of the sites were aimed at a weak spot in the code. **14 of the first 15 got a wrong
claim.** The factory had said 0 of 1,000 on the same code: it only holds the traps that its
author thought of. That is the main lesson of this gate, and the reason why the number of
the factory must not be read as "right on every site".

With variants and smallest pages it became 108 pages, among them five plain sites as a
control, which were right from the start. The causes and the fixes:

| What was claimed | Why | Now |
|---|---|---|
| "Good, no browser" for a jobs page and a shop whose list a script draws | "Updated 18 December" or "Free delivery over €50" beside the heading made the page one record | the value must stand by itself under the heading; an empty list below is looked for all the same |
| 12 cards, 84 pages, for one museum object | its fields in a `<dl>` were not seen, the related cards were | labelled fields, and cards under "Related", are signs of one record |
| 40 of 320 rows; 50 rows for 25 | one table of eight was read; folded rows counted | tables with the same column headings are one list; a folded row is no record |
| A WordPress page of flats: "1 request, the posts API" | "cannot tell" was taken for "the same records" | the posts API needs a sign that the page shows posts |
| "The page asks for a login", "for a consent", "not found" for pages that show their record | words in the header, a cookie bar, a product called 404 | only the page's own part counts, and a "not found" must be its heading or the line under it |
| "Good" for a "not found", an expired job and an empty search, planned from the suggestions below | the cards were taken for the page | the heading over the cards decides |
| "Needs a browser" for flats in `draw([...])`, `JSON.parse("...")` and `:items="..."` | only `var x = ...` and typed script tags were read | these are read too |
| 29 requests for 1,000 products, 9 for 20 events | a sitemap of `/about` and `/contact` was counted | only addresses like the records' own are counted, and the child sitemap is chosen by them |
| `products.json?page={page}` where robots.txt forbids `?page=` | the feed's first page was checked, its next pages were not | every address of a plan is checked as it will be asked for |
| "Drupal", "Shopify", "a challenge" for a page that only writes about them, or carries the guard's script | the whole page text was searched | signs count inside tags and scripts; a guard's script on a served page is "present" |
| 6 members of 1,240, "good" | "Log in to see all of them" was not read | "possible, with care", for the public part |
| "about 42 listing pages" for a list with no next page | N divided by the records on the page | "these may be all of them; if not, ..." |

Politeness held in all 282 runs of the reviewer: 864 requests, 0 forbidden, 0 too fast, 0
after a refusal, 0 to another host. The forbidden address above was in a plan, not in a
request.

Now 102 of the 108 pages have the right plan. The other six are openly unsure, not wrong:
tiles of towns under the empty place of a search ("check first", two pages), a venue with
four gigs, categories in a `<noscript>`, a text with a frame ("run scrapeplanner on the
frame's address"), and a programme page of 91 characters ("nothing that looks like data").
[tests/unit/test_review_sites.py](../../tests/unit/test_review_sites.py)
holds a small page for each cause; 40 of its 45 tests fail on the code of before.

## Gate: a blind check with ordinary sites

The sites above became sites that the code was fixed against, so they cannot say how good it
is. A second reviewer built 15 ordinary sites (shop, product, jobs, news, property portal,
directory, calendar, recipe, manual, forum, register, two pages drawn by a script, a Spanish
and a German one) from the README alone, wrote down the right plan first, and judged each
claim. This was measured before the fixes below:

| Claim | Right | Wrong | Unsure |
|---|---:|---:|---:|
| Browser, yes or no | 15 | 0 | 0 |
| Method | 15 | 0 | 0 |
| Records and requests | 13 | 2 | 0 |
| robots.txt | 14 | 1 | 0 |
| Platform | 13 | 0 | 2 |
| Verdict | 15 | 0 | 0 |
| "In short" | 13 | 2 | 0 |
| All 105 | 98 | 5 | 2 |

Three of the 15 sites had a wrong claim (20%; with so few sites, anything between 7 and 45%
is possible). Two more had a CSS selector that found none or one of the records. Politeness:
110 requests, none forbidden, none closer than one second.

Fixed, with tests: "Next: Installation" in a manual was taken for page 2 of a list (167
requests for one index page); events sorted by day were counted as days (9 for 18); "robots.txt
disallows the pages its sitemap lists" where the sitemap held no other page of the kind; the
news sitemap was read although a whole one was named beside it; the selectors. The five
wrong claims are gone from these sites, but that is no measurement any more: **the honest
number for a site nobody has tuned for is the table above.**

After all of these fixes the 1,000 sites of the factory ran over real connections once more:
the same table as in stage C, 0 wrong. Seeds 7, 99 and one not used before (5150): 0 wrong.

Left open: a linked CSV or calendar file with the same records is not mentioned; a MkDocs
manual and a phpBB forum are "unknown" platforms; where nothing says how far a list goes, the
plan still counts for the number asked for (`--items`): 56 requests for the calendar, whose
five months hold 76 events.

## Decisions for Siddharth

Taken on the side that holds back or changes less; each can be turned round.

1. **No number for real sites.** 0.2.2 is measured on made-up sites only. The README keeps the
   battle's numbers of 0.2.0. The first Saturday run after the merge measures it.
2. **"Not clear" instead of a guess.** Some pages that need no browser now get "check first".
3. **An address the page's script asks for data is named, not requested.**
4. **One sign of a platform is not enough to name it**; a few real shops will be "unknown".
5. **An address that is a file** (a PDF, a ZIP, an image) is `unknown`, exit code 3.
6. **`--delay` and `--timeout` end at 3,600 seconds; Ctrl+C ends with exit code 130.**
7. **Labels need a name and a date.** The 186 labels of the re-scored run of 9 Dec have none:
   sign them in the vault before that run can be recomputed.
8. **New pages in the vault's list need `added: <date>`**, or they do not count as unseen.
9. **`battle.yml` has two new modes, `relabel` and `rescore`.** They were never started: that
   needs the vault.
10. **Dependencies stop below their next major version**, and a weekly CI run tests the oldest
    and the newest versions allowed.
11. **P-14, P-26 (the rest) and P-31 stay open**: they need a live run or the owner.
12. **Windows was imitated on Linux** (paths with spaces, consoles without UTF-8). Nobody has
    run 0.2.2 on a Windows computer.
13. **Decided on 23 Dec: the tag waits for a fixed Pillow.** `pip-audit` is red in `ci`, on main
    as on this branch: Pillow 13.0.0 has a known fault (CVE-2026-137940) without a fixed
    version. Only the picture scripts use Pillow, never the package. The check is not
    silenced; the lines for the day are in `docs/publish-checklist.md`.
14. **A WordPress site's posts API is the plan only where the page shows posts**; on a page
    that does not say what it shows, the plan falls back to the page itself.
