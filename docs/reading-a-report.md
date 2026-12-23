# How to read a report

The parts of the full report in the README ([A real run](../README.md#a-real-run)), the
practice product page on web-scraping.dev recorded on 8 Dec 2026.

- **Verdict**: `GOOD FIT` (a usable method and no bot management in the way),
  `POSSIBLE, WITH CARE` (bot management in front, a refused request, only a browser works, or
  something to check first), `NOT A FIT` (blocked, challenged, disallowed by robots.txt, or
  behind a login), `UNKNOWN` (nothing to plan from: no connection, a file, a page that says
  "not found" or asks for consent first).
- **Check first**: the plan rests on something the raw page did not show. One look in your
  browser settles it; do it before you write code.
- **Plan**: every method, cheapest first. *Recommended* is the first one that can reach all
  N records; *usable* ones are fallbacks. "Req. for 1,000" is the number of requests for
  1,000 records (`--items`). Here both are 1,000: the page holds one product, so either
  method reads one detail page per record, 34 minutes at the 2 s robots.txt asks for.
  Structured data comes earlier in the plan's order, so it is the one recommended.
- **Rules**: what robots.txt allows for the paths the plan would use, its crawl-delay, and
  the sitemap it found. A disallowed path is never requested.
- **Data found**: the evidence: feeds that answered, schema.org records with their filled
  fields, embedded JSON, and how much text the raw HTML holds.
- **Risks / Next steps**: what to watch and what to do. Reviews can name people, so the
  report says to collect only the fields you need; on a blocked site it says to ask the
  owner for access or an export.
- **Request log**: every request the tool itself sent.
