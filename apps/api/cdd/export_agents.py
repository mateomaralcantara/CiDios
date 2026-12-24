"""Genera docs/AGENTS.md a partir del registro y de las skills:  python -m cdd.export_agents"""
from .harness.council import discipline
from .harness.registry import AGENTS, OPERATIONAL, SPECIALIST_CODES
from .harness.skills import FOLDER, KINDS, load
from .paths import repo_root


def render() -> str:
    skills = load()
    out = ["# Los agentes de CIENCIA Y DIOS", "",
           "Generado con `python -m cdd.export_agents`. No editar a mano.", "",
           f"{len(AGENTS)} agentes: **{len(OPERATIONAL)} trabajan ya** (de ellos {len(SPECIALIST_CODES)} especialistas) y "
           f"{len(AGENTS) - len(OPERATIONAL)} están solo diseñados; el planificador nunca asigna un agente que no exista de verdad.", "",
           "Los especialistas comparten el mismo programa de lectura. Lo que cambia es su criterio: las skills que se añaden a sus instrucciones, "
           "los términos con que buscan y los catálogos que consultan. Las skills no contienen hechos: los hechos salen siempre de una obra, con cita literal.", "",
           "## Cómo trabaja el Consejo (investigación Profunda)", "",
           "1. **Ariadna** elige 5 especialistas: los que la pregunta nombra y, además, disciplinas afines.",
           "2. **Faro** formula 10 subpreguntas, dos por especialista, y busca con los términos de cada disciplina.",
           "3. Cada especialista lee sus obras por separado y propone hechos con cita literal.",
           "4. **Berea** y **Sello** comprueban cada cita y excluyen las obras retractadas.",
           "5. **Criba** objeta, **Logos** busca contradicciones y **Temis** mide los desequilibrios.",
           "6. **Nous** reúne las voces: qué aporta cada una, en qué coinciden y qué no se puede contestar.", "",
           "La investigación Rápida usa solo al especialista que dirige.", ""]
    family = None
    for a in AGENTS:
        if a.family != family:
            family = a.family
            out += [f"## {family}", "", "| # | Nombre | Oficio | Para qué está | Skills | Estado |", "|---|---|---|---|---|---|"]
        abilities = ", ".join(f"[{skills[s].name}](../apps/api/cdd/harness/skills/{s}.md)" for s in a.skills) or "programadas: " + (", ".join(a.allowed_tools) or "—")
        out.append(f"| {a.number} | **{a.nick}** | {a.name_es} (`{a.code}`) | {a.mission} | {abilities} | {'trabaja' if a.status == 'operational' else 'diseñado'} |")
        if a is AGENTS[-1] or AGENTS[AGENTS.index(a) + 1].family != family:
            out.append("")
    out += ["## Skills", "", f"{len(skills)} archivos en `apps/api/cdd/harness/skills`. Editar uno cambia cómo trabaja el agente.", "", "| Skill | Clase | Catálogos |", "|---|---|---|"]
    out += [f"| {s.name} (`{s.code}`) | {KINDS[s.kind]} | {', '.join(s.sources) or '—'} |" for s in skills.values()]
    out += ["", "### Añadir un especialista", "",
            f"1. Crea `{FOLDER.name}/mi-disciplina.md` copiando una de clase «disciplina».",
            "2. Añade su fila a `SPECIALISTS` en `apps/api/cdd/harness/registry.py`, con un número y un nombre libres.",
            "3. Ejecuta `python -m cdd.seed` y `python -m cdd.export_agents`.", ""]
    assert all(discipline(c) for c in SPECIALIST_CODES)
    return "\n".join(out)


if __name__ == "__main__":
    (repo_root() / "docs" / "AGENTS.md").write_text(render(), encoding="utf-8")
    print("→ docs/AGENTS.md")
