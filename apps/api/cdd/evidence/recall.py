"""Memoria entre investigaciones: hechos ya comprobados en investigaciones anteriores del mismo autor que sirven para la pregunta nueva.

Es deliberadamente exigente: es preferible olvidar un hecho útil que mezclar en la respuesta algo de otro asunto.
"""
from __future__ import annotations

import re
from typing import Any

from psycopg import Connection

from ..library.embeddings import _norm

STEM = 5             # «Mesías» y «mesiánica» comparten raíz
MIN_COVERAGE = 0.3        # parte de los términos de la pregunta que debe tratar el hecho
SAME_QUESTION = 0.8       # la misma pregunta: vale todo lo que se halló para responderla
SIMILAR_QUESTION = 0.6    # preguntas parecidas: basta con que el hecho comparta un término
_FILLER = set(_norm(     # palabras enteras: «cuánta» no debe borrar «cuántica»
    "presenta presentame muestra muestrame explica explicame investiga investigacion dame dime haz quiero deseo necesito analiza orden "
    "cronologico cronologia linea tiempo temporal desde hasta antes despues durante entre incluye incluyendo sobre acerca historia historico "
    "dijo dice dicen decir sabe sabemos existe existen hay ha han sido ser esta estan era cuando cuanto cuanta cuantos cuantas donde cual cuales "
    "quien quienes porque segun todo toda todos todas cada muy mas mejor hoy actual actualmente nos me mi tu relacion tener tiene tienen tenido "
    "hace hacer pregunta respuesta datos dato exacto detalle detalles completo completa presente historicos historica cronologica cronologicamente "
    "lineas tiempos what when where which who how why does did about history"))


def terms(text: str) -> set[str]:
    text = re.sub(r"ciencia y dios", " ", text, flags=re.IGNORECASE)      # el nombre del programa no es parte de la pregunta
    return {w[:STEM] for w in _norm(text) if len(w) >= 3 and w not in _FILLER}


def relevance(question: set[str], claim: set[str], earlier_question: set[str]) -> float:
    """0 si el hecho no trata de la pregunta."""
    if not question:
        return 0.0
    shared = len(question & claim)
    coverage = shared / len(question)
    alike = len(question & earlier_question) / len(question | earlier_question)
    if alike >= SAME_QUESTION or (alike >= SIMILAR_QUESTION and shared) or (coverage >= MIN_COVERAGE and shared >= min(2, len(question))):
        return coverage + alike
    return 0.0


def recall(conn: Connection, *, owner_id: str, run_id: str, question: str, limit: int) -> list[str]:
    wanted = terms(question)
    if not wanted:
        return []
    rows: list[dict[str, Any]] = conn.execute(
        """select c.id, c.statement, c.generated_by->>'title' as title, i.prompt from public.claims c
           join public.harness_runs r on r.id = c.run_id join public.investigations i on i.id = r.investigation_id
           where c.origin = 'llm_extracted' and c.created_by = %s and i.owner_id = %s and r.id <> %s
             and r.state in ('READY','PUBLISHED') and c.review_status <> 'rejected'
           order by c.created_at desc""", (owner_id, owner_id, run_id)).fetchall()
    scored = [(relevance(wanted, terms(f"{r['title'] or ''} {r['statement']}"), terms(r["prompt"])), str(r["id"])) for r in rows]
    return [cid for score, cid in sorted((x for x in scored if x[0] > 0), key=lambda x: -x[0])[:limit]]


def origins(conn: Connection, claim_ids: list[str], run_id: str) -> dict[str, Any]:
    """Cuántos hechos del resultado vienen de investigaciones anteriores y de cuáles (solo identificadores: las preguntas son privadas)."""
    rows = conn.execute("""select run_id, count(*) as n from public.claims where id = any(%s::uuid[]) and origin = 'llm_extracted'
                             and run_id is not null and run_id <> %s group by run_id order by n desc""", (claim_ids, run_id)).fetchall()
    return {"claims": sum(r["n"] for r in rows), "runs": [str(r["run_id"]) for r in rows]}
