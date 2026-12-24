"""Descarga segura y educada: solo direcciones públicas, con tope de tamaño y comprobando cada redirección."""
from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import getproxies

import httpx

from .. import net

MAX_BYTES = 12_000_000
MAX_REDIRECTS = 5
_TRACKING = re.compile(r"^(utm_\w+|fbclid|gclid|mc_[ce]id|ref|sessionid|phpsessid)$", re.I)


class Refused(Exception):
    """La página no se puede o no se debe leer. No tiene sentido repetir."""


class Later(Exception):
    """Fallo pasajero. ``wait``: segundos que pide esperar el sitio."""

    def __init__(self, message: str, wait: float | None = None):
        super().__init__(message)
        self.wait = wait


@dataclass
class Page:
    url: str                # dirección final
    status: int
    kind: str               # tipo de contenido, sin parámetros
    charset: str | None
    headers: httpx.Headers
    body: bytes

    def text(self) -> str:
        found = self.charset
        if not found:
            m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", self.body[:4096], re.I)
            found = m[1].decode("ascii", "ignore") if m else "utf-8"
        try:
            return self.body.decode(found, "replace")
        except LookupError:
            return self.body.decode("utf-8", "replace")


def canonical(url: str, base: str | None = None) -> str | None:
    """Una sola forma para cada dirección: sin ancla, sin rastreadores y con los parámetros ordenados."""
    try:
        p = urlsplit(urljoin(base, url.strip()) if base else url.strip())
        port = p.port
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password or len(url) > 2000:
        return None
    try:
        host = p.hostname.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return None
    if ":" in host:
        host = f"[{host}]"
    netloc = host if port in (None, 80 if p.scheme == "http" else 443) else f"{host}:{port}"
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not _TRACKING.match(k)))
    return urlunsplit((p.scheme, netloc, quote(unquote(p.path or "/"), safe="/:@!$&'()*+,;=~-._"), query, ""))


def host_of(url: str) -> str:
    return urlsplit(url).netloc


def _proxied() -> bool:
    return bool({"http", "https", "all"} & set(getproxies()))


def assert_public(url: str) -> None:
    """Nunca se piden direcciones de la red interna: un enlace o una redirección podrían apuntar a ella."""
    p = urlsplit(url)
    host = p.hostname or ""
    if p.scheme not in ("http", "https") or p.port not in (None, 80, 443):
        raise Refused("Dirección no admitida")
    if host == "localhost" or host.endswith((".local", ".localhost", ".internal")):
        raise Refused("Es una dirección interna")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        if net.TRANSPORT is not None:
            return
        try:
            addresses = [ipaddress.ip_address(x[4][0].split("%")[0]) for x in socket.getaddrinfo(host, p.port or 443, type=socket.SOCK_STREAM)]
        except OSError as e:
            if _proxied():        # quien resuelve el nombre es el proxy
                return
            raise Later(f"No se encuentra el sitio {host}") from e
    if not all(_global(a) for a in addresses):
        raise Refused("Es una dirección interna")


def _global(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    mapped = getattr(address, "ipv4_mapped", None)
    return (mapped or address).is_global and not address.is_multicast


def _peer_is_public(r: httpx.Response) -> bool:
    """El nombre pudo cambiar de dirección entre la comprobación y la conexión: se mira a quién se conectó de verdad."""
    stream = r.extensions.get("network_stream")
    peer = stream.get_extra_info("server_addr") if stream and not _proxied() else None
    return not peer or _global(ipaddress.ip_address(peer[0].split("%")[0]))


def get(url: str, allowed: Callable[[str], None] | None = None, *, max_bytes: int = MAX_BYTES) -> Page:
    """``allowed`` se consulta antes de cada salto (robots.txt y ámbito de la tarea) y lanza Refused si no procede."""
    with net.http_client(timeout=30, headers={"Accept": "text/html,application/xhtml+xml,application/pdf,text/plain;q=0.9,*/*;q=0.1", "Accept-Language": "es,en;q=0.7"}) as client:
        client.follow_redirects = False
        for _ in range(MAX_REDIRECTS + 1):
            assert_public(url)
            if allowed:
                allowed(url)
            try:
                with client.stream("GET", url) as r:
                    if not _peer_is_public(r):
                        raise Refused("Es una dirección interna")
                    if r.is_redirect:
                        target = canonical(r.headers.get("location", ""), url)
                        if not target:
                            raise Refused("Redirección no válida")
                        url = target
                        continue
                    if r.status_code in (429, 503):
                        wait = r.headers.get("retry-after", "")
                        raise Later("El sitio pide esperar", float(wait) if wait.isdigit() else None)
                    if r.status_code >= 500 or r.status_code == 408:
                        raise Later(f"El sitio falla ({r.status_code})")
                    if r.status_code in (401, 402, 403, 407, 451):
                        raise Refused(f"El sitio no permite leer esta página ({r.status_code})")
                    if r.status_code >= 400:
                        raise Refused(f"La página no existe ({r.status_code})")
                    body = bytearray()
                    for part in r.iter_bytes():
                        body += part
                        if len(body) > max_bytes:
                            raise Refused(f"Pesa más de {max_bytes // 1_000_000} MB")
                    return Page(url, r.status_code, r.headers.get("content-type", "").split(";")[0].strip().lower(), r.charset_encoding, r.headers, bytes(body))
            except (httpx.HTTPError, httpx.InvalidURL) as e:
                raise Later(f"No responde ({type(e).__name__})") from e
    raise Refused("Demasiadas redirecciones")
