# Audit follow-up

An independent audit of 11 Dec 2026 read `main` at version 0.2.0 and answered "launch-ready:
no", with 4 blockers, 22 majors and 16 minors (P-01 to P-42). The audit and its per-site
evidence are kept in the private vault with the battle's data; this page names no site and
holds no per-site value. The fixes are in 0.2.1 (CHANGELOG.md, D-024). This page lists
what is left, the next step for each, and what the owner has to do by hand.

## Fixed in 0.2.1

| Finding | What changed | Where it is held |
|---|---|---|
| P-01 | No public file points to the old commits that held the site list: proof files carry a digest of the battle's code instead of a commit id; `.gitleaksignore` is gone. The history itself needs the owner (below). | `battle/provenance.py`, `scripts/check_history.py`, [maintainers-leak-cleanup.md](maintainers-leak-cleanup.md) |
| P-02 | proof/ holds aggregates only: every category spans at least 5 pages on 5 registrable domains; the rest are folded into "other"; no label names a site. | `battle/metrics.py`, `tests/battle/test_privacy.py` |
| P-03, P-04 | "1,000 pages on 704 hosts"; every rate is marked as measured on the pages the rules were written from; the before/after pair judged by different battle code is no longer compared. | README, proof/README.md, the visuals, docs/battle.md |
| P-05, P-06 | The request estimate and the honest stop are no longer shown as rates. | README, docs/battle.md |
| P-07 to P-11 | Undecided cases are shown and counted as not worked; wrong claims are given with every undecided case counted wrong too; an interval over domains; the always-raw baseline for rendering; vendor and platform rows only on pages where one is named. | `battle/metrics.py` (`scope`), `battle/publish.py` |
| P-14 | Tiers are described as kinds of site, with hosts and judged pages per tier. | README |
| P-15 to P-24 | Malformed URLs, unknown charsets, deep JSON-LD, markup in page text, slow regexes, slow servers, internal addresses, challenge markers on ordinary pages, empty shells, and hosts that cannot be reached. | `tests/unit/test_hostile_input.py`, one test per finding |
| P-25 | The README's recorded outputs replay through the current code. | `scripts/real_run.py`, `tests/test_readme_runs.py` |
| P-26 | The jobs that load third-party pages hold a read-only key, Chromium runs with its sandbox, shards pass their output as encrypted artifacts, the push trigger is limited to main. | `.github/workflows/battle.yml`, `battle/browser.py` |
| P-27 to P-29, P-33 | Robots-disallowed redirects, http-only profiles, a DOCTYPE anywhere in a sitemap, exit codes and an unwritable profile path. | `tests/unit/test_hostile_input.py` |
| P-30, P-34, P-36 to P-38, P-40 to P-42 | "Continue here", the PR template, the JSON-keys rule, the enum rule, the stable interface, the checks workflow permissions, dated battle figures in place of run 008-sites, tests in the sdist. | docs/maintainers.md, docs/output-formats.md, `.github/`, README, pyproject.toml |

## Left, with the next step

### Unseen pages (the rest of P-03)

Every rate so far is measured on pages the rules were written from. The README says so,
and says that the first run on pages added after the rules will measure the rest. That run
needs a mechanism, not a promise:

- Give every page of the list an `added` date in the vault. Pages added after the last
  detector change form their own row in the proof file ("unseen pages"), next to the
  overall row, until a detector change cites one of them; from then on they count as known.
- Or hold out a random half of each new batch of pages: no detector change may cite a
  held-out page, and the held-out half is reported on its own.

The first is simpler to keep honest by hand. Either way, write the rule into docs/battle.md
and D-024 before the next batch of pages is added, and let the publish step refuse to call a
rate "unseen" when a detector change after the page's `added` date names that page.

### P-12: who labelled a case, and when

Labels in the vault carry no reviewer and no date, a label can replace a decided status,
and `--relabel` recomputes a published aggregate outside a workflow run.

- Require `by` and `on` on every label; refuse a label without them.
- Allow labels on undecided cases only (`apply_labels` in `battle/collect.py`); a decided
  status that looks wrong is a bug in the check, fixed in code and re-scored.
- Require a reason that is not the claim under test (not "the tool saw a decisive signal").
- Recompute relabelled runs in a workflow job that stamps `relabelled_at` and its own run.

### P-13: the code behind a run

0.2.1 records a digest of the battle's code and the tool's version in every proof file,
and the battle runs from main only. Still to do: record each shard job's own commit in the
vault rows (private), let the workflow bot commit every aggregate (the run of 12 Dec 2026
was the first), and keep a run summary that does not expire with the Actions logs (the vault
holds one per run; say so in docs/battle.md).

### P-14: tiers 3 and 5 are small

Tier 5 rests on 55 judged pages and tier 3 on 113. Add public pages of those kinds (after
the robots.txt and Terms check) until each tier has at least 150 judged pages, and give the
added pages an `added` date (above).

### P-26: what is left after the key split

- One vault repository per tool, each with its own deploy keys: a leaked read key then
  exposes one tool's data, not every tool's.
- Watch the first battle run after the merge: the AppArmor setting that lets Chromium start
  its sandbox on the runner, the read key on the shards, the shard artifacts reaching the
  collect job, and the terms artifact reaching its save job. If the sandbox does not start,
  `BATTLE_CHROMIUM_NO_SANDBOX=1` turns it off for one run; record that run as such and fix
  the runner setting before the next one.
- A time budget per page for the detectors (a subprocess with a CPU limit). 0.2.1 bounds
  the parser and the patterns that were slow, but no single limit covers detector code yet.

### P-31: the bot and the protected branch

The scheduled run pushes README and proof/ changes to main, while docs/repo-settings.md asks
main to require the ci checks. Both cannot hold. The owner decides one of:

- allow the workflow's bot to bypass the rule for the paths it writes (a ruleset bypass), or
- let the battle open a pull request that the owner merges.

Write the decision as a D-entry in docs/decisions.md.

### Minor findings left

- P-32 (rest): the battle visual's foot gives the requests of the tool and of the check, not
  the browser loads' own requests; the README sentence gives both.
- P-35: `media/linkedin-demo.mp4` decodes with edge pixels one step off the canvas colour.
  Encode with a full-range colour setting, or state a tolerance of one step in the canvas
  rule.
- P-39: pin the build backend and twine in the release job, pin the uv version of
  setup-uv, audit with hashes, and decide on upper bounds for protego, typer, rich and
  pyyaml (or test against the newest versions in CI).

## The owner's steps before the 0.2.1 tag

1. Clean the old history or re-create the repository: [maintainers-leak-cleanup.md](maintainers-leak-cleanup.md)
   recommends re-creating it from one root commit. Then send GitHub Support the request
   written there.
2. Merge `last-pass-1213` (CI green on Python 3.11 to 3.14).
3. Decide P-31 (above) before the next Saturday run.
4. After that run, label its queue (docs/maintainers.md, "After each battle run") and check
   the sandboxed jobs (P-26 above).
5. Release as docs/publish-checklist.md, section 5, says: set the version, run
   `scripts/real_run.py`, tag.
