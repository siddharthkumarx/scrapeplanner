"""Run the installed ``scrapeplanner`` command for many addresses at once.

Started by ``run.py`` with the Python of the environment under test, by its path: it needs
the standard library and an installed scrapeplanner, nothing of this repository. Each run is
a process of its own that calls the command's ``main`` with real arguments; forking after
the import saves its half second, a thousand times over.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def one(address: str, out: Path, options: list[str]) -> None:
    from scrapeplanner import cli

    for stream, name in ((1, "json"), (2, "err")):
        handle = os.open(out.with_suffix(f".{name}"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
        os.dup2(handle, stream)
    sys.argv = ["scrapeplanner", address, "--json", *options]
    code = 0
    try:
        cli.main()
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else 1
    except BaseException as error:
        print(f"traceback: {type(error).__name__}: {error}", file=sys.stderr)
        code = 99
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


def main() -> None:
    from scrapeplanner import cli  # noqa: F401 - imported once, before the forks

    job = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    folder, waiting = Path(job["out"]), list(job["addresses"].items())[::-1]
    running: dict[int, str] = {}
    codes: dict[str, int] = {}
    deadline = time.monotonic() + job["seconds"]
    while waiting or running:
        while waiting and len(running) < job["parallel"]:
            name, address = waiting.pop()
            child = os.fork()
            if child == 0:
                one(address, folder / name, job["options"])
            running[child] = name
        child, status = os.waitpid(-1, 0)
        if child in running:
            codes[running.pop(child)] = os.waitstatus_to_exitcode(status)
        if time.monotonic() > deadline:
            sys.exit(f"{len(waiting) + len(running)} runs left after {job['seconds']} s")
    (folder / "codes.json").write_text(json.dumps(codes), encoding="utf-8")


if __name__ == "__main__":
    main()
