"""The single place outbound HTTP clients are created, so tests can inject a mock transport."""

from __future__ import annotations

import httpx

_transport: httpx.BaseTransport | None = None
USER_AGENT = "YouTubeMemoir/0.1 (personal archive; local application)"


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Route every outbound request through ``transport`` (tests); None restores the network."""
    global _transport
    _transport = transport


def client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(transport=_transport, timeout=timeout, follow_redirects=True,
                        headers={"User-Agent": USER_AGENT})
