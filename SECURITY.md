# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private reporting:
**Security → Report a vulnerability** on this repository. You will get an
answer within 7 days. Once a fix is released, the report is credited in the
changelog unless you ask otherwise.

In scope: anything that makes `scrapeplanner` send requests it should not
(ignoring robots.txt, exceeding the request budget, following a block),
leak data from the machine it runs on, or execute content from a fetched
page. Parsing is done without executing scripts, and XML with a DTD or an
entity declaration anywhere in it is refused. A redirect or a sitemap URL that
points to a loopback, private, link-local or reserved address is not
requested unless the URL the user gave is on one, every request has a
wall-clock deadline, and text from a site is printed as plain text with its
control characters replaced.

## Out of scope

Requests to add ways around anti-bot systems, CAPTCHAs or logins are not
security reports and will be declined (see CONTRIBUTING.md).
