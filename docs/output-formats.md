# Output formats

`scrapeplanner URL` prints a terminal report. Two flags write machine-readable
output: `--json` (the full report) and `--profile PATH` (a starter
`profile.yaml`). The outputs below come from the recorded run of the
webscraper.io practice store on 8 Dec 2026,
[`checks/results/009-practice/webscraper-io-static/`](../checks/results/009-practice/webscraper-io-static/).

## `--json`

The JSON Schema is [report.schema.json](report.schema.json) (generated from
`src/scrapeplanner/models.py` by `scripts/export_schema.py`; a test keeps it
current). `schema_version` changes only on a breaking change, which is also a
major version of the package.

What counts as breaking (audit P-37): removing or renaming a key, changing a key's type,
or removing a value from a closed list. Adding a key, or adding a value to a closed list
(0.2.0 added the method `socrata_api`; 0.2.1 adds the skip reasons `address` and
`deadline` and the key `rendering.external_scripts`; 0.2.2 adds the keys listed under
[New in 0.2.2](#new-in-022) and the embedded kind `json_attribute`), keeps `schema_version`
"1". A
consumer should ignore keys it does not know and accept values it does not know, or
validate with the schema of the version that wrote the report (`tool.version`).

The command line and these two formats are the only stable interface (audit P-38). The
Python modules under `scrapeplanner` are importable, and the battle imports some of them,
but their names and signatures can change in any release; `py.typed` is there for type
checkers, not as a promise of a Python API.

| Key | Type | Meaning |
|---|---|---|
| `schema_version` | `"1"` | Version of this format |
| `tool` | object | `name`, `version`, `user_agent` sent with every request |
| `input_url`, `site` | string | The URL as normalised, and the host that answered |
| `started_at`, `duration_seconds` | string, number | UTC start time; wall time including polite delays |
| `max_requests`, `requests_used` | integer | The budget and how much of it was used |
| `requests` | list | Every request sent: `url`, `purpose`, `status`, `elapsed_ms`, `bytes`, `error` |
| `skipped` | list | Requests not sent, with `reason`: `robots`, `budget`, `blocked`, `crawl_delay`, `address` (a malformed URL, or a loopback, private, link-local or reserved address), `deadline` (the run's network time was spent) |
| `stopped` | object or null | Why the run stopped early: `reason`, `url`, `detail` |
| `page` | object | The analysed page: status, final URL, content type, size, title, language; `wall` and `wall_reason` when something stands where the records should be |
| `robots` | object | robots.txt status, `paths` (path → allowed), `crawl_delay`, `request_rate`, listed `sitemaps` |
| `sitemap` | object | The sitemap read: `kind`, `url_count` or `child_sitemaps`, `newest_lastmod`, `sample_urls`, and one `child`; `broken`, `other_host`; `record_urls`, how many of its addresses look like those of the page's records (null: not known) |
| `platform` | object | `name`, `confidence`, `evidence`, other `frameworks`, `generator`, `checked`; `trace`, one sign that is not enough to name it |
| `antibot` | object | `vendors` (each `present` or `challenge`, `bot_management`, `evidence`), `challenged` |
| `structured` | object | JSON-LD / microdata counts, `types`, `items` (fields present per type, `nested`, `entries`, `entries_hold`), `key_types` |
| `listing` | object | The records in the raw HTML: `page` (`list`, `record`, `unknown`), `records`, `selector`; `empty`, the element a script fills; how the list goes on: `next_url`, `pages`, `more`; `api`, an address the page's own script asks for data; `login_for_more`, what the page says when the rest is shown after a login |
| `embedded` | object | Inline state blobs: `kind`, `locator`, `bytes`, top-level `keys`, `records` counted in it, `matches_page` |
| `rendering` | object | `verdict` (`raw_html`, `embedded_json`, `browser_likely`, or `unknown` when the raw page does not tell), text and script sizes, the count of external scripts, reasons |
| `feeds` | object | `candidates`: each feed or API with `status` (`ok`, `not_found`, `invalid`, `skipped_robots`, `skipped_budget`, `blocked`, `linked`), items seen, total, fields, `matches_page` |
| `plan` | object | `verdict`, `recommended`, `items`, `rate`, `methods` (each with `usable`, `partial`, `urls`, `fields`, `est_requests`, `est_hours`, `notes`; `covers`, what the requests get where that is known to be less than `items`), `risks`, `next_steps`, `check_first` |

### New in 0.2.2

`listing` (all of it), `page.wall`, `page.wall_reason`, `sitemap.broken`,
`sitemap.other_host`, `sitemap.record_urls`, `platform.trace`, `structured.items[].nested`,
`structured.items[].entries`, `structured.items[].entries_hold`, `embedded.blobs[].records`, `embedded.blobs[].matches_page`,
`rendering.dense_chars`, `feeds.candidates[].matches_page`, `listing.login_for_more`, `plan.methods[].covers` and
`plan.check_first`.

- `page.wall` is `not_found`, `refusal`, `login`, `consent`, `country`, `age`, `queue`,
  `moved` or `nothing`; null on a page with content. The plan's verdict is then `unknown`, or
  `not_a_fit` for a refusal and a login.
- `matches_page` is false when the source holds other records than the ones the page shows;
  null when that cannot be told.
- `plan.check_first` is a sentence when the plan rests on something the raw page did not
  show, and null when it showed everything. A program that acts on the plan without a person
  should stop there.
- `rendering.verdict` is `unknown` more often than before: on a page with text, no record in
  sight and scripts that run, and where `page.wall` is set. Version 0.2.1 said `raw_html`
  there.
- `est_requests` is null for a method whose list does not say how it goes on.

The top of a report:

```json
{
  "schema_version": "1",
  "tool": {
    "name": "scrapeplanner",
    "version": "0.1.1.dev0",
    "user_agent": "scrapeplanner/0.1.1.dev0 (+https://github.com/siddharthkumarx/scrapeplanner)"
  },
  "input_url": "https://webscraper.io/test-sites/e-commerce/static",
  "site": "webscraper.io",
  "started_at": "2026-12-08T22:56:35+00:00",
  "duration_seconds": 3.28,
  "max_requests": 10,
  "requests_used": 4,
  "stopped": null
}
```

and its plan summary (`jq -c '.plan | {verdict, recommended, items, rate}'`):

```json
{"verdict":"good","recommended":"structured_data","items":1000,"rate":{"delay_seconds":1.0,"concurrency":1,"max_requests_per_day":null,"reason":"default 1s between requests"}}
```

## `--profile PATH`

A starting point for a collector, written from one analysis run. Review it;
re-run to refresh it.

| Key | Meaning |
|---|---|
| `profile_version` | Version of this format (1) |
| `generated_by`, `generated_at`, `site`, `verdict` | Where the profile came from |
| `method` | The recommended method (`feed_api`, `structured_data`, `embedded_json`, `html`, `browser`), or null when the site is not a fit |
| `source.urls` | URLs to start from; `{page}` / `{offset}` stand for the page number or offset when the source pages |
| `source.pagination` | `param`, `start`, `stop_when`, when the source pages |
| `source.discover_from_sitemap` | Sitemap to find detail pages, for page-based methods |
| `fields` | Fields the source showed in this run |
| `rate` | `delay_seconds`, `concurrency`, `max_requests_per_day`, and the `reason` |
| `politeness` | `user_agent`, `respect_robots_txt`, `crawl_delay`, `stop_on` (challenge, 401, 403, 429, 503), and what a collector must not use |
| `estimate` | `items`, `requests`, `hours` for the recommended method |
| `notes` | Method notes and the plan's risks |

For a site that is not a fit, and for one with nothing to plan from, `method` is null,
`source.urls` is empty and `notes` carries the reason and the next step. When the plan has
something to check first (`plan.check_first`), that is the first note.

## Exit codes

0 a plan (good fit, or possible with care); 1 the run failed; 2 a bad URL or
option; 3 unknown, nothing to plan from (no connection, the page was not served, or the
address is a file or an empty page); 4 not a fit (blocked, challenged, or disallowed by
robots.txt); 130 stopped with Ctrl+C, no report. The report is printed for 0, 3 and 4.
