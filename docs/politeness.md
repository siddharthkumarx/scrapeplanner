# Rules scrapeplanner follows

- **robots.txt for every request.** Each host's robots.txt is read before its first URL, and
  every URL is checked for the `scrapeplanner` user agent. If robots.txt cannot be read
  (401, 403, 5xx, timeout), everything is treated as disallowed. There is no option to
  ignore it. A byte order mark at its start or a wrong character set does not hide its rules,
  and the plan names no address that it forbids. A web page sent in its place is no
  robots.txt: the site has given no rules.
- **At most 10 requests per site** by default, every redirect hop included
  (`--max-requests` up to 50).
- **A delay between requests**: 1 second or more, or the site's `Crawl-delay` or
  `Request-rate` where that is slower.
- **A clear User-Agent**: `scrapeplanner/<version> (+https://github.com/siddharthkumarx/scrapeplanner)`.
- **Stops at the first block or challenge.** Any 401, 403, 429 or 503, or a challenge page,
  ends the run; nothing more is sent. The same goes for a refusal, a login or a waiting page
  that comes with status 200.
- **Public addresses only.** A redirect or a sitemap URL that points to a loopback,
  private, link-local or reserved address is not followed, unless the URL you gave is on
  one.
- **Time limits.** A request is cut off after four times `--timeout`, however slowly the
  server sends, and a run spends at most 3 minutes on the network.
- **Detection only, never evasion.** No proxies, no CAPTCHA solving, no logins, no
  fingerprint tricks, no cookies sent back, no JavaScript executed, no personal data
  collected. Pull requests that add any of these are declined
  ([CONTRIBUTING.md](../CONTRIBUTING.md)). It connects directly and ignores `HTTP_PROXY` and
  `HTTPS_PROXY`: behind a proxy that every connection must use it cannot reach a site. When
  a connection fails and one of these is set, the report says so (verdict unknown, exit
  code 3).

## Pages that are not a fit

The site blocked or challenged the tool, or robots.txt disallows the page. The honest next
step is to ask the owner for access, an API key or a data export. In the battle run of
12 Dec 2026 ([`battle-2026-12-12`](../proof/runs/battle-2026-12-12.json), version 0.2.0), 101 of
the 810 pages reached were not a fit.
