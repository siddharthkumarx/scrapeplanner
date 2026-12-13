"""One plain browser load of a page: the second reading of the battle.

Plain means: headless Chromium as Playwright ships it, the battle's own user agent, no
stealth plugin, no changed fingerprint, no proxy, no stored cookies, no CAPTCHA solving.
Chromium runs with its sandbox on (audit P-26): the pages are third-party, some behind bot
management, and the runner holds a key to the vault. Requests to a loopback, private,
link-local or reserved address are dropped. Images, fonts and media are not loaded.
Requests to the site's own hosts are checked against its robots.txt and dropped when
disallowed. A load counts as one verification
request; the page's own script and data requests are counted and recorded, not paced.
"""

from __future__ import annotations

import contextlib
import os
import threading
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Error, Playwright, Route, sync_playwright

from battle import net, signatures
from battle.sitelist import registrable
from scrapeplanner.fetch import non_public_host

NAV_TIMEOUT_MS = 25_000
SETTLE_MS = 6_000
SKIP_TYPES = frozenset({"image", "media", "font"})
NO_SANDBOX_ENV = "BATTLE_CHROMIUM_NO_SANDBOX"
"""Set to 1 only on a local machine whose kernel refuses Chromium's sandbox; the workflow
never sets it."""


def sandboxed() -> bool:
    return os.environ.get(NO_SANDBOX_ENV) != "1"


@dataclass
class BrowserLoad:
    url: str
    ok: bool = False
    status: int | None = None
    final_url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    cookies: list[str] = field(default_factory=list)
    requests: list[str] = field(default_factory=list)
    """URLs the page requested (scripts, data); kept to match signatures, not written out."""
    same_site_requests: int = 0
    other_requests: int = 0
    robots_dropped: int = 0
    internal_dropped: int = 0
    """Requests the page made to a non-public address (dropped, never sent)."""
    html: str = ""
    text: str = ""
    title: str = ""
    globals: list[str] = field(default_factory=list)
    platforms: list[str] = field(default_factory=list)
    error: str | None = None

    site_cookies: list[str] = field(default_factory=list)
    """Cookies of the site's own domain (third-party widgets set their own)."""

    def observation(self) -> signatures.Observation:
        """The site's own reading: its cookies, and requests to its own hosts or to a
        vendor's sensor and challenge hosts (not a third-party widget's)."""
        site = registrable(urlsplit(self.url).hostname or "")
        requests = [
            u
            for u in self.requests
            if registrable(urlsplit(u).hostname or "") == site or signatures.vendor_host(u)
        ]
        return signatures.Observation(
            status=self.status,
            headers=self.headers,
            cookies=self.site_cookies,
            requests=requests,
            html=self.html,
            title=self.title,
            globals=self.globals,
            text=self.text,
        )


_GLOBALS_JS = "() => ({px: !!window._pxAppId, kp: !!window.KPSDK})"


class Loader:
    """One Chromium per thread (Playwright's sync API is not shared between threads)."""

    def __init__(self) -> None:
        self._local = threading.local()
        self._all: list[tuple[Playwright, Browser]] = []
        self._lock = threading.Lock()

    def _browser(self) -> Browser:
        browser: Browser | None = getattr(self._local, "browser", None)
        if browser is None:
            pw = sync_playwright().start()
            # SCRAPEPLANNER_CHROMIUM: a preinstalled Chromium (as for the visual tests)
            executable = os.environ.get("SCRAPEPLANNER_CHROMIUM") or None
            browser = pw.chromium.launch(executable_path=executable, chromium_sandbox=sandboxed())
            self._local.browser = browser
            with self._lock:
                self._all.append((pw, browser))
        return browser

    def close(self) -> None:
        """Best effort: a browser started by a worker thread that has ended can only be
        left to the process exit (Playwright's sync API is bound to its thread)."""
        for pw, browser in self._all:
            with contextlib.suppress(Exception):
                browser.close()
            with contextlib.suppress(Exception):
                pw.stop()

    def load(self, url: str, robots: net.Robots) -> BrowserLoad:
        out = BrowserLoad(url=url)
        site = registrable(urlsplit(url).hostname or "")
        context = self._browser().new_context(
            user_agent=net.USER_AGENT, locale="en-US", service_workers="block"
        )
        page = context.new_page()

        def route(r: Route) -> None:
            req = r.request
            host = urlsplit(req.url).hostname or ""
            if req.resource_type in SKIP_TYPES:
                r.abort()
                return
            if non_public_host(req.url) is not None:
                out.internal_dropped += 1
                r.abort()
                return
            if registrable(host) == site:
                if not robots.allowed(req.url):
                    out.robots_dropped += 1
                    r.abort()
                    return
                out.same_site_requests += 1
            else:
                out.other_requests += 1
            out.requests.append(req.url)
            r.continue_()

        page.route("**/*", route)
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            with contextlib.suppress(Error):
                page.wait_for_load_state("networkidle", timeout=SETTLE_MS)
            if response is not None:
                out.status = response.status
                out.headers = {k.lower(): v for k, v in response.all_headers().items()}
            out.final_url = page.url
            out.title = page.title()
            out.html = page.content()
            out.text = page.evaluate("() => document.body ? document.body.innerText : ''")
            cookies = context.cookies()
            out.cookies = sorted({c["name"] for c in cookies})
            out.site_cookies = sorted(
                {
                    c["name"]
                    for c in cookies
                    if registrable(str(c.get("domain", "")).lstrip(".")) == site
                }
            )
            out.globals = self._globals(page)
            out.platforms = signatures.platforms(out.globals, out.requests, site)
            out.ok = out.status is not None and out.status < 400
        except Error as exc:
            out.error = str(exc).splitlines()[0][:160]
        finally:
            with contextlib.suppress(Error):
                context.close()
        return out

    @staticmethod
    def _globals(page: Any) -> list[str]:
        found: list[str] = []
        hits = page.evaluate(_GLOBALS_JS)
        if hits.get("px"):
            found.append("_pxAppId")
        if hits.get("kp"):
            found.append("KPSDK")
        for name, expression in signatures.PLATFORM_GLOBALS:
            try:
                if page.evaluate(
                    f"() => {{ try {{ return !!({expression}); }} catch (e) {{ return false; }} }}"
                ):
                    found.append(name)
            except Error:
                continue
        return sorted(set(found))
