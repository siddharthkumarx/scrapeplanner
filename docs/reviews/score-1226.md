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
| Rendering | was right, is not | 130 | 0 | 15 | 10 | 105 | 0 |
| Rendering | is right, was not | 26 | 20 | 0 | 0 | 6 | 0 |
| Rendering | other | 19 | 0 | 2 | 7 | 10 | 0 |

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
  not. 12 of the 13 are practice pages. On two the tool planned a small piece of inline JSON in
  place of the HTML list, and the reader finds no list of records in it; on one the reader finds
  names that the browser does not show.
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

Rendering, b, 15 pages: on 10 the tool says "not clear" where our reading finds the page's
values in the raw HTML; 0.2.0 had said so rightly. On five it took something else for the empty
place of the list, such as a loading mark, and sent four of the pages to a browser; the fifth it
planned from the site's settings.

## Step 2: what is fixed, each with a test that failed first

| Cause | Pages | Fix | Test |
|---|---|---|---|
| c | 13 plans | The battle reads inline data at the place that the plan names: an attribute, a variable, a call, or the string of a `JSON.parse` | `tests/battle/test_named_place.py` |
| b | 2 plans | The settings of a site and an analytics call are no longer taken for the page's one record. A lone object counts when its key or its variable names a record, or when it has a name of its own that is not the app's, the shop's or the visitor's, and at most one key of a site's settings. A cookie banner or a chat window can still pass, as before | `tests/unit/test_inline_rank.py` |
| b | 5 plans | JSON in an attribute, or in a string without a name, comes after the HTML where the raw HTML shows as many records; an attribute that speaks of one record is not the list | `tests/unit/test_inline_rank.py` |
| b | 1 plan | On a shop's front page, which lists sections, the shop's feed is no longer dropped as "not this page's records" | `tests/unit/test_shop_front.py` |
| - | 7 wrong estimates | "Page 1 of 4" in a pager, and "1 2 3 ... 19 20", are read as the length of the list | `tests/unit/test_plan_truth.py` |
| - | - | A run stores what a schema.org list holds; without it five stored plans came out differently when planned again | `tests/battle/test_rescore.py` |

**A fresh review found four serious faults in the first version of these fixes**, all fixed with
a test: a long name in a page could cost minutes; "Page 1 of 3" of a reviews widget was taken
for the length of the list; the HTML came before an attribute with twenty times its records; and
a lone record counted only under seventeen words, so a film or a hotel was lost. A second look
found one more: a new rule for empty list entries would have turned right browser plans into
wrong claims. That rule is gone again.

The review also showed that the battle could call a plan right from another list of the page.
So the reading of inline data changed in two ways. It is wider: it reads attributes, `var`, calls
and strings, and 11 of the 12 likely gains below come from that. And it is stricter: it reads
nothing but the named place wherever it can read it, and in the newly read places the records
must be those of the browser's list. For 63 of the 79 plans on inline data that were right on 26
Dec, the stored counts show that this very place had been read; for the other 16 the rows cannot
show it, and the numbers below take them as still right.

The 1,000 made-up sites judge as before: 0 wrong claims, nothing lost. On 132 stored recordings
of real and practice pages no plan and no estimate changed.

## Step 3: the measure

`proof/README.md` now says in one sentence, with both numbers, that the request estimate of the
two runs is not about the same pages. No label and no denominator was changed; the one rule that
changed, the reading of inline data, is described in step 2 and was not chosen for the score.

## Step 4: what the same day would give on the new code

The run of 26 Dec was planned again offline from its stored rows. They hold no page bodies, so
there are two answers: what the stored readings prove, and what is likely on top, because the
reader can now read data that it could not.

| On the pages of 26 Dec | Measured | Proven by stored readings | Likely |
|---|---|---|---|
| Plan worked | 500 of 691 (72.4%) | 504 of 691 (72.9%) | 516 of 691 (74.7%) |
| Undecided, counted as not worked | 186 | 182 | 170 |
| Wrong claims | 5 | 5 | 5 |
| Rendering | 508 of 549 (92.5%) | 507 of 549 (92.3%) | 509 of 549 (92.7%) |
| Rendering undecided | 148 | 148 | 148 |
| Estimate | 314 of 427 (73.5%) | 314 of 427 (73.5%) | 330 of 440 (75.0%) |

- The four proven plans are HTML plans that had been pushed aside. On one of these pages the
  tool now says "not clear" about the rendering, which counts as wrong: that is the 507.
- The twelve likely ones are 11 practice pages whose data the battle can read now, and the shop
  whose feed is the plan again. The likely estimates are practice pages too: 7 written page
  counts, and 13 measured for the first time, 9 of them right.
- The battle reads "Page 1 of 4" from the page as well, so on those pages the estimate is
  checked against the same words, not against a second source.
- The "likely" column is a forecast, not a measurement, and it is not published in `proof/`.
- 87 of the undecided plans are the stores that refused their feed. If they answer again, as
  they did on 12 Dec, most of them come back; if not, they stay undecided and the score stays
  near 75%. The code cannot decide that.

## What stays open

1. **The refused feeds (87 pages).** The rule to stop at a refusal is right and stays. Reading
   the page in the browser before asking for the feed would leave something to judge by, but it
   is a change of the method and the owner's to decide.
2. **Five lost plans of cause b.** Two have no fix: a long schema.org list beside the sections of
   a page builder, and a page whose raw HTML has little of its text; a rule for either would be
   written for one site. For three the new rules should help, but the stored rows cannot show
   it.
3. **15 lost renderings of cause b, none fixed.** On the 10 "not clear" pages the tool finds
   neither records nor their place, and says so. To claim "raw" there again could bring back
   wrong claims, and without the page bodies no better rule can be tested. The same goes for the
   five where a loading mark or a widget was taken for the list.
4. **Five plans of cause c:** the three above, and two whose names the browser may not show in
   full. And 7 of cause e, which stay undecided under the stricter reading.
5. **71 wrong estimates** where the tool and the battle count different lists on the same page
   and no page count is linked. The stored rows cannot tell which of the two is right. Four more
   are pages of one practice site that writes its page count in words of its own; a rule for them
   would be written for one site.
6. **"Next" alone is read by the battle as "two pages in all".** That is wrong, but the lists
   behind it are practice lists that do end early, so correcting it would turn wrong estimates
   into right ones that are not true. Left as it is.
7. **Two readings that would shrink a denominator**, so they are only named here: three practice
   pages that answered 404 or 403 are judged on rendering all the same, and the check page with
   HTTP 200 (8 pages) is not known as one.
8. **A page count can still be another's** where a foreign "Page 1 of 3" and the list's own "Next"
   stand together in one block of 200 characters or less.
