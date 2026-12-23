# Plan truth, 23 Dec 2026

**Continue here:** stages A and B are done, and the baseline of stage C is committed. Next: fix
the causes in the order of the list under stage C, then run
`python -m tests.factory.run --name after`.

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
| Gave it a page that leads to a login form | the same: headless browser | still said to be a page for a browser; fixed with the other walls in stage C |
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
| too fast | 159 |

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
   not kept by the run itself (159 requests came too soon). A web page sent as `text/plain` counts as robots.txt.
   The plan can name addresses that robots.txt forbids.
8. **Not said**: that a phone or another country gets another page.

One made-up site type was corrected after the first run and before this table: the look-alike
of Magento carried two traces that together are Magento; now it has one. No count changed.
