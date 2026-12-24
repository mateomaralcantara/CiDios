"""Investigación profunda: divide la pregunta, busca en todo el catálogo y reparte la lectura.

1. ``plan_subquestions``: subpreguntas que cubren épocas, disciplinas y posturas enfrentadas, cada una con sus consultas.
2. ``broad_search``: miles de candidatas de todos los repositorios, en paralelo.
3. ``select_works``: puntúa y elige por turnos entre subpreguntas, para que ninguna acapare la lectura.
4. ``incorporate``: guarda en la biblioteca las obras elegidas, con su procedencia.
5. ``reading_batches``: reparte los fragmentos en lotes coherentes; cada lote es una tarea del DAG con su checkpoint.
"""
from __future__ import annotations

import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ...config import get_settings
from ...connectors.base import Candidate, ConnectorReport
from ...connectors.europepmc import EuropePMCConnector, fulltext_license_code
from ...connectors.registry import CONNECTORS
from ...db import service_tx
from ...evidence.dates import intervals
from ...library.embeddings import _norm, embed_documents
from ...library.external import document_body, ingest_candidate, usable
from ...library.ingest import chunk_text, normalize_text
from ...providers import gemini
from .. import council
from ..context import AgentContext
from ..registry import BY_CODE
from .operations import wanted_sources

INGEST_BATCH = 25
CHUNKS_PER_FULLTEXT = 6
SMALLEST_BATCH = 4               # menos fragmentos que estos no dan para una lectura aparte
MIN_OVERLAP = 0.34               # parte de los términos de la consulta que debe aparecer en la obra
ARXIV_PAUSE_S = 3.0              # arXiv pide 3 s entre peticiones
RETRY_PAUSE_S = 2.0
SOURCE_DEADLINE_S = {"openalex": 120.0}     # un repositorio lento no puede retener la investigación
DEFAULT_DEADLINE_S = 25.0
DATED_BONUS = 0.15               # las obras con fechas legibles son las que alimentan una cronología
BIBLIOGRAPHIC_LOCATOR = "Datos de la obra"

SUBQUESTION_SCHEMA = {"type": "OBJECT", "properties": {"subquestions": {"type": "ARRAY", "items": {
    "type": "OBJECT", "properties": {
        "question": {"type": "STRING"}, "queries_en": {"type": "ARRAY", "items": {"type": "STRING"}},
        "queries_es": {"type": "ARRAY", "items": {"type": "STRING"}}},
    "required": ["question", "queries_en", "queries_es"]}}}, "required": ["subquestions"]}

PLANNER = """Eres el director de una investigación académica exhaustiva. Divides una pregunta en {n} subpreguntas que, juntas,
permiten responderla a fondo y construir una cronología extensa: los periodos históricos de principio a fin, los hallazgos y
autores decisivos, las disciplinas implicadas y las posturas enfrentadas (también las críticas a la opinión mayoritaria).
Para cada subpregunta das 2 consultas en inglés (queries_en) y 1 en español (queries_es), de 3 a 7 palabras clave, para buscar
en OpenAlex, Crossref, Europe PMC y arXiv. Sin operadores booleanos y sin repetir consultas.
"""

# Sin modelo de lenguaje: ángulos fijos que cubren historia, estado de la cuestión y crítica
FALLBACK_ANGLES = [("", "panorama general"), ("history", "historia"), ("origins", "orígenes"), ("review", "estado de la cuestión"),
                   ("evidence", "evidencias"), ("debate criticism", "críticas y debate"), ("philosophy", "filosofía"),
                   ("theology", "teología"), ("chronology dating", "cronología"), ("recent developments", "avances recientes")]


def plan_subquestions(question: str, topic: str | None, n: int, seats: list[str] | None = None) -> tuple[list[dict[str, Any]], list[dict], str | None]:
    """Subpreguntas con sus consultas. Devuelve también el consumo del modelo y, si falló, el motivo."""
    from .discovery import PLANNER_TOKENS, UNDERSTAND, plan_queries
    usage: list[dict] = []
    error = None
    seats = seats or []
    table = ""
    if seats:
        table = ("\n\nLa investigan varios especialistas, cada uno desde su disciplina. Formula las subpreguntas EN ESTE ORDEN, cada una con la "
                 "mirada, los términos y las pruebas propias de quien la recibe, siempre sobre la pregunta planteada:\n"
                 + "\n".join(f"{i + 1}. {BY_CODE[c].name_es}" for i, c in enumerate(seats[:n]))
                 + "\nCómo nombra cada disciplina sus temas (orientativo):\n" + council.vocabulary(list(dict.fromkeys(seats))))
    if gemini.configured():
        try:
            res = gemini.GeminiClient().generate_json(
                PLANNER.format(n=n) + UNDERSTAND + table, f"Pregunta de investigación: {question}\nÁrea: {topic or 'no identificada'}",
                SUBQUESTION_SCHEMA, max_output_tokens=2 * PLANNER_TOKENS)
            usage.append(res.usage())
            out, seen = [], set()
            for pos, sq in enumerate((res.data.get("subquestions") or [])[:n]):
                queries = []
                for q in [*(sq.get("queries_en") or [])[:2], *(sq.get("queries_es") or [])[:1]]:
                    q = re.sub(r"\s+", " ", str(q)).strip()[:200]
                    if q and q.lower() not in seen:
                        seen.add(q.lower())
                        queries.append(q)
                if queries:
                    out.append({"question": str(sq.get("question") or queries[0])[:300], "queries": queries,
                                **({"seat": seats[pos]} if pos < len(seats) else {})})
            if out:
                return out, usage, None
            error = "el modelo no propuso subpreguntas"
        except gemini.GeminiError as e:
            error = str(e)
            usage += [e.usage] if e.usage else []
    base, _ = plan_queries(question, topic, specialists=seats[:1])
    seed = base[-1]                      # la consulta del área en inglés, o los términos de la propia pregunta
    out = [{"question": f"{label}: {question[:200]}", "queries": [f"{seed} {angle}".strip()]} for angle, label in FALLBACK_ANGLES[:n]]
    if len(base) > 1:
        out[0]["queries"].insert(0, base[0])
    for sq, seat in zip(out, seats, strict=False):
        sq["seat"] = seat
        if seat != seats[0]:             # sin modelo, cada especialista busca al menos con el vocabulario de su disciplina
            sq["queries"].append(f"{' '.join(_norm(question)[:4])} {council.discipline(seat).vocabulary[0]}")
    return out, usage, error


def _search_source(source: str, jobs: list[tuple[int, str]], limit: int) -> list[tuple[int, ConnectorReport]]:
    """Todas las consultas de un repositorio, en serie: se respeta su ritmo y se abandona si nos rechaza."""
    conn_, out = CONNECTORS[source](), []
    deadline = time.monotonic() + SOURCE_DEADLINE_S.get(source, DEFAULT_DEADLINE_S)
    for i, (facet, q) in enumerate(jobs):
        if time.monotonic() > deadline:
            break
        if source == "arxiv" and i:
            time.sleep(ARXIV_PAUSE_S)
        rep = conn_.search(q, limit=limit)
        if not rep.ok and rep.error and "429" in rep.error:
            time.sleep(RETRY_PAUSE_S)
            rep = conn_.search(q, limit=limit)
        out.append((facet, rep))
        if not rep.ok and rep.error and re.search(r"\b(401|403|429)\b", rep.error):
            break
    return out


def broad_search(subquestions: list[dict[str, Any]], sources: list[str]) -> list[tuple[int, ConnectorReport]]:
    s = get_settings()
    every = [(i, q) for i, sq in enumerate(subquestions) for q in sq["queries"]]
    main = [(i, sq["queries"][0]) for i, sq in enumerate(subquestions)]
    plan = {"openalex": (every, s.deep_results_per_query), "crossref": (main, 50), "europepmc": (main, 50), "arxiv": (main[:6], 25),
            "doaj": (main, 50), "hal": (main, 50), "datacite": (main, 25), "wikisource": (main[:6], 3)}
    if not sources:
        return []
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        futures = [pool.submit(_search_source, src, *plan[src]) for src in sources if src in plan]
        return [x for f in futures for x in f.result()]


def _stems(text: str) -> set[str]:
    return {w[:6] for w in _norm(text) if len(w) >= 3}


def _key(c: Candidate) -> str:
    return re.sub(r"\W+", "", c.title.lower())[:90]


def select_works(found: list[tuple[int, ConnectorReport]], subquestions: list[dict[str, Any]], limit: int,
                 ) -> tuple[list[Candidate], dict[str, int]]:
    """Elige las obras: afinidad con la consulta, orden del repositorio, citas, revisión por pares y fechas; por turnos entre subpreguntas."""
    stats = {"candidates": 0, "unique": 0, "retracted": 0, "without_abstract": 0, "off_topic": 0}
    facet_terms = [_stems(" ".join(sq["queries"])) for sq in subquestions]
    by_doi: dict[str, Candidate] = {}
    by_title: dict[str, Candidate] = {}
    retracted_dois = {c.doi for _, rep in found for c in rep.candidates if c.is_retracted and c.doi}
    pool: list[Candidate] = []
    for facet, rep in found:
        q_terms = _stems(rep.query)
        for rank, c in enumerate(rep.candidates):
            stats["candidates"] += 1
            if c.is_retracted or c.doi in retracted_dois:
                stats["retracted"] += 1
                continue
            if not usable(c):
                stats["without_abstract"] += 1
                continue
            text = _stems(f"{c.title} {c.abstract}")
            overlap = len(q_terms & text) / len(q_terms) if q_terms else 0.0
            score = (0.5 * overlap + 0.25 * (1 - rank / max(len(rep.candidates), 1))
                     + 0.2 * min(1.0, math.log10(1 + (c.cited_by or 0)) / 3) + 0.05 * (c.tier == "peer_reviewed")
                     + DATED_BONUS * bool(intervals(c.abstract or "")))
            prev = (by_doi.get(c.doi) if c.doi else None) or by_title.get(_key(c))
            if prev is not None:
                if overlap >= MIN_OVERLAP and score > prev.extra["score"]:
                    prev.extra.update(score=score, facet=facet, overlap=overlap)
                if not prev.extra.get("pmcid") and c.extra.get("pmcid"):     # se conserva la vía al texto completo
                    prev.extra["pmcid"] = c.extra["pmcid"]
                    prev.license = c.license if fulltext_license_code(c.license) else prev.license
                continue
            c.extra.update(score=score, facet=facet, overlap=overlap)
            if c.doi:
                by_doi[c.doi] = c
            by_title[_key(c)] = c
            pool.append(c)
    stats["unique"] = len(pool)
    queues: list[list[Candidate]] = [[] for _ in facet_terms]
    for c in pool:
        if c.extra["overlap"] < MIN_OVERLAP:
            stats["off_topic"] += 1
        else:
            queues[c.extra["facet"]].append(c)
    for q in queues:
        q.sort(key=lambda c: -c.extra["score"])
    picked: list[Candidate] = []
    while len(picked) < limit and any(queues):
        for q in queues:
            if q and len(picked) < limit:
                picked.append(q.pop(0))
    return picked, stats


def add_full_texts(ctx: AgentContext, picked: list[Candidate], limit: int) -> int:
    """Texto completo de los artículos cuya licencia permite reproducirlo."""
    wanted = [c for c in sorted(picked, key=lambda c: -c.extra["score"]) if c.extra.get("pmcid") and fulltext_license_code(c.license)]

    def fetch(c: Candidate) -> tuple[Candidate, str | None]:
        try:
            return c, EuropePMCConnector().full_text(c.extra["pmcid"])
        except Exception:  # noqa: BLE001 — sin texto completo se usa el resumen
            return c, None

    done = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for c, text in pool.map(fetch, wanted[:limit]):
            if text:
                c.extra.update(full_text=text, full_text_license=fulltext_license_code(c.license))
                done += 1
    if done:
        ctx.log(f"{done} artículos de acceso abierto se leerán con su texto completo")
    return done


def incorporate(ctx: AgentContext, picked: list[Candidate]) -> tuple[list[dict[str, Any]], list[dict]]:
    s = get_settings()
    docs, usage = [], []
    for start in range(0, len(picked), INGEST_BATCH):
        group = picked[start:start + INGEST_BATCH]
        parts = [[f"{loc}. {content}" for loc, content in chunk_text(normalize_text(document_body(c)))] for c in group]
        flat = [t for p in parts for t in p]
        vectors, model = embed_documents(flat)                 # una sola petición por lote de obras
        if model.startswith("gemini:"):
            tokens = sum(map(len, flat)) // 4                  # la API de embeddings no informa del consumo: es una estimación
            usage.append({"provider": "gemini", "model": s.gemini_embedding_model, "input_tokens": tokens, "output_tokens": 0,
                          "usd": round(tokens / 1e6 * s.gemini_embedding_usd_per_mtok, 6)})
        with service_tx() as conn:
            i = 0
            for c, p in zip(group, parts, strict=True):
                emb, i = (vectors[i:i + len(p)], model), i + len(p)
                d = ingest_candidate(conn, c, run_id=ctx.run_id, dimension="published", embeddings=emb)
                if d:
                    d.update(relevance=round(c.extra["score"], 3), facet=c.extra["facet"], cited_by=c.cited_by,
                             authors=[{"name": a.name, "openalex_id": a.openalex_id} for a in c.authors[:10]])
                    docs.append(d)
        if start and start % 100 == 0:
            ctx.log(f"{len(docs)} obras incorporadas a la biblioteca")
    return docs, usage


def discover(ctx: AgentContext) -> dict[str, Any]:
    s = get_settings()
    question, topic = ctx.task_input["question"], ctx.task_input.get("topic")
    if gemini.configured():
        ctx.tool("llm.generate")
    subquestions, usage, error = plan_subquestions(question, topic, s.deep_subquestions, ctx.task_input.get("seats"))
    if error:
        ctx.log(f"Gemini no pudo dividir la pregunta ({error}); se usan ángulos de búsqueda fijos", level="warning")
    ctx.log(f"La pregunta se divide en {len(subquestions)} líneas de búsqueda", data={"subquestions": subquestions})
    sources = (ctx.deps.get("bridge") or {}).get("sources") or wanted_sources(topic, ctx.task_input.get("council") or [])
    ctx.tool("connectors.query")
    found = broad_search(subquestions, sources)
    reports = [{"connector": r.connector, "query": r.query, "ok": r.ok, "n": len(r.candidates), "total": r.total, "error": r.error}
               for _, r in found]
    for r in reports:
        if not r["ok"]:
            ctx.log(f"{r['connector']}: {r['error']}", level="warning")
    picked, stats = select_works(found, subquestions, s.deep_max_works)
    matches = sum(r["total"] or 0 for r in reports)
    ctx.log(f"{matches:,} coincidencias en el catálogo; {stats['unique']} obras distintas revisadas; {len(picked)} elegidas para leer"
            .replace(",", "."), data=stats)
    full_texts = add_full_texts(ctx, picked, s.deep_fulltext_max)
    ctx.tool("library.ingest")
    docs, emb_usage = incorporate(ctx, picked)
    ctx.log(f"Dimensión 1: {len(docs)} obras publicadas incorporadas de {', '.join(sources) or 'ningún repositorio'}")
    return {"dimension": "published", "mode": "deep", "subquestions": subquestions,
            "queries": [q for sq in subquestions for q in sq["queries"]], "sources": sources, "documents": docs,
            "full_texts": full_texts, "chunk_ids": [cid for d in docs for cid in d["chunk_ids"]], "connector_reports": reports,
            "candidates_seen": stats["unique"], "catalog_matches": matches, "retracted_excluded": stats["retracted"],
            "selection": stats, "_usage": usage + emb_usage}


# ---------------------------------------------------------------- reparto de la lectura
_DATE_HINT = re.compile(r"\b\d{3,4}\b|centur|siglo|million|billion|years ago|\bBCE?\b", re.I)


def reading_batches(rows: list[dict[str, Any]], discovery: dict[str, Any], batches: int, per_batch: int, least: int = 1,
                    ) -> list[list[dict[str, Any]]]:
    """Reparto determinista (todas las tareas de lectura calculan el mismo): agrupa por subpregunta y conserva lo más pertinente.

    «least»: con pocas obras se hacen lotes más pequeños para que lean todos los especialistas convocados."""
    meta = {d["document_id"]: d for d in discovery.get("documents", [])}
    terms = [_stems(" ".join(sq["queries"]) + " " + sq["question"]) for sq in discovery.get("subquestions", [])]
    by_doc: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        if r["locator"] != BIBLIOGRAPHIC_LOCATOR:
            by_doc.setdefault(str(r["doc_id"]), []).append(r)
    pieces: list[tuple[float, int, str, int, dict[str, Any]]] = []
    for doc_id, chunks in by_doc.items():
        d = meta.get(doc_id, {})
        facet, base = d.get("facet", len(terms)), d.get("relevance", 0.5)
        want = terms[facet] if facet < len(terms) else set().union(*terms) if terms else set()
        scored = []
        for r in chunks:
            hit = len(want & _stems(r["content"])) / len(want) if want else 0.0
            scored.append((base + 0.3 * hit + 0.1 * bool(_DATE_HINT.search(r["content"])), r))
        scored.sort(key=lambda x: (-x[0], x[1]["ordinal"]))
        pieces += [(sc, facet, doc_id, r["ordinal"], r) for sc, r in scored[:CHUNKS_PER_FULLTEXT]]
    pieces.sort(key=lambda p: (-p[0], p[2], p[3]))
    kept = sorted(pieces[: batches * per_batch], key=lambda p: (p[1], p[2], p[3]))
    n = min(batches, max(math.ceil(len(kept) / per_batch), min(least, len(kept) // SMALLEST_BATCH))) if kept else 0
    size = math.ceil(len(kept) / n) if n else 0
    return [[p[4] for p in kept[i * size:(i + 1) * size]] for i in range(n)]


def batch_for(i: int, batches: list[list[dict[str, Any]]], discovery: dict[str, Any], seats: list[str]) -> int | None:
    """Qué lote lee la tarea i: a cada especialista, los de sus subpreguntas; los que sobran se reparten para que nada quede sin leer."""
    facet_of = {d["document_id"]: d.get("facet") for d in discovery.get("documents", [])}
    subs = discovery.get("subquestions", [])

    def owner(batch: list[dict[str, Any]]) -> str | None:
        count: dict[str, int] = {}
        for r in batch:
            f = facet_of.get(str(r["doc_id"]))
            seat = subs[f].get("seat") if f is not None and f < len(subs) else None
            if seat:
                count[seat] = count.get(seat, 0) + 1
        return max(sorted(count), key=lambda k: count[k]) if count else None
    owners = [owner(b) for b in batches]
    free = list(range(len(batches)))
    given: dict[int, int] = {}
    for t, seat in enumerate(seats, 1):
        mine = next((b for b in free if owners[b] == seat), None)
        if mine is not None:
            given[t] = mine
            free.remove(mine)
    for t in range(1, len(seats) + 1):
        if t not in given and free:
            given[t] = free.pop(0)
    return given.get(i)
