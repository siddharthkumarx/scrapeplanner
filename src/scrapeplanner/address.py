"""The address the user typed, and what to say when nothing answers there.

Every message here is read by somebody whose run just failed: it names what is wrong in
plain words and what to do next. No request is sent from this module.
"""

from __future__ import annotations

import re
import socket
import ssl
from collections.abc import Iterator
from urllib.parse import urlsplit, urlunsplit

import httpx

_BROKEN_SCHEME = re.compile(r"(?i)^(https?)(?::(?!//)|;|(?=[/\\]))[/\\:]*(.+)$")
"""``https//host``, ``https:/host``, ``https;//host``, ``https:host``."""
_NO_NAME = re.compile(
    r"name or service not known|name resolution|getaddrinfo failed|nodename nor servname|"
    r"no address associated|no such host",
    re.IGNORECASE,
)
_NOT_TLS = re.compile(
    r"wrong[ _]version[ _]number|unknown[ _]protocol|packet[ _]length|http[ _]request|"
    r"record[ _]layer[ _]failure|record[ _]overflow",
    re.IGNORECASE,
)


class InvalidURL(ValueError):
    pass


def normalize_url(raw: str) -> str:
    """Add https:// when no scheme is given; only http(s) URLs with a host are allowed."""
    text = raw.strip()
    if not text:
        raise InvalidURL("no address given. Type the address of a page: https://host/page")
    broken = _BROKEN_SCHEME.match(text)
    if broken:
        meant = f"{broken.group(1).lower()}://{broken.group(2)}"
        raise InvalidURL(f"{raw!r} is not a complete web address. Did you mean {meant} ?")
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urlsplit(text)
        host = parts.hostname or ""
    except ValueError:
        raise InvalidURL(f"{raw!r} is not a web address. It looks like https://host/page") from None
    if parts.scheme not in ("http", "https"):
        hint = ""
        if re.fullmatch(r"h?t+p*s?|https?[a-z]", parts.scheme):
            hint = f" Did you mean https://{text.split('://', 1)[1]} ?"
        raise InvalidURL(
            f"not an http(s) URL: {raw!r}. A web address starts with https:// or http://.{hint}"
        )
    if parts.username or parts.password:
        raise InvalidURL("URLs with credentials are not supported (no logins)")
    _check_host(raw, host)
    try:
        port = parts.port
    except ValueError:
        port = 0
    if port == 0:
        raise InvalidURL(f"the port in {raw!r} is not a number from 1 to 65535")
    normal = urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", parts.query, ""))
    try:
        httpx.URL(normal)
    except httpx.InvalidURL:
        raise InvalidURL(f"{raw!r} is not a valid web address: check its spelling") from None
    return normal


def _check_host(raw: str, host: str) -> None:
    if not host:
        raise InvalidURL(f"there is no host name in {raw!r}. It looks like https://host/page")
    if re.search(r"\s", host):
        raise InvalidURL(f"there is a space in the host name of {raw!r}: write it without")
    if ":" in host:
        return  # an IPv6 address
    labels = host.removesuffix(".").split(".")
    if not all(labels):
        raise InvalidURL(f"the host name in {raw!r} has two dots in a row, or starts with one")
    if any(len(label) > 63 for label in labels) or len(host) > 253:
        raise InvalidURL(f"the host name in {raw!r} is too long to exist")


def _chain(exc: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def network_problem(exc: BaseException, url: str, timeout: float) -> tuple[str, str]:
    """(what happened, what to do next) for a request that got no answer."""
    causes = list(_chain(exc))
    text = " ".join(str(cause) for cause in causes)
    parts = urlsplit(url)
    host = parts.netloc
    if any(isinstance(cause, socket.gaierror) for cause in causes) or _NO_NAME.search(text):
        return (
            "no site of that name was found",
            "Check the spelling of the address, and that this computer is online",
        )
    if any(isinstance(cause, ssl.SSLError) for cause in causes) or "SSL" in text:
        if _NOT_TLS.search(text):
            return (
                "the server there does not answer over https",
                f"Try the same page with http:// : {url.replace('https://', 'http://', 1)}",
            )
        if "CERTIFICATE_VERIFY_FAILED" in text:
            return (
                "its security certificate is not valid for this computer",
                "Open the address in a browser: if it warns too, only the site's owner can fix "
                "it. scrapeplanner never skips this check",
            )
        return (
            "no secure connection could be made",
            "Open the address in a browser to see whether the site works at all",
        )
    if isinstance(exc, httpx.TimeoutException):
        longer = max(30, int(timeout * 2))
        return (
            f"no answer within {timeout:g} seconds",
            f"Try again later, or wait longer: --timeout {longer}",
        )
    if any(isinstance(cause, ConnectionRefusedError) for cause in causes) or "refused" in text:
        other = "http" if parts.scheme == "https" else "https"
        tip = "" if parts.port else f", or try it with {other}://"
        return (f"nothing answers at {host}", f"Check the address and its port{tip}")
    if isinstance(exc, httpx.RemoteProtocolError):
        return (
            "the server broke off its answer",
            "Try again later; if it happens every time, open the address in a browser",
        )
    return (
        str(exc)[:160] or type(exc).__name__,
        "Check the address, and that this computer is online",
    )
