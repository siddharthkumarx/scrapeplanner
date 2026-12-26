# Why the score fell on 26 Dec 2026

Branch `score-1226`, row FX-1226-01 of the fix list. The question: plan worked fell from 577
of 693 pages (83.3%, `battle-2026-12-12`, version 0.2.0) to 500 of 691 (72.4%,
`battle-2026-12-26`, version 0.2.2), on the same list of 1,000 pages. Every number here comes
from those two stored runs. The table with one cause per page is in the private repository;
this page has the counts and names no site other than practice sites. No request was sent to
any site for this work.

**In short:** most of the fall is not the tool. On 26 Dec, 97 stores answered the request for
their public product feed with HTTP 429; on 12 Dec all 97 had answered it. The battle's rule
is to stop there, so no second reading was made. That alone turned 87 plans from right to
undecided.

## Two things changed at once

Between the two runs not only the tool changed. The run of 12 Dec still used the battle code
of 11 Dec; the readings corrected since then reached `main` on 13 Dec and later, so they
were used for the first time on 26 Dec. A comparison of the two rates measures both changes
and the web of that day together.

## Step 1: every page that moved, by cause

- **a**: the tool became more careful, or plans better, and is right
- **b**: the tool lost a right answer
- **c**: our own second reading cannot decide, or is wrong
- **d**: the site changed or refused
- **e**: the measure itself changed

| Check | Move | Pages | a | b | c | d | e |
|---|---|---|---|---|---|---|---|
| Plan | was right, is not | 136 | 0 | 10 | 16 | 103 | 7 |
| Plan | is right, was not | 59 | 40 | 0 | 0 | 5 | 14 |
| Plan | other | 15 | 0 | 1 | 1 | 13 | 0 |
| **Plan** | **all moves** | **210** | **40** | **11** | **17** | **121** | **21** |
| Estimate | was right, is not | 70 | 0 | 0 | 4 | 64 | 2 |
| Estimate | is right, was not | 179 | 13 | 0 | 0 | 11 | 155 |
| Estimate | other, almost all not measured before and wrong now | 95 | 2 | 0 | 0 | 4 | 89 |
| Rendering | was right, is not | 130 | 0 | 5 | 10 | 105 | 10 |
| Rendering | is right, was not | 26 | 20 | 0 | 0 | 6 | 0 |
| Rendering | other | 19 | 0 | 1 | 7 | 10 | 1 |

577 - 136 + 59 = 500.

What is behind the 136 lost plans:

- **d, 87 pages:** the store refused its feed (HTTP 429). The feed request is the same as on
  12 Dec, when no feed at all answered 429. It is not our pace inside a run either: 15 of the
  16 machines asked such stores; on 10 of them every one refused, from the first on, on three
  all but one, and on two none. So it goes with the machine, most likely with its address. Why
  the platform refuses it cannot be proven from here.
- **d, 16 pages:** eight show a check page ("Please wait while your request is being
  verified...") with HTTP 200, on three hosts; eight did not answer, answered with an error,
  or blocked the run.
- **c, 16 pages:** in 13 the plan names data that the battle's own reader could not read: JSON
  in an attribute of an element, or assigned with `var`. 0.2.2 finds such data, the reader did
  not. 12 of the 13 are practice pages. In three the reader finds the data, but no names in it
  that the page shows.
- **b, 10 pages:** the tool preferred something worse than the list it saw in the HTML: JSON in
  an attribute (4), an unnamed JSON string (1), an object with the site's settings (2); it
  dropped a shop's whole catalog because the front page lists sections (1), and a schema.org
  list for the same reason (1); and once it planned HTML that a script mostly draws.
- **e, 7 pages:** the same page with the same plan. Since 13 Dec a list counts in the browser
  reading only if its names are shown as text, and a browser page with less than half of the
  raw text does not decide.

The estimate: 154 pages were measured in both runs, and 151 of them were right on 12 Dec, 135
on 26 Dec; 14 of the 16 that turned wrong are stores that refused their feed. The other 273
pages of 26 Dec were not measured on 12 Dec, nearly all because a list plan then counted one
request per record. Of those, 179 were right (65.6%).
