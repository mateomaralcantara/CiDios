"""Comprueba que las cifras de un texto en español figuran en su fuente, aunque esta use otro idioma u otra unidad.

«13.800 millones de años» coincide con «13.8 billion years»; «6.000 años» NO coincide con «4004 BC» (sería un cálculo).
"""
from __future__ import annotations

import re

_NUM = r"\d+(?:[.,]\d+)*(?:[ \u00a0\u202f]\d{3}(?!\d))*"
_UNIT = (r"(?P<g>(?:mil|miles de|thousand)\s+(?:millones|million)|billions?|gyr|gya|ga)|(?P<m>millones|mill[oó]n|millions?|myr|mya|ma)"
         r"|(?P<k>mil(?:es)?|thousands?|kyr|kya|ka)")
_FIGURE = re.compile(rf"(?<![\w])(?P<n>{_NUM})(?=(?:\s*(?:±|\+/-|-|–|—|to|and|a|y|o|or)\s*{_NUM})*[\s-]*(?:(?:{_UNIT})\b)?)", re.I)
_FACTOR = {"g": 1e9, "m": 1e6, "k": 1e3}


def _readings(raw: str) -> set[float]:
    """«13.800» es 13800 en español y 13,8 en inglés: se consideran las dos lecturas."""
    t = re.sub(r"[ \u00a0\u202f]", "", raw)
    out = set()
    if re.fullmatch(r"\d+|\d{1,3}(?:[.,]\d{3})+", t):
        out.add(float(re.sub(r"[.,]", "", t)))
    head, sep, tail = t.replace(",", ".").rpartition(".")
    if sep:
        out.add(float(f"{head.replace('.', '')}.{tail}"))
    return out


def _figures(text: str) -> list[tuple[set[float], float]]:
    out = []
    for m in _FIGURE.finditer(text):
        factor = next((_FACTOR[k] for k in _FACTOR if m.group(k)), 1.0)
        out.append((_readings(m.group("n")), factor))
    return out


def figures_in(text: str, source: str, extra: set[float] | None = None) -> bool:
    """¿Está cada cifra de «text» en la fuente? «extra»: valores ya comprobados (años de las afirmaciones)."""
    known = set(extra or set())
    for values, factor in _figures(source):
        known |= values | {v * factor for v in values}
    return all(any(abs(v * factor - k) <= 1e-6 * max(abs(k), 1) for v in values for k in known) for values, factor in _figures(text))
