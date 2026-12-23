"""One made-up site against the code of this repository: in this process, without a socket
and without waiting. For the tests; the table comes from ``run.py``, which serves the sites
over real connections and runs the installed command.

A pause is not waited for but added to the clock, so the pace of a run is measured in the
seconds it would have taken.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from scrapeplanner.analyze import Options, analyze
from scrapeplanner.models import Report
from tests.factory import sites
from tests.factory.server import Seen, Served

ORIGIN = "http://127.0.0.1:8000"


def run(row: dict[str, Any]) -> tuple[Served, Report]:
    """The site of ``row`` and what the tool says about it."""
    served = Served(sites.build(row["spec"]), ORIGIN)
    paused = 0.0

    def sleep(seconds: float) -> None:
        nonlocal paused
        paused += seconds

    def handler(request: httpx.Request) -> httpx.Response:
        target = request.url.raw_path.decode("ascii")
        headers = {name.lower(): value for name, value in request.headers.items()}
        answer = served.site.answer(target, headers, served.origin, len(served.log) + 1)
        at = time.monotonic() + paused
        served.log.append(Seen(at, target, headers.get("user-agent", ""), answer.status))
        fields = [("content-type", answer.content_type), *answer.headers]
        return httpx.Response(answer.status, headers=fields, content=answer.body)

    address = served.origin + served.site.start
    report = analyze(address, Options(), transport=httpx.MockTransport(handler), sleep=sleep)
    return served, report
