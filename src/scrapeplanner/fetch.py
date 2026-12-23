"""The only place that sends HTTP requests. See docs/architecture.md.

Guarantees, per run:

* robots.txt of a host is read before any other URL on that host, and every
  URL is checked against it for our user agent;
* at most ``max_requests`` requests in total, counting each redirect hop;
* at least ``delay`` seconds between requests, or what robots.txt asks for (crawl-delay,
  request-rate);
* the first block or challenge stops the run; later calls raise ``BlockedError``;
* a request is cut off after a wall-clock deadline, and the run stops sending once its
  network time is spent;
* no request goes to a loopback, private, link-local or reserved address (a redirect, a
  sitemap URL) unless the user's own URL is on one;
* no cookie jar, no proxies, no JavaScript.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urljoin, urlsplit

import httpx
from protego import Protego

from scrapeplanner import config
from scrapeplanner.address import network_problem
from scrapeplanner.detectors.antibot import classify_block
from scrapeplanner.models import RequestLogEntry, SkippedRequest, StopInfo
from scrapeplanner.record import Recorder

SkipReason = Literal["robots", "budget", "blocked", "crawl_delay", "address", "deadline"]
ROBOTS_MAX_BYTES = 512_000  # RFC 9309 §2.5: parse at least 500 KiB
REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
_CHARSET_RE = re.compile(rb"""<meta\b[^<>]{1,2000}charset=["']?([A-Za-z0-9_\-]+)""", re.IGNORECASE)


class FetchError(Exception):
    """Base class for requests the fetcher refused to send."""


class RobotsDisallowed(FetchError):
    pass


class BudgetExceeded(FetchError):
    pass


class BlockedError(FetchError):
    pass


class CrawlDelayTooLong(FetchError):
    pass


class UnsafeAddress(FetchError):
    """The URL's host is, or resolves to, a non-public address."""


class DeadlinePassed(FetchError):
    """The run's network time is spent."""


CONNECT_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.ProxyError)
"""No connection at all: the host does not resolve, refuses, or TLS fails."""
LOCAL_NAMES = ("localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback")


def _non_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return not ip.is_global or ip.is_multicast


def non_public_host(url: str, *, resolve: bool = False) -> str | None:
    """Why the host of ``url`` is not a public internet host, or ``None`` if it is.

    An IP literal is checked as written; a name is checked by its own spelling
    (``localhost``, ``*.localhost``) and, with ``resolve``, by every address it resolves
    to. A name that does not resolve is left to the request to fail."""
    try:
        host = (urlsplit(url).hostname or "").rstrip(".").lower()
    except ValueError:
        return "not a valid URL"
    if not host:
        return "no host"
    if host in LOCAL_NAMES or host.endswith(".localhost"):
        return f"{host} is a local name"
    try:
        return f"{host} is not a public address" if _non_public(host) else None
    except ValueError:
        pass  # a name, not an IP literal
    if not resolve:
        return None
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        return None
    for info in infos:
        address = str(info[4][0])
        try:
            if _non_public(address):
                return f"{host} resolves to a non-public address"
        except ValueError:
            continue
    return None


def follow_location(current: str, location: str) -> str | None:
    """The absolute http(s) URL a redirect points to, or ``None`` for a malformed one."""
    try:
        target = urljoin(current, location.strip())
        parts = urlsplit(target)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        httpx.URL(target)
    except (ValueError, httpx.InvalidURL):
        return None
    return target


@dataclass
class FetchedPage:
    """A response as the detectors see it (already decoded and size-capped)."""

    url: str
    final_url: str
    status: int
    headers: httpx.Headers
    body: bytes
    purpose: str
    truncated: bool = False
    elapsed_ms: int = 0
    redirects: list[str] = field(default_factory=list)
    too_many_redirects: bool = False
    bad_redirect: str | None = None
    """A redirect whose Location is not a valid http(s) URL (it is not followed)."""

    @property
    def content_type(self) -> str:
        return str(self.headers.get("content-type", "")).split(";")[0].strip().lower()

    @property
    def cookie_names(self) -> list[str]:
        names = []
        for value in self.headers.get_list("set-cookie"):
            name = value.split("=", 1)[0].strip()
            if name:
                names.append(name)
        return names

    @property
    def text(self) -> str:
        return decode_body(self.body, self.headers.get("content-type", ""))

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


def decode_body(body: bytes, content_type: str) -> str:
    """Decode with the header charset, then a <meta charset>, then UTF-8."""
    candidates: list[str] = []
    match = re.search(r"charset=([\w\-]+)", content_type, re.IGNORECASE)
    if match:
        candidates.append(match.group(1))
    meta = _CHARSET_RE.search(body[:4096])
    if meta:
        candidates.append(meta.group(1).decode("ascii", "ignore"))
    candidates.append("utf-8")
    for encoding in candidates:
        try:
            return body.decode(encoding)
        except (LookupError, UnicodeError):  # "undefined" raises a bare UnicodeError
            continue
    return body.decode("utf-8", errors="replace")


_HTML_START = re.compile(r"\s*(?:<!--.{0,2000}?-->\s*)*<(?:!doctype\s+html|html)\b", re.I | re.S)


def decode_robots(body: bytes) -> str:
    """robots.txt is UTF-8 (RFC 9309, 2.3), whatever charset the server names. A byte order
    mark is not part of the first line: read as if it were, ``User-agent: *`` was no line at
    all and its rules were lost. A file in UTF-16 is read too: its rules are meant."""
    if body.startswith((b"\xff\xfe", b"\xfe\xff")):
        return body.decode("utf-16", errors="replace")
    return body.decode("utf-8-sig", errors="replace")


@dataclass
class HostRobots:
    """robots.txt state for one host."""

    url: str
    status: int | None
    parser: Protego | None
    disallow_all: bool
    text: str = ""
    note: str | None = None
    unreachable: bool = False
    """No connection could be made to the host at all."""
    advice: str | None = None
    """What to do next when the host could not be read, in words."""

    def allowed(self, url: str) -> bool:
        if self.disallow_all:
            return False
        if self.parser is None:
            return True
        return bool(self.parser.can_fetch(url, config.UA_TOKEN))

    @property
    def crawl_delay(self) -> float | None:
        if self.parser is None:
            return None
        value = self.parser.crawl_delay(config.UA_TOKEN)
        return float(value) if value is not None else None

    @property
    def request_rate(self) -> str | None:
        """``Request-rate`` as "requests/seconds s", such as ``1/5s``."""
        rate = self.parser.request_rate(config.UA_TOKEN) if self.parser else None
        return f"{rate.requests}/{rate.seconds}s" if rate is not None else None

    @property
    def pace(self) -> float:
        """Seconds between two requests that this host asks for, by either field."""
        rate = self.parser.request_rate(config.UA_TOKEN) if self.parser else None
        per = rate.seconds / rate.requests if rate is not None and rate.requests > 0 else 0.0
        return max(self.crawl_delay or 0.0, per)


def host_key(url: str) -> str:
    """``scheme://host`` of ``url``; "" for a malformed URL (it matches no host)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    return f"{parts.scheme}://{parts.netloc.lower()}"


class PoliteFetcher:
    def __init__(
        self,
        *,
        max_requests: int = config.MAX_REQUESTS,
        delay: float = config.DELAY_SECONDS,
        timeout: float = config.TIMEOUT_SECONDS,
        max_body_bytes: int = config.MAX_BODY_BYTES,
        transport: httpx.BaseTransport | None = None,
        recorder: Recorder | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        allow_private: bool = False,
        run_transfer_seconds: float = config.RUN_TRANSFER_SECONDS,
        resolve_hosts: bool | None = None,
    ) -> None:
        if not 1 <= max_requests <= config.MAX_REQUESTS_CAP:
            raise ValueError(f"max_requests must be between 1 and {config.MAX_REQUESTS_CAP}")
        self.max_requests = max_requests
        self.base_delay = max(0.0, delay)
        self.max_body_bytes = max_body_bytes
        self.timeout = timeout
        self.request_deadline = timeout * config.REQUEST_DEADLINE_FACTOR
        self.run_transfer_seconds = run_transfer_seconds
        self.transfer_seconds = 0.0
        self.allow_private = allow_private
        """The user's own URL is on a non-public address: such hosts may be requested."""
        # a test's mock transport has no DNS to ask
        self._resolve = transport is None if resolve_hosts is None else resolve_hosts
        self.recorder = recorder
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None
        self.log: list[RequestLogEntry] = []
        self.skipped: list[SkippedRequest] = []
        self.stopped: StopInfo | None = None
        self.robots: dict[str, HostRobots] = {}
        self.pages: list[FetchedPage] = []
        """Every response received, in order (used for anti-bot detection)."""
        self._client = httpx.Client(
            transport=transport,
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,  # never pick up proxies from the environment
            headers={
                "User-Agent": config.USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en",
            },
        )

    # -- public API -----------------------------------------------------

    @property
    def requests_used(self) -> int:
        return len(self.log)

    @property
    def remaining(self) -> int:
        return self.max_requests - self.requests_used

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteFetcher:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def delay_for(self, url: str) -> float:
        robots = self.robots.get(host_key(url))
        return max(self.base_delay, robots.pace if robots else 0.0)

    def is_allowed(self, url: str) -> bool | None:
        """robots.txt verdict for ``url``; ``None`` if that host's robots is not loaded."""
        robots = self.robots.get(host_key(url))
        return robots.allowed(url) if robots else None

    def load_robots(self, url: str) -> HostRobots:
        """Fetch and parse robots.txt for the host of ``url`` (once per host)."""
        key = host_key(url)
        if key in self.robots:
            return self.robots[key]
        robots_url = f"{key}/robots.txt"
        try:
            page = self._get(robots_url, "robots", max_bytes=ROBOTS_MAX_BYTES, follow=True)
        except CONNECT_ERRORS as exc:
            what, advice = network_problem(exc, url, self.timeout)
            state = HostRobots(robots_url, None, None, True, note=what, advice=advice)
            state.unreachable = True
        except httpx.HTTPError as exc:
            what, advice = network_problem(exc, url, self.timeout)
            state = HostRobots(robots_url, None, None, True, note=what, advice=advice)
        except (UnsafeAddress, DeadlinePassed, BudgetExceeded) as exc:
            reason = {
                UnsafeAddress: "robots.txt is on, or redirected to, a non-public address",
                DeadlinePassed: "the run's network time was spent",
                BudgetExceeded: "the request budget was spent",
            }[type(exc)]
            state = HostRobots(
                robots_url, None, None, True, note=f"{reason}: treated as disallow-all"
            )
        else:
            state = self._robots_from_response(robots_url, page)
        self.robots[key] = state
        if state.pace > config.MAX_CRAWL_DELAY:
            asked = f"crawl-delay {state.crawl_delay:g}s" if state.crawl_delay else ""
            if state.pace > (state.crawl_delay or 0.0):
                asked = f"request-rate {state.request_rate}"
            self.stopped = StopInfo(
                reason="crawl_delay",
                url=robots_url,
                detail=f"robots.txt sets {asked}: above {config.MAX_CRAWL_DELAY:g}s "
                "scrapeplanner makes no plan",
            )
        return state

    def fetch(
        self, url: str, purpose: str, *, follow: bool = True, max_bytes: int | None = None
    ) -> FetchedPage:
        """GET ``url`` after robots, budget and delay checks. Follows redirects."""
        return self._get(url, purpose, max_bytes=max_bytes, follow=follow, check_robots=True)

    # -- internals ------------------------------------------------------

    def _robots_from_response(self, robots_url: str, page: FetchedPage) -> HostRobots:
        status = page.status
        if 200 <= status < 300:
            text = decode_robots(page.body)
            if _HTML_START.match(text):  # whatever type it is sent as
                return HostRobots(
                    robots_url, status, None, False, note="robots.txt served HTML; no rules"
                )
            return HostRobots(robots_url, status, Protego.parse(text), False, text=text)
        if status in (401, 403):
            return HostRobots(
                robots_url,
                status,
                None,
                True,
                note=f"robots.txt answered {status}: treated as disallow-all",
            )
        if 400 <= status < 500:
            return HostRobots(robots_url, status, None, False, note=f"no robots.txt ({status})")
        return HostRobots(
            robots_url,
            status,
            None,
            True,
            note=f"robots.txt answered {status}: treated as disallow-all",
        )

    def _get(
        self,
        url: str,
        purpose: str,
        *,
        max_bytes: int | None,
        follow: bool,
        check_robots: bool = False,
    ) -> FetchedPage:
        redirects: list[str] = []
        current = url
        if follow_location(url, url) is None:  # a malformed URL from the site
            self._skip(url, purpose, "address")
            raise UnsafeAddress(url)
        for _hop in range(config.MAX_REDIRECTS + 1):
            self._check_address(current, purpose)
            if check_robots:
                self._check_robots(current, purpose)
            page = self._send(current, purpose, max_bytes or self.max_body_bytes)
            page.url = url
            page.redirects = redirects
            if self.stopped is not None:
                return page
            location = page.headers.get("location")
            if follow and page.status in REDIRECT_CODES and location:
                target = follow_location(current, location)
                if target is None:
                    page.bad_redirect = location[:200]
                    return page  # a malformed Location: the redirect is not followed
                redirects.append(current)
                current = target
                continue
            return page
        page.too_many_redirects = True
        return page

    def _check_address(self, url: str, purpose: str) -> None:
        if self.allow_private:
            return
        if non_public_host(url, resolve=self._resolve) is not None:
            self._skip(url, purpose, "address")
            raise UnsafeAddress(url)

    def _check_robots(self, url: str, purpose: str) -> None:
        if self.stopped is not None:
            self._skip(url, purpose, "blocked")
            raise BlockedError(self.stopped.detail)
        robots = self.load_robots(url)
        stopped = self._current_stop()  # load_robots may have stopped the run
        if stopped is not None:
            reason: SkipReason = "crawl_delay" if stopped.reason == "crawl_delay" else "blocked"
            self._skip(url, purpose, reason)
            raise BlockedError(stopped.detail)
        if not robots.allowed(url):
            self._skip(url, purpose, "robots")
            raise RobotsDisallowed(url)

    def _current_stop(self) -> StopInfo | None:
        return self.stopped

    def _skip(self, url: str, purpose: str, reason: SkipReason) -> None:
        self.skipped.append(SkippedRequest(url=url, purpose=purpose, reason=reason))

    def _send(self, url: str, purpose: str, max_bytes: int) -> FetchedPage:
        if self.stopped is not None:
            self._skip(url, purpose, "blocked")
            raise BlockedError(self.stopped.detail)
        if self.requests_used >= self.max_requests:
            self._skip(url, purpose, "budget")
            raise BudgetExceeded(url)
        if self.transfer_seconds >= self.run_transfer_seconds:
            self._skip(url, purpose, "deadline")
            raise DeadlinePassed(url)
        self._wait(url)
        self._client.cookies.clear()  # never send cookies back
        started = self._clock()
        entry = RequestLogEntry(url=url, purpose=purpose)
        self.log.append(entry)
        try:
            with self._client.stream("GET", url) as response:
                chunks: list[bytes] = []
                size = 0
                truncated = False
                limit = min(
                    self.request_deadline, self.run_transfer_seconds - self.transfer_seconds
                )
                for chunk in response.iter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size > max_bytes:
                        truncated = True
                        break
                    if self._clock() - started > limit:
                        raise httpx.ReadTimeout(
                            f"no complete answer within {limit:g}s", request=response.request
                        )
                body = b"".join(chunks)[:max_bytes]
                status = response.status_code
                headers = response.headers
        except (UnicodeError, httpx.InvalidURL) as exc:
            # a host name no resolver can take (a site may redirect to http://a..b/)
            entry.error = f"not a valid address: {exc}"[:200]
            raise httpx.UnsupportedProtocol(entry.error) from exc
        except httpx.HTTPError as exc:
            entry.error = f"{type(exc).__name__}: {exc}"[:200]
            entry.elapsed_ms = int((self._clock() - started) * 1000)
            if self.recorder is not None:
                self.recorder.save_error(url, purpose, exc)
            raise
        finally:
            self._last_request = self._clock()
            self.transfer_seconds += self._last_request - started
        entry.status = status
        entry.bytes = len(body)
        entry.elapsed_ms = int((self._clock() - started) * 1000)
        page = FetchedPage(
            url=url,
            final_url=url,
            status=status,
            headers=headers,
            body=body,
            purpose=purpose,
            truncated=truncated,
            elapsed_ms=entry.elapsed_ms,
        )
        self.pages.append(page)
        if self.recorder is not None:
            self.recorder.save(page)
        block = classify_block(status, headers, page.cookie_names, page.text)
        if block is not None:
            reason, detail = block
            self.stopped = StopInfo(reason=reason, url=url, detail=detail)
        return page

    def _wait(self, url: str) -> None:
        if self._last_request is None:
            return
        gap = self.delay_for(url)
        waited = self._clock() - self._last_request
        if waited < gap:
            self._sleep(gap - waited)
