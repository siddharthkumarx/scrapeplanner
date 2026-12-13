# Clean-up of the old history (owner's steps)

Audit of 11 Dec 2026, finding P-01 (blocker). This page is the owner's checklist for work
that only the owner can do, on their own computer and in GitHub's settings. Nothing here can
be done from a branch.

## What is exposed

- Commits that no branch holds are still served by the host when asked by commit id. Four
  of them hold the battle's site list (1,000 pages with each one's robots.txt and Terms
  result), its review queue and the per-site results of the first battle runs of
  9 Dec 2026. Six more are the commits the battle ran from that day; their parents lead to
  the same files.
- The tags `v0.1.0` and `v0.1.1`, and every commit of `main` before 11 Dec 2026, hold the
  per-site results of the live checks 001 to 008, with recorded response bodies, and the
  recordings and golden files of non-practice sites. `v0.2.0` and later commits do not
  hold them in their trees, but their parents do.
- Old versions of `checks/request.yml`, `docs/results.md`, `README.md` and two commit
  messages name non-practice sites in plain text.
- 120 Actions runs show the head commit of each run; the runs of 9 Dec 2026 show the
  commits above. The pull request refs `refs/pull/1/head` to `refs/pull/3/head` (the
  Dependabot pull requests) keep the old history alive whatever happens to the branches.
- The sdist of 0.2.0 on PyPI ships `proof/README.md` with 112 categories of one site each
  (P-02).

The commit ids are deliberately not written on this page: it is public, and a list of ids
with "these hold the private list" next to them is the shortest way to the data. They are
in the vault's audit, `scrapeplanner/audit/2026-12-11.md` (sections E-01 and E-03), and in
the backup of step 2 below (`git rev-list --all`).

## What branch `last-pass-1213` already did

- No tracked file names any of those commits any more: the proof files lost their
  `commit`, `planner_ref` and Actions links, `.gitleaksignore` is gone, and the docs,
  fixtures and practice summary no longer carry commit ids. A public aggregate now names
  the code by version and content digest (`battle/provenance.py`).
- `tests/battle/test_privacy.py` fails on a commit key in `proof/`, on any id of the old
  commits (matched by hash), on a category under 5 sites and, with the vault, on a host of
  the site list or of the old live checks in any tracked file.
- `scripts/check_history.py` reads every commit of every ref and fails on a per-site file
  or (with the vault) a listed host in any file version or commit message. On a fresh
  commit of this branch's tree it reports `clean`; on today's history it does not.

## Decision: re-create the repository (recommended)

A history rewrite in place is not enough on its own:

1. The host keeps unreachable commits until it collects garbage, and only GitHub Support
   can make it do so or remove cached views. Support acts on "sensitive data" at its own
   discretion; a site list is not a credential, so the request can be declined or take
   weeks.
2. The owner cannot delete pull request refs. `refs/pull/1/head` to `refs/pull/3/head`
   keep the whole old history fetchable until Support removes them.
3. Removing paths does not remove text: old blobs and two commit messages name sites.
   Replacing that text with `--replace-text` also rewrites every current file that
   happens to contain the same string, so it needs a careful expressions file and a
   second check.
4. Every Actions run page shows its head commit; they have to be deleted one by one.

Re-creating the repository removes all of it at once and is under the owner's control.
It costs little today: no fork, no star, one open battle issue (counts only), three
Dependabot pull requests that Dependabot opens again, two GitHub releases whose notes are
in CHANGELOG.md, and the old tags (see step 8). Do it before 0.2.1 is released.

Whatever is chosen, what anyone fetched before the clean-up is out of reach: treat the
site list of 9 Dec 2026 as disclosed. Replace it over the next weekly runs (a new list
measured once is also the measurement on unseen pages that P-03 asks for).

## Steps on the owner's computer (re-create)

Needs `git`, `gh` (logged in as the owner) and `uv`. `<vault>` is a clone of the vault.

1. **Merge this branch.** Open a pull request from `last-pass-1213` to `main`, wait for a
   green CI, merge it. Do not tag.

2. **Back up the old repository, privately.** It holds the private data: keep it offline
   or in a private repository, never public.

   ```bash
   git clone --mirror https://github.com/siddharthkumarx/scrapeplanner scrapeplanner-old.git
   ```

   Optionally add the unreachable commits (ids from the vault's audit, E-01 and E-03):
   `git -C scrapeplanner-old.git fetch origin <id>` for each, then
   `gh repo create siddharthkumarx/scrapeplanner-archive --private` and
   `git -C scrapeplanner-old.git push --mirror https://github.com/siddharthkumarx/scrapeplanner-archive`.

3. **Save what deletion loses.**

   ```bash
   gh api 'repos/siddharthkumarx/scrapeplanner/issues?state=all&per_page=100' > issues-old.json
   gh api repos/siddharthkumarx/scrapeplanner/releases > releases-old.json
   ```

   Settings are written down in docs/repo-settings.md and docs/publish-checklist.md.

4. **Make the clean history: one root commit of the merged tree.**

   ```bash
   git clone https://github.com/siddharthkumarx/scrapeplanner scrapeplanner-clean
   cd scrapeplanner-clean
   git config user.name "Siddharth Kumar"
   git config user.email 273157498+siddharthkumarx@users.noreply.github.com
   git config core.hooksPath .githooks
   git checkout --orphan clean origin/main
   git commit -m "scrapeplanner: the repository re-created without its old history"
   git branch -D main
   git branch -m clean main
   git remote remove origin
   git tag -l | xargs -r git tag -d
   git reflog expire --expire=now --all
   git gc --prune=now
   ```

5. **Check it before anything is public.** Both must pass:

   ```bash
   uv sync --locked
   BATTLE_VAULT=<vault>/scrapeplanner uv run python scripts/check_history.py
   BATTLE_VAULT=<vault>/scrapeplanner uv run pytest tests/battle/test_privacy.py
   ```

   The first must print `1 commits on 1 refs read` and `clean`.

6. **Delete the old repository.**

   ```bash
   gh auth refresh -h github.com -s delete_repo
   gh repo delete siddharthkumarx/scrapeplanner --yes
   ```

7. **Create it again under the same name and push.**

   ```bash
   gh repo create siddharthkumarx/scrapeplanner --public --homepage https://steadydata.co --description "Point it at a URL; it reports the cheapest polite way to collect that site's data. Python CLI: reads robots.txt and sitemaps, detects the platform, public feeds and APIs, JSON-LD, embedded JSON and anti-bot vendors in about 10 requests, then plans the method, rate and request count. Detection only."
   git remote add origin https://github.com/siddharthkumarx/scrapeplanner
   git push -u origin main
   ```

8. **Tags.** Do not push `v0.1.0`, `v0.1.1` or `v0.2.0` again: their trees or parents hold
   the per-site files. The releases stay on PyPI; links on their PyPI pages that are pinned
   to those tags stop resolving. Tag `v0.2.1` on the new `main` when releasing it
   (docs/publish-checklist.md).

9. **Settings again.** docs/repo-settings.md (About, topics, social preview, branch
   protection, code security), the `pypi` environment with the owner as required reviewer,
   then on PyPI (project, Publishing) check that the trusted publisher still names owner
   `siddharthkumarx`, repository `scrapeplanner`, workflow `release.yml`, environment
   `pypi`; if PyPI shows it tied to the deleted repository, remove it and add it again.

10. **New keys (audit P-26).** Remove the old deploy key from the vault. Make three new
    secrets as docs/maintainers.md describes: `BATTLE_VAULT_READ_KEY` (a read-only deploy
    key of the vault), `BATTLE_VAULT_KEY` (a write deploy key, used by jobs that run no
    browser) and `BATTLE_SHARD_KEY` (a random passphrase, `openssl rand -base64 32`).

11. **PyPI 0.2.0.** After 0.2.1 is on PyPI: yank 0.2.0 (its page carries the claims of
    P-04) and delete its sdist file (it carries the one-site categories of P-02). The wheel
    holds no proof file.

12. **Check from outside.** In an empty directory, for each id from the vault's audit:

    ```bash
    git init -q probe && cd probe
    git fetch --depth=1 https://github.com/siddharthkumarx/scrapeplanner <id>
    ```

    Every fetch must fail. Also look whether Software Heritage has archived the old
    repository (search its archive for the repository's URL); if it has, ask for removal
    through its takedown request. GH Archive keeps push events with commit messages (two
    name a site), not file contents.

## If the history must be kept instead

Two ways, both more work and more risk than the steps above.

**Filtered history into the new repository.** Steps 1 to 3 as above, then on the mirror:

```bash
uv tool install git-filter-repo
BATTLE_VAULT=<vault>/scrapeplanner uv run --project <checkout> python <checkout>/scripts/check_history.py --expressions > ../expressions.txt
cd scrapeplanner-old.git
git filter-repo --invert-paths \
  --path-regex '^checks/results/(?!009-practice/|\.gitkeep$)[^/]+/' \
  --path-regex '^battle/(sites|labels|review)\.ya?ml$' \
  --path-regex '^tests/fixtures/(?!(?:books-toscrape|quotes-toscrape|scrapethissite|webscraper-io)/)[^/]+/' \
  --path-regex '^tests/golden/expected/(?!(?:books-toscrape|quotes-toscrape|scrapethissite|webscraper-io)\.json$)' \
  --path scripts/results_notes.yml \
  --replace-text ../expressions.txt --replace-message ../expressions.txt
```

`expressions.txt` names the hosts: private, never commit it. Then run step 5 in the
filtered mirror (it must print `clean`), diff its `main` tree against the merged `main`
(they must be equal: the expressions must not have touched a current file), and continue
with steps 6 to 12, pushing with `git push --mirror` after removing `refs/pull/*`. The
rewritten tags `v0.1.0`, `v0.1.1` and `v0.2.0` keep their names on code without the
per-site files.

**In place (not recommended).** The same filter-repo run, then delete and re-push every
tag and force-push every branch to the existing repository:

```bash
git push origin --delete v0.1.0 v0.1.1 v0.2.0
git push --force --mirror origin
```

then delete every Actions run of 9 Dec 2026 and earlier
(`gh api -X DELETE repos/siddharthkumarx/scrapeplanner/actions/runs/<run id>`), and send
GitHub Support (its contact form, topic "Removing sensitive data") this text,
with the ids filled in:

> Subject: Sensitive data removal after a history rewrite, siddharthkumarx/scrapeplanner
>
> Hello. I own the public repository https://github.com/siddharthkumarx/scrapeplanner.
> Some of its commits held private data: a private list of third-party websites with the
> result of automated checks on each one, and recorded HTTP response bodies of earlier
> checks. I published that data only in aggregate and must keep the per-site rows private.
> On `<date>` I rewrote the history with git filter-repo and force-pushed every branch and
> tag. These commits are on no branch or tag any more but can still be fetched by id:
>
> `<the ids of the vault's audit, E-01 and E-03, one per line>`
>
> `<the old head of every branch and tag: git -C scrapeplanner-old.git rev-list --all>`
>
> The pull requests #1, #2 and #3 (opened by Dependabot) still reference the old history
> through refs/pull/1/head, refs/pull/2/head, refs/pull/3/head and their merge refs.
> Please remove the cached views of these commits, remove or dereference those pull
> request refs, and run garbage collection so that none of these commits or their trees
> can be fetched. The repository has no forks.
>
> Thank you, Siddharth Kumar

Until Support confirms, the data stays fetchable; if Support declines, re-create the
repository as above.
