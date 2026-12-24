"""Quién se sienta en la mesa: elige los especialistas según la pregunta."""
from __future__ import annotations

from .registry import AREA_SPECIALIST, BY_CODE, DEFAULT_SPECIALIST, SPECIALIST_CODES
from .skills import Skill, load

# Si la pregunta no nombra ninguna disciplina, la miran las que tratan de lo humano en general
GENERAL = [DEFAULT_SPECIALIST, "historian", "psychologist", "comparative_theologian", "philosopher_of_science"]


def discipline(code: str) -> Skill:
    return load()[BY_CODE[code].skills[0]]


def scores(folded: str, topic: str | None) -> dict[str, float]:
    """Términos de cada disciplina presentes en la pregunta (sin tildes y entre espacios). El área identificada desempata."""
    out = {code: float(sum(f" {k}" in folded for k in discipline(code).keywords)) for code in SPECIALIST_CODES}
    if topic in AREA_SPECIALIST:
        out[AREA_SPECIALIST[topic]] += 0.5
    return out


def convene(folded: str, topic: str | None, available: set[str], size: int) -> list[str]:
    """Primero quien dirige, luego las demás disciplinas que la pregunta nombra y, si sobran sillas, las afines a ellas."""
    points = scores(folded, topic)
    order = {c: i for i, c in enumerate(SPECIALIST_CODES)}
    named = sorted((c for c in points if points[c] > 0), key=lambda c: (-points[c], c == "historian", order[c])) or GENERAL
    seats = [c for c in named if c in available][:max(1, size - 1)]      # siempre queda una silla para una mirada que no se pidió
    if not seats:        # las disciplinas nombradas están apagadas: responden sus afines
        seats = [c for c in dict.fromkeys([*(a for n in named for a in discipline(n).allies), *GENERAL]) if c in available][:1]
    for rank in range(len(SPECIALIST_CODES)):
        for c in seats[:]:
            allies = discipline(c).allies
            if rank < len(allies) and allies[rank] in available and allies[rank] not in seats and len(seats) < size:
                seats.append(allies[rank])
        if len(seats) >= size:
            break
    return seats[:size]


def sources(codes: list[str]) -> list[str]:
    return list(dict.fromkeys(s for c in codes for s in discipline(c).sources))


def vocabulary(codes: list[str]) -> str:
    """Pista para el bibliotecario: cómo nombra la literatura académica lo que pregunta cada disciplina."""
    return "\n".join(f"- {discipline(c).name}: {', '.join(discipline(c).vocabulary)}" for c in codes)
