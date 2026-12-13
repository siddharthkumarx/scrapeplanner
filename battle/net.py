"""Every request the battle sends itself goes through here.

* user agent ``scrapeplanner-battle/<version> (+<repo>/blob/main/docs/battle.md)``;
* robots.txt is checked for every URL, for both ``scrapeplanner-battle`` and
  ``scrapeplanner``; a robots.txt that could not be read means "disallow everything";
* at least ``MIN_GAP`` seconds between two requests to one host, across the whole run
  (scrapeplanner's own requests included: it runs with the same gap);
* at most ``VERIFY_BUDGET`` verification requests per site (a browser page load counts
  as one); redirects are followed by hand and every hop counts;
* the first block or challenge (any 401, 403, 429 or 503, or a challenge page) stops
  every later request to that host in this run; no retry, no cookie sent back, no proxy.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from protego import Protego

from battle import signatures
from scrapeplanner import __version__
from scrapeplanner.config import PROJECT_URL
from scrapeplanner.fetch import decode_body, follow_location

UA_TOKEN = "scrapeplanner-battle"
USER_AGENT = f"{UA_TOKEN}/{__version__} (+{PROJECT_URL}/blob/main/docs/battle.md)"
ROBOTS_TOKENS = (UA_TOKEN, "scrapeplanner")
MIN_GAP = 2.0
VERIFY_BUDGET = 5
SCRAPEPLANNER_BUDGET = 10
TIMEOUT = 20.0
MAX_BYTES = 5_000_000
MAX_HOPS = 5
BLOCK_STATUSES = frozenset({401, 403, 429, 503})


class UserAgentTransport(httpx.BaseTransport):
    """Sets the battle's user agent on every request (scrapeplanner's own run included) and,
    with a gate, keeps the per-host pace for every thread of the shard."""

    def __init__(
        self,
        inner: httpx.BaseTransport | None = None,
        gate: HostGate | None = None,
        hosts: HostState | None = None,
    ) -> None:
        self.inner = inner or httpx.HTTPTransport()
        self.gate = gate
        self.hosts = hosts

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        request.headers["User-Agent"] = USER_AGENT
        host = (request.url.host or "").lower()
        if self.hosts is not None:
            stop = self.hosts.stopped_for(host)
            if stop:
                # The first block stops the host for the whole run: nothing more is sent.
                raise httpx.ConnectError(f"battle: host stopped ({stop})", request=request)
        if self.gate is not None:
            robots = self.hosts.robots.get(host) if self.hosts is not None else None
            self.gate.wait(host, robots.crawl_delay() if robots else None)
        return self.inner.handle_request(request)

    def close(self) -> None:
        self.inner.close()


class HostGate:
    """At least ``gap`` seconds between two requests to one host, for every thread."""

    def __init__(
        self,
        gap: float = MIN_GAP,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.gap = gap
        self._clock = clock
        self._sleep = sleep
        self._last: dict[str, float] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock(self, host: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(host, threading.Lock())

    def wait(self, host: str, gap: float | None = None) -> None:
        """Block until a request to ``host`` may start, then mark it as started."""
        host = host.lower()
        with self._lock(host):
            last = self._last.get(host)
            need = max(self.gap, gap or 0.0)
            if last is not None:
                waited = self._clock() - last
                if waited < need:
                    self._sleep(need - waited)
            self._last[host] = self._clock()

    def mark(self, host: str) -> None:
        """Record a request sent elsewhere (scrapeplanner's own run, a browser load)."""
        with self._lock(host.lower()):
            self._last[host.lower()] = self._clock()


@dataclass
class Robots:
    """robots.txt of one host, as the battle reads it."""

    status: int | None
    parser: Protego | None
    disallow_all: bool
    note: str = ""

    @classmethod
    def from_response(cls, status: int | None, text: str, content_type: str = "") -> Robots:
        if status is None:
            return cls(None, None, True, "robots.txt unreachable: disallow all")
        if 200 <= status < 300:
            if "html" in content_type and "<html" in text[:2000].lower():
                return cls(status, None, False, "robots.txt served HTML: no rules")
            return cls(status, Protego.parse(text), False)
        if status in (401, 403) or status >= 500:
            return cls(status, None, True, f"robots.txt answered {status}: disallow all")
        return cls(status, None, False, f"no robots.txt ({status})")

    def allowed(self, url: str) -> bool:
        if self.disallow_all:
            return False
        if self.parser is None:
            return True
        return all(self.parser.can_fetch(url, token) for token in ROBOTS_TOKENS)

    def crawl_delay(self) -> float | None:
        if self.parser is None:
            return None
        delays = [self.parser.crawl_delay(token) for token in ROBOTS_TOKENS]
        values = [float(d) for d in delays if d is not None]
        return max(values) if values else None


@dataclass
class Response:
    url: str
    final_url: str
    status: int
    headers: httpx.Headers
    body: bytes
    hops: int

    @property
    def text(self) -> str:
        return decode_body(self.body, self.headers.get("content-type", ""))

    @property
    def content_type(self) -> str:
        return str(self.headers.get("content-type", "")).split(";")[0].strip().lower()

    @property
    def cookie_names(self) -> list[str]:
        return [v.split("=", 1)[0].strip() for v in self.headers.get_list("set-cookie") if "=" in v]


@dataclass
class Refused:
    """A request the battle did not send, and why."""

    url: str
    reason: str  # robots | budget | stopped | offsite | error
    detail: str = ""


@dataclass
class SiteBudget:
    """Verification requests of one site, and the stop state of its host."""

    limit: int = VERIFY_BUDGET
    used: int = 0
    log: list[dict[str, object]] = field(default_factory=list)

    def take(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        return True


class HostState:
    """Shared per host for the whole run: robots, and the first block that stops it."""

    def __init__(self) -> None:
        self.robots: dict[str, Robots] = {}
        self.stopped: dict[str, str] = {}
        self._guard = threading.Lock()

    def stop(self, host: str, why: str) -> None:
        with self._guard:
            self.stopped.setdefault(host.lower(), why)

    def stopped_for(self, host: str) -> str | None:
        return self.stopped.get(host.lower())


def is_block(status: int, text: str, headers: httpx.Headers) -> str | None:
    """A block or challenge: stop the host. Detection only, never a retry."""
    if status in BLOCK_STATUSES:
        return f"HTTP {status}"
    challenge = signatures.challenge_marker(text, headers, status)
    if challenge:
        return f"challenge page ({challenge})"
    return None


class Client:
    """The battle's HTTP client for one site's verification requests."""

    def __init__(
        self,
        gate: HostGate,
        hosts: HostState,
        budget: SiteBudget,
        *,
        transport: httpx.BaseTransport | None = None,
        allowed_hosts: frozenset[str] = frozenset(),
    ) -> None:
        self.gate = gate
        self.hosts = hosts
        self.budget = budget
        self.allowed_hosts = allowed_hosts
        self._client = httpx.Client(
            transport=UserAgentTransport(transport) if transport else UserAgentTransport(),
            timeout=TIMEOUT,
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": USER_AGENT, "Accept": "*/*", "Accept-Language": "en"},
        )

    def close(self) -> None:
        self._client.close()

    def robots_for(self, url: str) -> Robots | None:
        return self.hosts.robots.get(_host(url))

    def get(self, url: str, purpose: str) -> Response | Refused:
        current = url
        for hop in range(MAX_HOPS + 1):
            host = _host(current)
            if self.allowed_hosts and host not in self.allowed_hosts:
                return Refused(current, "offsite", "the battle reads only the site's own hosts")
            stop = self.hosts.stopped_for(host)
            if stop:
                return Refused(current, "stopped", stop)
            robots = self.hosts.robots.get(host)
            if robots is None:
                return Refused(current, "robots", "robots.txt of this host was not read")
            if not robots.allowed(current):
                return Refused(current, "robots", robots.note or "disallowed")
            if not self.budget.take():
                return Refused(current, "budget", f"{self.budget.limit} verification requests")
            self.gate.wait(host, robots.crawl_delay())
            entry: dict[str, object] = {"url": current, "purpose": purpose}
            self.budget.log.append(entry)
            try:
                with self._client.stream("GET", current) as r:
                    chunks, size = [], 0
                    for chunk in r.iter_bytes():
                        chunks.append(chunk)
                        size += len(chunk)
                        if size > MAX_BYTES:
                            break
                    body = b"".join(chunks)[:MAX_BYTES]
                    status, headers = r.status_code, r.headers
            except httpx.HTTPError as exc:
                entry["error"] = type(exc).__name__
                return Refused(current, "error", type(exc).__name__)
            entry["status"] = status
            self._client.cookies.clear()
            response = Response(url, current, status, headers, body, hop)
            block = is_block(
                status, response.text if status >= 400 or size < 60_000 else "", headers
            )
            if block:
                self.hosts.stop(host, f"{block} on {current}")
                entry["blocked"] = block
                return response
            location = headers.get("location")
            if status in (301, 302, 303, 307, 308) and location:
                target = follow_location(current, location)
                if target is None:
                    return Refused(current, "error", "a malformed redirect")
                current = target
                continue
            return response
        return Refused(current, "error", "too many redirects")


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
