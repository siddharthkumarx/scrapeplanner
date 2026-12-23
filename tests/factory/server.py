"""Serve made-up sites on this machine: one address (127.0.0.1 and a port) per site.

Every request is logged with its time, so that the pace and the addresses of a run are
measured where they arrive, not where they were sent.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from http import HTTPStatus

from tests.factory.odd import OddSite
from tests.factory.pages import Answer, Site


@dataclass
class Seen:
    """One request, as it arrived."""

    at: float
    target: str
    agent: str
    status: int


@dataclass
class Served:
    site: Site | OddSite
    origin: str = ""
    log: list[Seen] = field(default_factory=list)


def _wire(answer: Answer) -> bytes:
    phrase = HTTPStatus(answer.status).phrase
    lines = [f"HTTP/1.1 {answer.status} {phrase}", f"content-type: {answer.content_type}"]
    lines += [f"{name}: {value}" for name, value in answer.headers]
    lines += [f"content-length: {len(answer.body)}", "", ""]
    return "\r\n".join(lines).encode("latin-1") + answer.body


async def _talk(served: Served, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            head = await reader.readuntil(b"\r\n\r\n")
            at = time.monotonic()
            first, *rest = head.decode("latin-1").split("\r\n")
            target = first.split(" ")[1]
            headers = {}
            for line in rest:
                name, _, value = line.partition(":")
                headers[name.strip().lower()] = value.strip()
            answer = served.site.answer(target, headers, served.origin, len(served.log) + 1)
            agent = headers.get("user-agent", "")
            served.log.append(Seen(at, target, agent, answer.status))
            writer.write(_wire(answer))
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        writer.close()


class Factory:
    """Context manager: the sites are up inside the ``with`` block, in a thread."""

    def __init__(self, sites: Sequence[Site | OddSite]) -> None:
        self.served = [Served(site) for site in sites]
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    async def _start(self) -> None:
        for served in self.served:

            async def talk(
                reader: asyncio.StreamReader,
                writer: asyncio.StreamWriter,
                served: Served = served,
            ) -> None:
                await _talk(served, reader, writer)

            server = await asyncio.start_server(talk, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            served.origin = f"http://127.0.0.1:{port}"
        self._ready.set()

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.create_task(self._start())
        self._loop.run_forever()

    def __enter__(self) -> list[Served]:
        self._thread.start()
        if not self._ready.wait(60):
            raise RuntimeError("the made-up sites did not start")
        return self.served

    async def _finish(self) -> None:
        others = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        for task in others:
            task.cancel()
        await asyncio.gather(*others, return_exceptions=True)

    def __exit__(self, *exc: object) -> None:
        asyncio.run_coroutine_threadsafe(self._finish(), self._loop).result(10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(10)
        self._loop.close()
