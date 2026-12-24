"""Familia II — Bibliotecario universal (#7): Evidence Acquisition Engine."""
from __future__ import annotations

import re
from typing import Any

from ...config import get_settings
from ...connectors.registry import CONNECTORS
from ...evidence.recall import recall
from ...evidence.service import claims_for_chunks
from ...library.embeddings import _norm
from ...library.search import search
from ...providers import llm
from ..context import AgentContext
from .discovery import PLANNER_TOKENS

MIN_TERM_COVERAGE = 0.5      # fracción de términos significativos de la consulta presentes en el fragmento
MIN_SEMANTIC = 0.35          # similitud semántica que basta por sí sola


def term_coverage(query: str, text: str) -> float:
    """Proporción de términos significativos (≥4 letras) de la consulta que aparecen en el texto (por raíz de 5 letras)."""
    terms = {w for w in _norm(query) if len(w) >= 4}
    if not terms:
        return 0.0
    stems = {w[:5] for w in _norm(text)}
    return sum(1 for t in terms if t[:5] in stems) / len(terms)


def claims_in_topic(conn, claim_ids: list[str], topic: str) -> list[str]:
    if not claim_ids:
        return []
    rows = conn.execute("""select c.id from public.claims c join public.topics t on t.id = c.topic_id
                           where c.id = any(%s::uuid[]) and t.slug = %s""", (claim_ids, topic)).fetchall()
    return [str(r["id"]) for r in rows]


ENGLISH_SCHEMA = {"type": "OBJECT", "properties": {"queries_en": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["queries_en"]}
ENGLISH_RULES = ("Traduces al inglés lo que se quiere buscar en una biblioteca. Devuelve de 2 a 3 consultas en inglés de 1 a 4 palabras clave, "
                 "cada una sobre un aspecto de la pregunta, con los nombres propios y los términos tal como aparecen en textos ingleses "
                 "(por ejemplo, Justino → Justin, resurrección → resurrection). No respondas a la pregunta.")


def english_queries(ctx: AgentContext) -> tuple[list[str], list[dict]]:
    """La biblioteca se busca por palabras: sin traducirla, una pregunta en español no encuentra los textos en inglés.

    Solo se consulta al modelo si el dueño tiene a la vista algún documento en inglés."""
    question = ctx.task_input.get("question")
    deep, engine = bool(ctx.task_input.get("deep")), ctx.task_input.get("engine")
    if not question or ctx.task_input.get("language") == "en":
        return [], []
    with ctx.as_owner() as conn:
        if not conn.execute("select 1 from public.documents where lower(language) like 'en%%' limit 1").fetchone():
            return [], []
    if not llm.configured(deep, engine):
        ctx.log("Hay textos en inglés en la biblioteca, pero sin modelo de IA solo se buscan las palabras de la pregunta", level="warning")
        return [], []
    ctx.tool("llm.generate")
    usage: list[dict] = []
    errors: list[str] = []
    for client in llm.clients(deep, errors.append, engine):
        try:
            res = client.generate_json(ENGLISH_RULES, f"Pregunta: {question}", ENGLISH_SCHEMA, max_output_tokens=PLANNER_TOKENS)
        except llm.LLMError as e:
            errors.append(str(e))
            usage += [e.usage] if e.usage else []
            continue
        except Exception as e:  # noqa: BLE001 — es una ayuda: nunca debe tumbar la investigación
            errors.append(type(e).__name__)
            continue
        usage.append(res.usage())
        data = res.data if isinstance(res.data, dict) else {}
        qs = [q for x in data.get("queries_en") or [] if (q := re.sub(r"\s+", " ", str(x)).strip()[:120])]
        if qs:
            qs = list(dict.fromkeys(qs))[:3]
            ctx.log(f"Se busca también en inglés: {'; '.join(qs)}")
            return qs, usage
        errors.append("el modelo no propuso consultas")
    ctx.log(f"No se pudo traducir la pregunta al inglés ({'; '.join(errors) or 'sin modelo disponible'})", level="warning")
    return [], usage


def universal_librarian(ctx: AgentContext) -> dict[str, Any]:
    hits: dict[str, dict[str, Any]] = {}
    skipped_injection = irrelevant = 0
    per_query = []
    queries_en, usage = english_queries(ctx)
    with ctx.as_owner() as conn:   # RLS del dueño: nunca recupera documentos privados de terceros
        for q in [*ctx.task_input["queries"], *queries_en]:
            ctx.tool("library.search")
            res = search(conn, q, k=4, mode="hybrid")
            kept = 0
            for r in res:
                if r["injection_risk"]:
                    skipped_injection += 1
                    continue
                if r["score"] <= 0:
                    continue
                cov = term_coverage(q, f"{r['locator']} {r['content']}")
                if cov < MIN_TERM_COVERAGE and r["semantic_score"] < MIN_SEMANTIC:
                    irrelevant += 1          # coincidencia débil: no se usa como evidencia
                    continue
                kept += 1
                prev = hits.get(r["chunk_id"])
                if prev is None or r["score"] > prev["score"]:
                    hits[r["chunk_id"]] = {"chunk_id": r["chunk_id"], "document_id": r["document_id"],
                                           "document_title": r["document_title"], "locator": r["locator"],
                                           "score": round(float(r["score"]), 5), "query": q}
            per_query.append({"query": q, "hits": kept})
        ctx.tool("evidence.read")
        claim_ids = claims_for_chunks(conn, list(hits))
        topic = ctx.task_input.get("topic")
        off_topic = 0
        if topic:  # solo afirmaciones del área que se está investigando
            in_topic = claims_in_topic(conn, claim_ids, topic)
            off_topic = len(claim_ids) - len(in_topic)
            claim_ids = in_topic
        remembered = []
        if ctx.task_input.get("question"):
            remembered = recall(conn, owner_id=ctx.owner_id, run_id=ctx.run_id, question=ctx.task_input["question"],
                                limit=ctx.task_input.get("recall_limit", 12))
            claim_ids += [c for c in remembered if c not in claim_ids]
    if remembered:
        ctx.log(f"Memoria: {len(remembered)} hechos de tus investigaciones anteriores tratan de esta pregunta")
    reports = []
    s = get_settings()
    if s.connectors_enabled and ctx.task_input.get("topic"):
        ctx.tool("connectors.query")
        for name in s.connectors_enabled:
            cls = CONNECTORS.get(name)
            if cls:
                rep = cls().search(ctx.task_input["queries"][0], limit=3).as_dict()
                reports.append(rep)
                if not rep["ok"]:
                    ctx.log(f"Conector {name} no disponible: {rep['error']}", level="warning")
    if irrelevant:
        ctx.log(f"{irrelevant} fragmentos descartados por baja pertinencia con la consulta", level="info")
    if off_topic:
        ctx.log(f"{off_topic} afirmaciones descartadas por pertenecer a otra área", level="info")
    if skipped_injection:
        ctx.log(f"{skipped_injection} fragmentos excluidos por riesgo de inyección de instrucciones", level="warning")
    empty = [p["query"] for p in per_query if p["hits"] == 0]
    if empty:
        ctx.log(f"Sin resultados para {len(empty)} subconsultas", level="warning", data={"queries": empty})
    return {"chunks": sorted(hits.values(), key=lambda h: -h["score"]), "claim_ids": claim_ids,
            "per_query": per_query, "connector_reports": reports,
            "queries_en": queries_en, "_usage": usage,
            "note": "Los candidatos de conectores son metadatos de descubrimiento, no evidencia."}
