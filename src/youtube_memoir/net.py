"""The single place outbound HTTP clients are created, so tests can inject a mock transport."""

from __future__ import annotations

import httpx

_transport: httpx.BaseTransport | None = None
USER_AGENT = "YouTubeMemoir/0.1 (personal archive; local application)"


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Route every outbound request through ``transport`` (tests); None restores the network."""
    global _transport
    _transport = transport


# Downloads share one client across up to 32 threads; httpx keeps only 20 connections alive by
# default, so threads beyond that reconnect (new TLS handshake) for every request.
LIMITS = httpx.Limits(max_connections=64, max_keepalive_connections=64)


# Downloads use a shorter timeout: it limits silence between data chunks, not a whole transfer, and
# a live check saw single image requests stall for 18 s while the rest took 0.2 s. A stalled request
# is retried rather than holding a worker.
DOWNLOAD_TIMEOUT = 10.0


def client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(transport=_transport, timeout=timeout, follow_redirects=True,
                        headers={"User-Agent": USER_AGENT}, limits=LIMITS)
