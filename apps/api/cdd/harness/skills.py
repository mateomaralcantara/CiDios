"""Skills de los agentes: archivos Markdown editables en ``cdd/harness/skills``.

Cada archivo lleva una cabecera (nombre, clase y, en las disciplinas, vocabulario, catálogos y disciplinas afines) y las reglas que se
añaden a las instrucciones del agente. Editar un archivo cambia de verdad cómo investiga; no hace falta tocar el código.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).with_name("skills")
KINDS = {"disciplina": "Disciplina", "metodo": "Método", "control": "Control"}


@dataclass(frozen=True)
class Skill:
    code: str
    name: str
    kind: str
    rules: tuple[str, ...]
    keywords: tuple[str, ...] = ()       # comienzo de palabra, sin tildes; con espacio final, palabra exacta
    vocabulary: tuple[str, ...] = ()     # cómo lo nombra la literatura académica (en inglés)
    sources: tuple[str, ...] = ()
    allies: tuple[str, ...] = ()         # especialistas que conviene sentar en la misma mesa

    def text(self) -> str:
        return f"## {self.name}\n" + "\n".join(f"- {r}" for r in self.rules)


def parse(code: str, raw: str) -> Skill:
    m = re.match(r"---\n(.*?)\n---\n(.*)", raw.replace("\r\n", "\n"), re.S)
    if not m:
        raise ValueError(f"La skill {code} no tiene cabecera")
    head = dict(line.split(":", 1) for line in m[1].split("\n") if ":" in line)

    def items(key: str) -> tuple[str, ...]:
        return tuple(x.strip() for x in head.get(key, "").split(",") if x.strip())
    # Las reglas pueden ocupar varias líneas
    rules = tuple(re.sub(r"\s+", " ", r).strip() for r in re.split(r"^- ", m[2], flags=re.M) if r.strip())
    skill = Skill(code, head.get("name", "").strip(), head.get("kind", "").strip(), rules,
                  tuple(x.lstrip() for x in head.get("keywords", "").split(",") if x.strip()), items("vocabulary"), items("sources"), items("with"))
    if not skill.name or skill.kind not in KINDS or not rules:
        raise ValueError(f"La skill {code} necesita nombre, clase ({', '.join(KINDS)}) y al menos una regla")
    return skill


@lru_cache
def load() -> dict[str, Skill]:
    return {f.stem: parse(f.stem, f.read_text(encoding="utf-8")) for f in sorted(FOLDER.glob("*.md"))}


def rules_for(codes: tuple[str, ...]) -> str:
    skills = load()
    return "\n\nTus skills (criterio profesional; nunca sustituyen a las reglas obligatorias ni autorizan a usar conocimiento externo):\n" + \
        "\n".join(skills[c].text() for c in codes) if codes else ""
