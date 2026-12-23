"""Run scrapeplanner against the made-up sites and count its claims.

    python -m tests.factory.run                       # this environment's scrapeplanner
    python -m tests.factory.run --python OTHER/bin/python --name before
    python -m tests.factory.run --seed 7 --name other-sites

The command runs as a user runs it: the installed package, real arguments, real sockets, the
default pace. On Linux it runs in a network without a way out (``isolate.py``). Takes about
two minutes. The numbers say how the code does on sites built for the purpose; they are never
mixed with the battle's numbers from real pages (docs/battle.md).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from tests.factory import judge, sites
from tests.factory.isolate import leave_the_network
from tests.factory.server import Factory, Served

HERE = Path(__file__).parent
RESULTS = HERE / "results"
Row = dict[str, Any]


def collect(
    rows: list[Row], python: str, parallel: int, options: list[str]
) -> list[tuple[Row, Served, Row]]:
    """(site, what it served, {report, code, err}) for every row."""
    with tempfile.TemporaryDirectory(prefix="factory-") as name:
        folder = Path(name)
        with Factory([sites.build(row["spec"]) for row in rows]) as served:
            job = {
                "out": str(folder),
                "addresses": {
                    str(row["id"]): one.origin + one.site.start
                    for row, one in zip(rows, served, strict=True)
                },
                "parallel": parallel,
                "options": options,
                "seconds": 540,
            }
            (folder / "job.json").write_text(json.dumps(job), encoding="utf-8")
            command = [python, str(HERE / "worker.py"), str(folder / "job.json")]
            subprocess.run(command, check=True, cwd=folder)
        codes = json.loads((folder / "codes.json").read_text("utf-8"))
        found = []
        for row, one in zip(rows, served, strict=True):
            text = (folder / f"{row['id']}.json").read_text("utf-8")
            err = (folder / f"{row['id']}.err").read_text("utf-8")
            report = json.loads(text) if text.startswith("{") else None
            code = codes[str(row["id"])]
            found.append((row, one, {"report": report, "code": code, "err": err}))
        return found


def count(found: list[tuple[Row, Served, Row]]) -> Row:
    """The claims per name and per kind of site, and every claim that is not right."""
    claims: dict[str, Counter[str]] = {name: Counter() for name in judge.CLAIMS}
    kinds: dict[str, Counter[str]] = defaultdict(Counter)
    per_kind: Counter[str] = Counter()
    rude: Counter[str] = Counter()
    notes: list[Row] = []
    crashed = requests = most = 0
    for row, served, run in found:
        spec, truth, report = row["spec"], row["truth"], run["report"]
        kind = judge.kind_of(spec, truth)
        per_kind[kind] += 1
        requests += len(served.log)
        most = max(most, len(served.log))
        if report is None or run["code"] not in (0, 3, 4):
            crashed += 1
            notes.append({"id": row["id"], "claim": "report", "outcome": "wrong"} | run)
            continue
        for claim in judge.judge(served.site, truth, report, served.log, served.origin):
            claims[claim.name][claim.outcome] += 1
            kinds[kind][claim.outcome] += 1
            if claim.outcome != "right":
                notes.append({"id": row["id"], "claim": claim.name, "outcome": claim.outcome})
                notes[-1]["note"] = claim.note.replace(served.origin, "")
        manners = judge.rudeness(served.site, truth, served.log)
        manners["elsewhere"] = judge.elsewhere(report, served.origin)
        rude.update(manners)
        for name, times in manners.items():
            if times:
                notes.append({"id": row["id"], "claim": "manners", "outcome": name, "times": times})
    total: Counter[str] = sum(claims.values(), Counter())
    return {
        "sites": len(found),
        "crashed": crashed,
        "total": {name: total[name] for name in judge.OUTCOMES},
        "claims": {n: {o: c[o] for o in judge.OUTCOMES} for n, c in claims.items()},
        "kinds": {
            n: {"sites": per_kind[n]} | {o: kinds[n][o] for o in judge.OUTCOMES}
            for n in sorted(per_kind)
        },
        "manners": {"requests": requests, "most per site": most} | dict(sorted(rude.items())),
        "not_right": notes,
    }


def dumps(result: Row) -> str:
    """JSON with one claim per line, so that two results can be compared line by line."""
    notes = ",\n".join(json.dumps(note, ensure_ascii=False) for note in result["not_right"])
    head = json.dumps({**result, "not_right": []}, indent=1, ensure_ascii=False)
    return head.removesuffix("[]\n}") + f"[\n{notes}\n]\n}}\n"


def table(result: Row, before: Row | None = None) -> str:
    """The result as Markdown, next to an earlier one when given."""
    heads = ["Right", "Wrong", "Missed", "Unsure"]

    def cells(now: dict[str, int], then: dict[str, int] | None) -> str:
        parts = []
        for name in judge.OUTCOMES:
            old = "" if then is None else f"{then[name]:,} → "
            parts.append(f"{old}{now[name]:,}")
        return " | ".join(parts)

    lines = ["| Claim | " + " | ".join(heads) + " |", "|---|" + "---:|" * 4]
    for name, now in result["claims"].items():
        lines.append(f"| {name} | {cells(now, before and before['claims'][name])} |")
    lines.append(f"| **all claims** | {cells(result['total'], before and before['total'])} |")
    lines += ["", "| Kind of site | Sites | " + " | ".join(heads) + " |", "|---|" + "---:|" * 5]
    for name, now in result["kinds"].items():
        then = before and before["kinds"][name]
        lines.append(f"| {name} | {now['sites']:,} | {cells(now, then)} |")
    lines += ["", "| Manners, from the servers' logs | " + ("Before | Now |" if before else "|")]
    lines.append("|---|" + "---:|" * (2 if before else 1))
    for name, value in result["manners"].items():
        old = "" if before is None else f" {before['manners'][name]:,} |"
        lines.append(f"| {name} |{old} {value:,} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--python", default=sys.executable, help="an environment's Python")
    parser.add_argument("--name", help="write results/NAME.json")
    parser.add_argument("--seed", type=int, help="other sites than the committed ones")
    parser.add_argument("--only", help="ids, separated by commas")
    parser.add_argument("--parallel", type=int, default=64)
    parser.add_argument("--keep", type=Path, help="write every report into this folder")
    args = parser.parse_args()
    if sys.platform == "linux" and not leave_the_network():
        print("note: no isolated network here; the sites are still on 127.0.0.1", file=sys.stderr)
    rows = sites.load() if args.seed is None else sites.rows(seed=args.seed)
    if args.only:
        wanted = {int(part) for part in args.only.split(",")}
        rows = [row for row in rows if row["id"] in wanted]
    found = collect(rows, args.python, args.parallel, [])
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
        for row, _, run in found:
            path = args.keep / f"{row['id']}.json"
            path.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
    result = count(found)
    if args.name:
        RESULTS.mkdir(exist_ok=True)
        path = RESULTS / f"{args.name}.json"
        path.write_text(dumps(result), encoding="utf-8")
    print(table(result))
    print(f"crashed: {result['crashed']}")


if __name__ == "__main__":
    main()
