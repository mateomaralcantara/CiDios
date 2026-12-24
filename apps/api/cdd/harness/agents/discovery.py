"""Agente #8 — Descubridor bibliográfico: dimensiones 1 (textos publicados del área) y 2 (obras de expertos)."""
from __future__ import annotations

import re
from itertools import zip_longest
from typing import Any

from ...config import get_settings
from ...connectors.europepmc import EuropePMCConnector, fulltext_license_code
from ...connectors.openalex import OpenAlexConnector
from ...connectors.registry import CONNECTORS
from ...db import service_tx
from ...library.embeddings import _norm
from ...library.external import ingest_candidate
from ...providers import llm
from .. import council
from ..context import AgentContext
from . import deep
from .operations import wanted_sources

# Consultas de respaldo (en inglés: la mayor parte de la literatura académica lo está)
AREA_EN: dict[str, str] = {
    "biblia-manuscritos-critica-textual": "biblical manuscripts textual criticism", "teologia-comparada": "comparative theology",
    "historia-antigua-arqueologia": "ancient history archaeology", "filosofia-metafisica": "philosophy of religion metaphysics",
    "cosmologia-astrofisica": "cosmology origin of the universe", "fisica-fundamentos": "foundations of physics",
    "evolucion-origen-vida": "origin of life evolution", "genetica-biologia-molecular": "molecular evolution genetics",
    "neurociencia-conciencia": "neuroscience of consciousness religious experience", "antropologia-religiosa": "anthropology of religion",
    "religiones-del-mundo": "world religions history", "filosofia-moral": "moral philosophy theism",
    "milagros-afirmaciones-extraordinarias": "miracles extraordinary claims evidence", "profecias-interpretacion": "prophecy dating interpretation",
    "origen-textos-sagrados": "sacred texts transmission", "muerte-trascendencia-escatologia": "afterlife beliefs eschatology",
    "epistemologia": "religious epistemology", "ia-mente-conciencia": "artificial intelligence consciousness",
    "historia-ciencia-religion": "history of science and religion", "mal-sufrimiento-libertad-causalidad": "problem of evil free will",
}

# El «razonamiento» del modelo se descuenta de este límite: con pocos tokens la respuesta llega cortada
PLANNER_TOKENS = 8192
UNDERSTAND = ("La pregunta puede venir con faltas de ortografía o en lenguaje cotidiano: interpreta lo que la persona quiere saber y usa "
              "los términos con que lo estudian los especialistas. Si da por supuesta una creencia, cubre tanto lo que dicen los textos y "
              "tradiciones como lo que dicen las ciencias y la crítica histórica. Lo primero es buscar el dato exacto que se pregunta "
              "(medición, fecha o cifra) tal como lo publica la ciencia; si la pregunta es sobre un personaje o relato religioso, busca "
              "también lo que la ciencia sí mide de ese asunto (por ejemplo, para Adán: Homo sapiens origin age fossil evidence).")

QUERY_SCHEMA = {"type": "OBJECT", "properties": {
    "queries_en": {"type": "ARRAY", "items": {"type": "STRING"}},
    "queries_es": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["queries_en", "queries_es"]}


def plan_queries(question: str, topic: str | None, client: Any = None, wide: bool = False, specialists: list[str] | None = None) -> tuple[list[str], list[dict]]:
    """Consultas bibliográficas. Con modelo: 3-5 en inglés y 1-2 en español. Sin él: respaldo determinista.

    Si el modelo falla lanza LLMError: quien llama decide el respaldo y deja constancia del motivo."""
    usage: list[dict] = []
    if client is not None:
        res = client.generate_json(
            "Eres un bibliotecario académico. Generas consultas breves (3-8 palabras clave) para buscar literatura "
            "académica revisada por pares en OpenAlex, Crossref, Europe PMC y arXiv. Sin operadores booleanos. " + UNDERSTAND,
            f"Pregunta de investigación: {question}\nÁrea: {topic or 'no identificada'}\n"
            + (f"Vocabulario de la disciplina (orientativo: úsalo solo si viene al caso):\n{council.vocabulary(specialists)}\n" if specialists else "")
            + ("La pregunta pide un recorrido. Devuelve 7-8 consultas en inglés (queries_en) y 2 en español (queries_es), cada una sobre "
               "una etapa, texto, personaje o hito DISTINTO y concreto, de principio a fin." if wide else
               "Devuelve 3-5 consultas en inglés (queries_en) y 1-2 en español (queries_es) que cubran los aspectos "
               "principales de la pregunta, incluidas posturas en desacuerdo."),
            QUERY_SCHEMA, max_output_tokens=PLANNER_TOKENS)
        usage.append(res.usage())
        qs = [q.strip() for q in (res.data.get("queries_en", [])[:8 if wide else 5] + res.data.get("queries_es", [])[:2]) if q.strip()]
        if qs:
            return qs, usage
    filler = {"dice", "dicen", "sobre", "segun", "hay", "cual", "cuales", "esta", "este", "estos", "estas", "muestrame",
              "explicame", "investiga", "what", "does", "about"}
    words = [w for w in _norm(question) if len(w) > 3 and w not in filler][:8]
    qs = [" ".join(words)] if words else [question[:120]]
    if topic in AREA_EN:
        qs.append(AREA_EN[topic])
    elif specialists:
        qs.append(council.discipline(specialists[0]).vocabulary[0])
    return qs, usage


def _relevance(question: str, title: str, abstract: str | None) -> float:
    terms = {w[:5] for w in _norm(question) if len(w) >= 4}
    if not terms:
        return 0.0
    text = {w[:5] for w in _norm(f"{title} {abstract or ''}")}
    return len(terms & text) / len(terms)


def _by_turns(cands: list[Any], queries: list[str], limit: int) -> list[Any]:
    """Para un recorrido: la mejor obra de cada consulta, luego la segunda… Así ninguna etapa acapara la lectura."""
    queues: dict[str, list[Any]] = {q: [] for q in queries}
    for c in cands:
        c.extra["relevance"] = _relevance(c.extra["query"], c.title, c.abstract)
        if c.extra["relevance"] >= 0.34:
            queues[c.extra["query"]].append(c)
    for q in queues.values():
        q.sort(key=lambda c: (-c.extra["relevance"], -(c.cited_by or 0)))
    return [c for group in zip_longest(*queues.values()) for c in group if c is not None][:limit]


def bibliographic_discoverer(ctx: AgentContext) -> dict[str, Any]:
    mode = ctx.task_input.get("mode", "published")
    if mode == "deep":
        return deep.discover(ctx)
    return _published(ctx) if mode == "published" else _experts(ctx)


def _published(ctx: AgentContext) -> dict[str, Any]:
    s = get_settings()
    question, topic = ctx.task_input["question"], ctx.task_input.get("topic")
    usage: list[dict] = []
    planner_error = None
    errors: list[str] = []
    queries: list[str] = []
    engine, wide = ctx.task_input.get("engine"), bool(ctx.task_input.get("wide"))
    specialists = ctx.task_input.get("council") or []
    if llm.configured(engine=engine):
        ctx.tool("llm.generate")
        for client in llm.clients(False, errors.append, engine):
            try:
                queries, used = plan_queries(question, topic, client, wide, specialists)
                usage += used
                break
            except llm.LLMError as e:
                errors.append(str(e))
                usage += [e.usage] if e.usage else []
    if errors:
        ctx.log(f"Un modelo no pudo planificar las consultas ({'; '.join(errors)})", level="warning")
    if not queries:
        planner_error = "; ".join(errors) or None
        queries, _ = plan_queries(question, topic, specialists=specialists)
    ctx.log(f"Consultas bibliográficas: {queries}", data={"queries": queries})
    sources = (ctx.deps.get("bridge") or {}).get("sources") or wanted_sources(topic, specialists)
    reports, cands = [], []
    ctx.tool("connectors.query")
    for src in sources:
        conn_ = CONNECTORS[src]()
        for q in queries:
            rep = conn_.search(q, limit=5)
            reports.append({"connector": src, "query": q, "ok": rep.ok, "n": len(rep.candidates), "error": rep.error})
            if not rep.ok:
                ctx.log(f"{src}: {rep.error}", level="warning")
                if rep.error and ("429" in rep.error or "401" in rep.error or "403" in rep.error):
                    break   # no insistir con un repositorio que rechaza las peticiones
            for c in rep.candidates:
                c.extra["query"] = q
            cands += rep.candidates
    # deduplicar por DOI/título, descartar retractadas, ordenar por pertinencia y citas
    seen, unique, retracted = set(), [], 0
    for c in cands:
        key = c.doi or re.sub(r"\W+", "", c.title.lower())[:80]
        if key in seen:
            continue
        seen.add(key)
        if c.is_retracted:
            retracted += 1
            continue
        c.extra["relevance"] = _relevance(question + " " + " ".join(queries), c.title, c.abstract)
        unique.append(c)
    unique.sort(key=lambda c: (-c.extra["relevance"], -(c.cited_by or 0)))
    picked = _by_turns(unique, queries, s.published_wide_works) if wide else [c for c in unique if c.extra["relevance"] >= 0.15][: s.published_max_works]
    # Texto completo de acceso abierto (Europe PMC) cuando la licencia permite reproducirlo
    full_texts = 0
    epmc = EuropePMCConnector()
    for c in picked:
        lic = fulltext_license_code(c.license)
        if full_texts >= s.fulltext_max_works or c.source != "europepmc" or not c.extra.get("pmcid") or not lic:
            continue
        try:
            text = epmc.full_text(c.extra["pmcid"])
        except Exception as e:  # noqa: BLE001
            ctx.log(f"Texto completo no disponible ({c.extra['pmcid']}): {type(e).__name__}", level="warning")
            continue
        if text:
            c.extra.update(full_text=text, full_text_license=lic)
            full_texts += 1
    if full_texts:
        ctx.log(f"{full_texts} artículos de acceso abierto incorporados con su texto completo (licencia que lo permite)")
    ctx.tool("library.ingest")
    docs = []
    with service_tx() as conn:
        for c in picked:
            d = ingest_candidate(conn, c, run_id=ctx.run_id, dimension="published")
            if d:
                d["relevance"] = round(c.extra["relevance"], 3)
                d["authors"] = [{"name": a.name, "openalex_id": a.openalex_id} for a in c.authors[:10]]
                d["cited_by"] = c.cited_by
                docs.append(d)
    if retracted:
        ctx.log(f"{retracted} obras retractadas descartadas", level="warning")
    ctx.log(f"Dimensión 1: {len(docs)} obras publicadas incorporadas (de {len(unique)} candidatas en {', '.join(sources) or 'ningún repositorio'})")
    return {"dimension": "published", "queries": queries, "sources": sources, "documents": docs, "full_texts": full_texts,
            "chunk_ids": [cid for d in docs for cid in d["chunk_ids"]], "connector_reports": reports,
            "candidates_seen": len(unique), "retracted_excluded": retracted, "planner_error": planner_error, "_usage": usage}


def _experts(ctx: AgentContext) -> dict[str, Any]:
    """Dimensión 2: autores con trayectoria (índice h) en el tema y sus obras revisadas por pares pertinentes."""
    s = get_settings()
    question = ctx.task_input["question"]
    d1 = ctx.deps.get("acquire_published", {})
    queries = d1.get("queries") or [question]
    if "openalex" not in s.connectors_enabled:
        ctx.log("Dimensión 2 omitida: OpenAlex desactivado (CDD_CONNECTORS_ENABLED)", level="warning")
        return {"dimension": "experts", "experts": [], "documents": [], "chunk_ids": [], "note": "OpenAlex desactivado"}
    ctx.tool("connectors.query")
    oa = OpenAlexConnector()
    # candidatos: autores de las obras de la dimensión 1 y de una búsqueda en OpenAlex
    counts: dict[str, dict[str, Any]] = {}
    for d in d1.get("documents", []):
        for a in d.get("authors", []):
            if a.get("openalex_id"):
                counts.setdefault(a["openalex_id"], {"name": a["name"], "n": 0})["n"] += 1
    rep = oa.search(queries[0], limit=10)
    if not rep.ok:
        ctx.log(f"OpenAlex: {rep.error}", level="warning")
        note = ("OpenAlex rechazó la petición: configura CDD_OPENALEX_API_KEY (gratuita)." if rep.error and "429" in rep.error
                else f"OpenAlex no disponible: {rep.error}")
        if not counts:
            return {"dimension": "experts", "experts": [], "documents": [], "chunk_ids": [], "note": note}
    for c in rep.candidates:
        for a in c.authors[:5]:
            if a.openalex_id:
                counts.setdefault(a.openalex_id, {"name": a.name, "n": 0})["n"] += 1
    ranked = sorted(counts.items(), key=lambda kv: -kv[1]["n"])[:15]
    experts = []
    for aid, _info in ranked:
        try:
            prof = oa.author(aid)
        except Exception as e:  # noqa: BLE001
            ctx.log(f"No se pudo leer el perfil {aid}: {type(e).__name__}", level="warning")
            continue
        if (prof.get("h_index") or 0) >= s.experts_min_h_index:
            experts.append(prof)
        if len(experts) >= s.experts_max_authors:
            break
    ctx.tool("library.ingest")
    docs = []
    with service_tx() as conn:
        for ex in experts:
            for c in oa.works_by_author(ex["openalex_id"], queries[0], s.experts_works_per_author):
                if c.tier != "peer_reviewed" and c.work_type not in ("book", "book-chapter", "review"):
                    continue
                if _relevance(question + " " + " ".join(queries), c.title, c.abstract) < 0.15:
                    continue
                d = ingest_candidate(conn, c, run_id=ctx.run_id, dimension="experts", tier="expert_peer_reviewed",
                                     expert={k: ex.get(k) for k in ("name", "openalex_id", "h_index", "institution")})
                if d:
                    d["expert"] = ex["name"]
                    docs.append(d)
            conn.execute(
                """insert into public.entities (slug, kind, name, description, attributes) values (%s,'person',%s,%s,%s)
                   on conflict (slug) do update set attributes = excluded.attributes""",
                ("experto-" + ex["openalex_id"].rsplit("/", 1)[-1].lower(), ex["name"],
                 f"Autor/a con índice h {ex.get('h_index')} según OpenAlex", __import__("json").dumps(ex)))
    ctx.log(f"Dimensión 2: {len(experts)} expertos (índice h ≥ {s.experts_min_h_index}) y {len(docs)} obras revisadas por pares")
    return {"dimension": "experts", "experts": experts, "documents": docs,
            "chunk_ids": [cid for d in docs for cid in d["chunk_ids"]], "min_h_index": s.experts_min_h_index}
