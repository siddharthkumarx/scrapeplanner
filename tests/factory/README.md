# The factory: 1,000 made-up sites with a known right plan

The battle (docs/battle.md) asks how often the plan is right on real pages. It cannot say
why: nobody knows for certain what a real site would have allowed. Here the sites are built
for the purpose, so the right plan is known, and it is written down before the tool sees them.

These numbers are about made-up sites. They are never mixed with the battle's numbers, and
they say nothing about how common a kind of site is.

## What is in it

`sites.jsonl` holds every site and its right plan, one per line:

- 850 from a matrix of 12 properties (`spec.py`): who draws the page, where the records are,
  how a listing goes on, the shop platform or a look-alike, robots.txt, the pace it asks
  for, the sitemap, a wall in front, who gets another page, bot management, the language.
  Every pair of two values that can exist together is there at least once (1,997 pairs),
  with a fixed seed. The pairs that cannot exist are named with their reason.
- 150 odd addresses (`odd.py`): 49 kinds of three each, such as a PDF, a login form, a list
  inside an iframe, prices filled in by a script, one featured product in the JSON-LD of a
  listing of others.

`truth.py` works out the right plan from the spec alone. It does not import
`scrapeplanner`. `selfcheck.py` checks it with Chromium: the records are in the raw page, in
the JSON-LD, in the script tag, or only on the drawn page, as the plan says.

## Run it

```bash
uv run python -m tests.factory.run                     # about two minutes, prints the table
uv run python -m tests.factory.run --name after        # and writes results/after.json
uv run python -m tests.factory.run --seed 7            # 1,000 sites that nobody has seen
uv run --group visual python -m tests.factory.selfcheck   # the plans against a browser
```

The run starts the installed command with real arguments and real sockets, at the default
pace, one address on 127.0.0.1 per site. On Linux it runs in a network that has no way out.
No check of the tool is loosened for it: a run that starts on this machine itself may use
this machine's addresses.

## How a claim is judged

`judge.py` compares every claim on the report's screen with the right plan:

- **right**;
- **wrong**: the report says something that is not so;
- **missed**: the report does not know, or says so, although the site gave the answer;
- **unsure**: the report does not know, and the site gave no sign. That is honest.

The manners come from the servers' logs, not from the report: requests to an address that
robots.txt forbids, requests closer together than the pace, more than ten, any after a
refusal, any to another host. All of them must be 0.
