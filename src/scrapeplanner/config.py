"""Defaults that define how polite the tool is. See docs/decisions.md (D-006)."""

from __future__ import annotations

from typing import Final

from scrapeplanner import __version__

PROJECT_URL: Final = "https://github.com/siddharthkumarx/scrapeplanner"
UA_TOKEN: Final = "scrapeplanner"
USER_AGENT: Final = f"{UA_TOKEN}/{__version__} (+{PROJECT_URL})"

MAX_REQUESTS: Final = 10
"""Default request budget per site per run (every redirect hop counts)."""
MAX_REQUESTS_CAP: Final = 50
"""Hard ceiling for ``--max-requests``."""
DELAY_SECONDS: Final = 1.0
"""Minimum gap between two requests to the same site."""
MAX_CRAWL_DELAY: Final = 30.0
"""A robots.txt crawl-delay above this stops the run instead of waiting."""
TIMEOUT_SECONDS: Final = 15.0
"""Per socket operation (connect, each read)."""
REQUEST_DEADLINE_FACTOR: Final = 4
"""A request is cut off after this many timeouts of wall-clock time, however the server
drips its bytes (a byte every few seconds never trips a per-read timeout)."""
RUN_TRANSFER_SECONDS: Final = 180.0
"""Wall-clock time all requests of one run may spend on the network (the polite waits
between them are not counted); once spent, the run sends no further request."""
MAX_BODY_BYTES: Final = 5_000_000
MAX_REDIRECTS: Final = 5
DEFAULT_ITEMS: Final = 1000
"""Default N for the request estimate."""
MAX_SECONDS_OPTION: Final = 3600.0
"""Upper end of ``--delay`` and ``--timeout``: above an hour it is a typing mistake."""
CONNECT_FAILED: Final = "could not connect"
"""How a run that reached no host at all names its stop (``stopped.detail``)."""
