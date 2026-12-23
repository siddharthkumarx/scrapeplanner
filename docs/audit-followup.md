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

## Closed on the way to 0.2.2 (23 Dec 2026)

None of these needed a battle run; the first run after the merge uses them (D-026).

| Finding | What changed | Where it is held |
|---|---|---|
| P-03 (rest) | Each run marks the pages that no rule can have been written from: they have an `added` date in the vault's list, no earlier run showed their result under other code, and `cited.yaml` does not name them. Their rates form a block of their own in the run's proof file, from 30 judged pages on 30 domains; below that only their number is given. The publish step refuses an unseen rate without the digest of the code it rests on, and a re-scored run never has one. | `battle/unseen.py`, `battle/metrics.py` (`unseen`), `battle/publish.py` (`unseen_text`) |
| P-12 | A label needs `by` and `date`, applies to an undecided check only, and may not give the tool's own claim as its reason; one faulty label stops the run. A stored run is relabelled in public only by the workflow (`mode: relabel`), which stamps `relabelled_at` and its own run. An error names the entry's number, never the page: logs are public. | `battle/collect.py`, `.github/workflows/battle.yml`, `tests/battle/test_review_and_unseen.py` |
| P-13 | Each shard stores its commit, and each row of the vault keeps it. A relabelled or re-scored run reaches proof/ only from the workflow. The vault keeps one `results/<run>/summary.md` per run, which does not expire with the Actions logs (docs/battle.md). | `battle/run.py`, `battle/collect.py`, `battle/rescore.py` |
| P-32 (rest) | The battle drawing's foot gives the browser loads' own requests too. | `scripts/visuals/battle_visuals.py` |
| P-35 | The video says which colours it stores. 8-bit video has no exact place for the canvas colour, so one step per channel is the stated tolerance, and a test holds it. | `scripts/visuals/media.py`, `tests/test_canvas.py` |
| P-39 | The build backend is pinned, the build and `twine` run from the lock with hashes, uv has one pinned version in every workflow, `pip-audit` checks the locked hashes. Dependencies stop below their next major version, and a CI job runs the tests with the newest and the oldest versions allowed. | pyproject.toml, `.github/workflows/ci.yml`, `release.yml` |

What the owner has to do for them: sign the labels of an old run (`by`, `date`) before it is
relabelled or re-scored again, and give every page added to the list from now on an `added`
date.

## Left, with the next step

### P-14: tiers 3 and 5 are small

Tier 5 rests on 55 judged pages and tier 3 on 113. Add public pages of those kinds (after
the robots.txt and Terms check) until each tier has at least 150 judged pages, and give the
added pages an `added` date (P-03, above).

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
