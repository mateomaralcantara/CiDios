"""Localiza una cita en su fuente. Lo que se guarda es SIEMPRE el texto de la fuente, nunca el que escribió el modelo.

Los modelos locales cambian a veces comillas, guiones o mayúsculas al copiar. Si las palabras son las mismas y en el mismo
orden, la cita existe: se recorta del original. Si cambia una sola palabra, no se acepta.
"""
from __future__ import annotations

import re
import unicodedata

MIN_WORDS = 4
_WORD = re.compile(r"\w+")


def _words(text: str) -> list[tuple[str, int, int]]:
    out = []
    for m in _WORD.finditer(text):
        folded = unicodedata.normalize("NFKC", m.group()).casefold()
        out.append((folded, m.start(), m.end()))
    return out


def locate(quote: str, source: str) -> str | None:
    """El tramo literal de la fuente que corresponde a la cita, o None si no está."""
    quote, source = re.sub(r"\s+", " ", quote).strip(), re.sub(r"\s+", " ", source).strip()
    if len(quote.split()) < MIN_WORDS:
        return None
    if quote in source:
        return quote
    q, s = [w for w, *_ in _words(quote)], _words(source)
    if len(q) < MIN_WORDS:
        return None
    for i in range(len(s) - len(q) + 1):
        if s[i][0] == q[0] and [w for w, *_ in s[i:i + len(q)]] == q:
            return source[s[i][1]:s[i + len(q) - 1][2]]
    return None
