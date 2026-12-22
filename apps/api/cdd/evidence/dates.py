"""Comprobación de fechas: el año que propone un modelo debe poder leerse en el fragmento que cita.

Igual que las citas se verifican palabra por palabra, una fecha solo se acepta si el texto la contiene (año, década,
siglo, milenio o «hace N millones de años»). Si no, la afirmación se conserva pero sin fecha: no se inventan dataciones.
"""
from __future__ import annotations

import contextlib
import re
import unicodedata

MIN_YEAR, MAX_YEAR = -20_000_000_000, 2100

_ORD_EN = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth",
           "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth", "nineteenth", "twentieth", "twenty-first"]
_ROMAN = {r: i + 1 for i, r in enumerate(["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv",
                                          "xvi", "xvii", "xviii", "xix", "xx", "xxi"])}
_BC = re.compile(r"\b(bce|bc|b\.\s?c\.(\s?e\.)?|a\.\s?c\.|a\.\s?e\.\s?c\.|antes de cristo|before christ|before the common era)")
_NUM = r"\d{1,3}(?:[ ,.]\d{3})+|\d+(?:[.,]\d+)?"
_UNITS = [(r"billion|thousand million|mil millones(?: de)?|gyr|gya|ga|byr", 1e9), (r"million|millones(?: de)?|myr|mya|ma", 1e6),
          (r"thousand|kyr|kya|ka|mil", 1e3), (r"years? ago|years? before present|yr bp|cal bp|bp|years? old", 1.0)]
_AGO = [(re.compile(rf"({_NUM})(?:\s*(?:±|\+/-)\s*[\d.,]+)?(?:\s*(?:-|–|—|to|and|a|y)\s*({_NUM}))?[\s-]*(?:{u})\b"), k) for u, k in _UNITS]


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower().replace("\u00a0", " ").replace("\u202f", " "))
    return "".join(c for c in t if not unicodedata.combining(c))


def _numbers(raw: str) -> list[float]:
    """Un número puede llevar coma o punto como separador de miles o como decimal: se admiten ambas lecturas."""
    out = []
    if re.fullmatch(r"\d{1,3}(?:[ ,.]\d{3})+", raw):
        out.append(float(re.sub(r"[ ,.]", "", raw)))
    with contextlib.suppress(ValueError):
        out.append(float(raw.replace(",", ".")))
    return out


def intervals(text: str) -> list[tuple[float, float]]:
    """Intervalos de años (negativo = a. e. c.) que se pueden leer en el texto."""
    t = _fold(text)
    out: list[tuple[float, float]] = []
    bc = bool(_BC.search(t))

    def add(lo: float, hi: float) -> None:
        out.append((lo, hi))
        if bc:
            out.append((-hi, -lo))

    for m in re.finditer(r"(?<![\d.,])(\d{3,4})(s\b)?(?![\d]|[.,]\d)", t):
        y = int(m.group(1))
        decade = m.group(2) or re.search(r"(decada de(?: los)?|anos)\s*$", t[max(0, m.start() - 16):m.start()])
        add(y, y + 9 if decade and y % 10 == 0 else y)
    for m in re.finditer(r"(?<!\d)(\d{4})\s*[-–/]\s*(\d{2})(?!\d)", t):            # 1914-18
        y = int(m.group(1))
        add(y, y // 100 * 100 + int(m.group(2)))
    for m in re.finditer(r"\b(?:ad|ce|a\.d\.)\s*(\d{1,3})\b|\b(\d{1,3})\s*(?:ad|ce|bce|bc|c\.\s?e\.|b\.\s?c\.|a\.\s?c\.|d\.\s?c\.|e\.\s?c\.|a\.\s?e\.\s?c\.)", t):
        add(*(2 * [int(m.group(1) or m.group(2))]))
    if re.search(r"centur|siglo|\bs\.\s?[ivx]+\b", t):
        ords = [int(x) for x in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)\b", t)]
        ords += [i + 1 for i, w in enumerate(_ORD_EN) if re.search(rf"\b{w}\b", t)]
        if re.search(r"siglo|\bs\.\s?[ivx]+\b", t):
            ords += [_ROMAN[w] for w in re.findall(r"\b[ivx]+\b", t) if w in _ROMAN]
        for n in ords:
            add((n - 1) * 100, n * 100)
    if re.search(r"millenni|milenio", t):
        ords = [int(x) for x in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)\b", t)]
        ords += [i + 1 for i, w in enumerate(_ORD_EN[:12]) if re.search(rf"\b{w}\b", t)]
        for n in ords:
            add((n - 1) * 1000, n * 1000)
    for rx, scale in _AGO:
        for m in rx.finditer(t):
            for raw in m.groups():
                for v in _numbers(raw) if raw else []:
                    ago = v * scale
                    tol = max(ago * 0.03, 80)
                    out.append((-(ago + tol), -(ago - tol) + 2030))
    if "after the big bang" in t or "despues del big bang" in t or "tras el big bang" in t:
        out.append((-14_000_000_000, -13_000_000_000))
    return out


def readable(year: int, text: str) -> bool:
    return any(lo - 1 <= year <= hi + 1 for lo, hi in intervals(text))


def grounded_range(start: int | None, end: int | None, text: str) -> tuple[int | None, int | None]:
    """Devuelve el intervalo que el texto respalda: completo, solo el inicio, o (None, None)."""
    if start is None or not MIN_YEAR <= start <= MAX_YEAR or not readable(start, text):
        return None, None
    if end is None or not start <= end <= MAX_YEAR or not readable(end, text):
        return start, start if end is not None else None
    return start, end
