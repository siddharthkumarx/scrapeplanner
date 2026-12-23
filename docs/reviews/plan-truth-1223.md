# Plan truth, 23 Dec 2026

**Continue here:** stages A and B are done (the factory: `tests/factory/README.md`). Next: stage C,
the baseline on main's code, then the fixes.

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
