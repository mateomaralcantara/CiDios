"""robots.txt según la RFC 9309: grupos, comodines y la regla más específica."""
from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, field
from urllib.parse import quote, unquote

AGENT = "cienciaydios"
MAX_DELAY = 60.0


@dataclass
class Rules:
    rules: list[tuple[bool, str]] = field(default_factory=list)       # (permitido, patrón)
    delay: float | None = None
    sitemaps: list[str] = field(default_factory=list)

    def allows(self, path: str) -> bool:
        best = (-1, True)
        for allowed, pattern in self.rules:
            if _matches(pattern, path) and (len(pattern), allowed) > best:      # a igual longitud, gana permitir
                best = (len(pattern), allowed)
        return best[1]


def _matches(pattern: str, path: str) -> bool:
    end = pattern.endswith("$")
    pieces = pattern.rstrip("$").split("*") if end else pattern.split("*")
    if not path.startswith(pieces[0]):
        return False
    if len(pieces) == 1:
        return not end or path == pieces[0]
    at = len(pieces[0])
    for piece in pieces[1:-1]:      # búsqueda lineal: un patrón hostil no puede disparar el coste como lo haría una regex
        at = path.find(piece, at)
        if at < 0:
            return False
        at += len(piece)
    last = pieces[-1]
    return len(path) - len(last) >= at and path.endswith(last) if end else path.find(last, at) >= 0


def parse(text: str) -> Rules:
    groups: dict[str, Rules] = {}
    sitemaps: list[str] = []
    current: list[str] = []
    open_group = False
    for raw in text[:500_000].splitlines():
        m = re.match(r"\s*([A-Za-z-]+)\s*:\s*(.*?)\s*(?:#.*)?$", raw)
        if not m:
            continue
        key, value = m[1].lower(), m[2]
        if key == "sitemap":
            sitemaps.append(value)
        elif key == "user-agent":
            current = [*current, value.lower()] if open_group else [value.lower()]
            open_group = True
            groups.setdefault(value.lower(), Rules())
        elif key in ("allow", "disallow", "crawl-delay"):
            open_group = False
            for agent in current:
                if key == "crawl-delay":
                    with contextlib.suppress(ValueError):
                        groups[agent].delay = min(MAX_DELAY, max(0.0, float(value)))
                elif value:
                    groups[agent].rules.append((key == "allow", quote(unquote(value), safe="/:@!$&'()*+,;=~-._?%")))
    mine = next((groups[a] for a in groups if a != "*" and a in AGENT), None) or groups.get("*") or Rules()
    return Rules(mine.rules, mine.delay, sitemaps)
