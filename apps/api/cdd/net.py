"""Fábrica de clientes HTTP. Las pruebas sustituyen TRANSPORT por un httpx.MockTransport."""
from __future__ import annotations

import time
from typing import Any

import httpx

from .config import get_settings

TRANSPORT: httpx.BaseTransport | None = None


def http_client(timeout: float | None = None, headers: dict[str, str] | None = None, *, trust_env: bool = True) -> httpx.Client:
    s = get_settings()
    h = {"User-Agent": s.contact_agent + (f" mailto:{s.contact_email}" if s.contact_email else "")}
    h.update(headers or {})
    return httpx.Client(timeout=timeout or s.connector_timeout_s, headers=h, transport=TRANSPORT, follow_redirects=True, trust_env=trust_env)


def patient_get(client: httpx.Client, url: str, params: dict[str, Any]) -> httpx.Response:
    """Si el sitio pide esperar unos segundos, se le hace caso y se repite una sola vez."""
    r = client.get(url, params=params)
    wait = r.headers.get("retry-after", "")
    if r.status_code == 429 and wait.isdigit() and int(wait) <= 5:
        time.sleep(int(wait) + 0.5)
        r = client.get(url, params=params)
    return r
