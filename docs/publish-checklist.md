# Publish checklist

## Done: published in place (2026-11-05)

The private work-in-progress repository was made public and renamed to
`siddharthkumarx/scrapeplanner`; its default branch is `main`. Its history
was rewritten once with `git filter-repo` and force-pushed once, with the
maintainer's approval:

- `docs/private/` (the maintainer's own notes) removed from every commit;
- the maintainers' guide moved to `docs/maintainers.md` in every commit;
- commit signatures dropped; authors, committers, dates, messages and the
  data commits of the checks workflow kept unchanged.

Do not rewrite or force-push `main` again: clones, forks and links to
commits depend on it. The one exception is the owner's clean-up of the old commits that
held the battle's private data (audit P-01): [maintainers-leak-cleanup.md](maintainers-leak-cleanup.md)
recommends re-creating the repository instead of a rewrite in place.

## Still to do in GitHub settings

- [ ] About, website, topics and social preview, as in `docs/repo-settings.md`.
- [ ] Settings → Code security: private vulnerability reporting (SECURITY.md
      relies on it), secret scanning, Dependabot alerts.
- [ ] Settings → Branches: protect `main` (require the `ci` checks, no force
      pushes).

## 3. Check every link

- [ ] Open the README on GitHub, desktop and phone width; every image shows,
      the animated SVGs play, and with "reduce motion" on they show the final frame.
- [ ] Click every link in README.md, CONTRIBUTING.md, SECURITY.md,
      docs/*.md (relative links, issue templates, the security advisory link).
- [ ] `docs/results.md` links point at files that exist in the public tree.

## 4. PyPI (only when the maintainer says "publish")

Released: `v0.1.0` on 2026-11-22 (D-018), https://pypi.org/project/scrapeplanner/.

- [x] Re-check that the name `scrapeplanner` is still free on PyPI (D-001).
- [x] On PyPI: *Your account → Publishing → Add a pending publisher*:
      owner `siddharthkumarx`, repository `scrapeplanner`, workflow
      `release.yml`, environment `pypi`.
- [ ] Same on TestPyPI with environment `testpypi` for a dry run.
- [ ] GitHub → Settings → Environments: create `pypi` (and `testpypi`);
      require the maintainer's approval for `pypi`.
- [ ] Dry run: Actions → release → Run workflow with "Upload to TestPyPI";
      `pipx install --index-url https://test.pypi.org/simple/ scrapeplanner`.
- [x] In `.github/workflows/release.yml` change the `pypi` job's `if: false`
      to `if: startsWith(github.ref, 'refs/tags/v')`.
- [x] Set `__version__` (e.g. `0.1.0`), move the CHANGELOG entries under that
      version, commit, tag `v0.1.0`, push the tag. The workflow builds, tests
      and publishes through Trusted Publishing; no token is stored anywhere.
- [x] Add the PyPI version badge to the README; the
      `pipx install scrapeplanner` line loses its "after the first release" note.
- [x] Add a Python versions badge to the README (0.1.1).

## 5. Every release (the owner tags; D-018)

- [ ] Set `__version__` to the release (`0.2.2`), move the CHANGELOG entries under it with
      the date, and set `version` and `date-released` in `CITATION.cff`.
- [ ] `uv run python scripts/real_run.py`: the README's recorded outputs replay through the
      code with the new version in their titles; `tests/test_readme_runs.py` fails until
      they do (audit P-25). The PyPI page is this README, so check it before the tag.
- [ ] `uv run python -m battle.publish --check` and the full CI on the release commit.
- [ ] Update "Continue here" in `docs/maintainers.md`: what is on PyPI, which tag, what
      main carries next (audit P-30).
- [ ] Tag, push the tag, approve the `pypi` environment. The lines for 0.2.2 are
      [below](#the-lines-for-022).
- [ ] After the release, set `__version__` on main to the next `.dev0` and run
      `scripts/real_run.py` again.

### The lines for 0.2.2

0.2.2 is prepared on the branch `plan-truth-1223`: version, CHANGELOG, CITATION, README
outputs and pictures. If the tag comes on a later day than 23 Dec 2026, change the date in
`CHANGELOG.md` and `CITATION.cff` first.

Merge the branch, on your computer:

```bash
git switch main && git pull --ff-only
git merge --no-edit origin/plan-truth-1223
git push origin main
```

Wait until the `ci` workflow has run on main. Every job must be green except `pip-audit`,
which is red on main since 22 Dec 2026: Pillow 13.0.0 has a known fault (CVE-2026-137940) and
no fixed version is out. Pillow only draws and checks the README's pictures here, the package
does not install it, and nothing in this repository calls the faulty function. Either wait for
a fixed Pillow (`uv lock --upgrade-package pillow`), or accept this one entry: add
`--ignore-vuln CVE-2026-137940` to the `pip-audit` line in `.github/workflows/ci.yml`. Then tag:

```bash
git tag -a v0.2.2 -m "scrapeplanner 0.2.2"
git push origin v0.2.2
```

Approve the `pypi` environment when GitHub asks (Actions, release). Then look at what
people get:

```bash
pipx install --force scrapeplanner==0.2.2
scrapeplanner https://webscraper.io/test-sites/e-commerce/static
```

Then main goes on as `0.2.3.dev0`:

```bash
sed -i.bak 's/"0.2.2"/"0.2.3.dev0"/' src/scrapeplanner/__init__.py && rm src/scrapeplanner/__init__.py.bak
uv run python scripts/real_run.py
git commit -am "Main carries 0.2.3.dev0 after the 0.2.2 release"
git push origin main
```
