"""Familia IV — Analista de consensos y desacuerdos (#26) y Verificador de citas (#27).

Incluye el Adversarial Research Engine (búsqueda activa de evidencia contraria), el Epistemic
Verification Engine y el Knowledge Compiler (KnowledgePacket).
"""
from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from ...db import service_tx
from ...evidence.recall import origins
from ...evidence.service import get_claims, stance_balance, verify_evidence_link
from ...experience.contracts import (
    Answer,
    BibEntry,
    BibRef,
    DateInfo,
    DocumentRef,
    EvidenceItem,
    KnowledgePacket,
    PacketClaim,
    PerspectiveItem,
    Place,
    packet_hash,
)
from ...experience.eras import UNIVERSAL
from ...library.embeddings import _norm
from ..context import AgentContext, NoEvidence
from ..registry import CLINICAL
from .answer import without_model
from .deliberation import assemble, build_studio

ERA_BOUNDS = [(-10_000, 0, "Antigüedad (a. e. c.)"), (1, 399, "Siglos I–IV"), (400, 1399, "Antigüedad tardía y Edad Media"),
              (1400, 1799, "Imprenta, Renacimiento y Reforma"), (1800, 3000, "Época contemporánea")]
DUPLICATE_SIMILARITY = 0.6


def _name(c: dict[str, Any]) -> str:
    return c["subject_name"] or (c.get("generated_by") or {}).get("title") or c["slug"]


def _coverage(claims: list[dict[str, Any]], topic: str | None) -> tuple[dict[str, int], list[str]]:
    bible = topic == "biblia-manuscritos-critica-textual"
    bounds = ERA_BOUNDS if bible else [(e.lo, e.hi, e.title) for e in UNIVERSAL]
    coverage = {label: 0 for *_, label in bounds}
    for c in claims:
        if c["date_start"] is not None:
            for lo, hi, label in bounds:
                if lo <= c["date_start"] <= hi:
                    coverage[label] += 1
    labels = list(coverage)
    if not bible:       # en la escala universal solo es una laguna lo que queda ENTRE épocas documentadas
        used = [i for i, k in enumerate(labels) if coverage[k]]
        labels = labels[used[0]:used[-1] + 1] if used else []
    return coverage, [k for k in labels if not coverage[k]]


def merge_duplicates(claims: list[dict[str, Any]], run_id: str = "") -> tuple[list[dict[str, Any]], int]:
    """Lecturas distintas pueden extraer el mismo hecho: se conserva la versión con más evidencia y,
    a igualdad, la leída en esta investigación (la memoria solo añade lo que falta). Las curadas no se tocan."""
    kept: list[tuple[set[str], dict[str, Any]]] = []
    out = [c for c in claims if (c.get("origin") or "curated") == "curated"]
    drafts = [c for c in claims if c.get("origin") == "llm_extracted"]
    for c in sorted(drafts, key=lambda c: (-len(c["evidence"]), not c["slug"].startswith(f"ia-{run_id[:8]}-"), c["slug"])):
        words = {w[:6] for w in _norm(c["statement"])}
        if any(k["date_start"] == c["date_start"] and len(words & w) >= DUPLICATE_SIMILARITY * len(words | w) for w, k in kept):
            continue
        kept.append((words, c))
    out += [c for _, c in kept]
    return sorted(out, key=lambda c: (c["date_start"] is None, c["date_start"] or 0, c["slug"])), len(claims) - len(out)


def _all_claim_ids(ctx: AgentContext) -> list[str]:
    ids: list[str] = []
    for key, out in ctx.deps.items():
        if key.startswith(("acquire_", "extract")):
            ids += [c for c in out.get("claim_ids", []) if c not in ids]
    return ids


def _answer(ctx: AgentContext, question: str, claims: list[dict[str, Any]], kept: set[str]) -> Answer:
    """La respuesta solo puede apoyarse en afirmaciones que siguen en el paquete (sin las de obras retractadas)."""
    raw = (ctx.deps.get("answer") or {}).get("answer")
    answer = Answer.model_validate(raw) if raw else None
    points = [answer.science, *answer.others] if answer else []
    if answer is None or any(set(p.claim_ids) - kept for p in points) or set(answer.text_claim_ids) - kept:
        return without_model(question, [c for c in claims if c["id"] in kept])
    return answer


def _why_nothing(deps: dict[str, Any], area: str | None, topic: str | None) -> tuple[str, dict[str, Any]]:
    """Explica en qué paso se quedó la investigación: no es lo mismo no encontrar obras que no poder leerlas."""
    published = deps.get("acquire_published") or {}
    docs = [d for k in ("acquire_published", "acquire_experts") for d in (deps.get(k) or {}).get("documents", [])]
    reads = [v for k, v in deps.items() if k.startswith("extract")]
    llm_error = next((r["llm_error"] for r in reads if r.get("llm_error")), None)
    unanswered = " ".join(dict.fromkeys(r["unanswered"] for r in reads if r.get("unanswered")))[:700]
    failed = sorted({f"{r['connector']}: {r['error']}" for r in published.get("connector_reports", []) if r.get("error")})
    cause, stage = None, "library"
    if not published:
        msg = "La biblioteca no tiene evidencia verificada sobre esta pregunta y la búsqueda en catálogos externos está desactivada."
        tips = ["Aporta documentos con derechos de uso en la Biblioteca."]
    elif published.get("planner_error") and (llm_error or not docs):
        docs = []      # se encontraron sin haber entendido la pregunta: no se presentan como respuesta
        stage, cause = "planner", published["planner_error"]
        msg = ("No se pudo interpretar tu pregunta porque la inteligencia artificial no respondió. Buscar con tus palabras tal cual no dio "
               "ningún resultado útil. No significa que no haya estudios sobre el tema.")
        tips = ["Vuelve a intentarlo en unos minutos.", "Revisa la ortografía y usa palabras clave del tema."]
    elif not docs:
        stage, cause = "search", "; ".join(failed) or None
        msg = "Se buscó en los catálogos académicos y no apareció ninguna obra lo bastante relacionada con tu pregunta."
        tips = ["Añade el contexto: época, disciplina o autores.", "Prueba la investigación Profunda, que busca desde muchos ángulos."]
    elif not reads:
        stage = "no_llm"
        msg = (f"Se incorporaron {len(docs)} obras publicadas a la biblioteca, pero sin un LLM configurado (CDD_GEMINI_API_KEY) "
               "no se pueden convertir en afirmaciones citadas.")
        tips = ["Configura la clave de Gemini."]
    elif llm_error:
        stage, cause = "reading", llm_error
        msg = f"Se encontraron {len(docs)} obras sobre tu pregunta, pero la inteligencia artificial no pudo leerlas."
        tips = ["Vuelve a intentarlo en unos minutos: las obras ya están en la biblioteca."]
    else:
        stage = "no_claims"
        msg = f"Se leyeron {len(docs)} obras y ninguna permite responder con una cita comprobable."
        if unanswered:
            msg += f" Según la lectura: {unanswered}"
        tips = ["Prueba la investigación Profunda, que lee cientos de obras.", "Haz la pregunta más concreta."]
    works = [{"id": str(d["document_id"]), "title": d["title"]} for d in docs if d.get("document_id") and d.get("title")][:6]
    return msg + " No se genera contenido sin fuentes.", {"topic": topic, "area": area, "stage": stage, "cause": cause, "suggestions": tips, "works": works}


def consensus_analyst(ctx: AgentContext) -> dict[str, Any]:
    ctx.tool("evidence.read")
    if ctx.task_input["mode"] == "analyze":
        ids = _all_claim_ids(ctx)
        with ctx.as_owner() as conn:
            claims, merged = merge_duplicates(get_claims(conn, ids), ctx.run_id)
            topic = ctx.task_input.get("topic")
            area = conn.execute("select title, content_status from public.topics where slug = %s", (topic,)).fetchone() if topic else None
        if not claims:
            raise NoEvidence(*_why_nothing(ctx.deps, area["title"] if area else None, topic))
        if merged:
            ctx.log(f"{merged} hechos repetidos entre lecturas se han unificado")
        coverage, gaps = _coverage(claims, topic)
        if gaps:
            ctx.log(f"Períodos sin afirmaciones verificables en la biblioteca: {', '.join(gaps)}", level="warning")
        by_cat: dict[str, int] = {}
        for c in claims:
            by_cat[c["category"]] = by_cat.get(c["category"], 0) + 1
        return {"claim_ids": [c["id"] for c in claims], "coverage_by_era": coverage, "gaps": gaps, "by_category": by_cat}

    # cross_examine: contraste adversarial
    ids = ctx.deps["analyze"]["claim_ids"]
    with ctx.as_owner() as conn:
        claims = get_claims(conn, ids)
    examined, uncertainties = [], []
    for c in claims:
        bal = stance_balance(c["evidence"])
        flags = []
        if bal["challenges"]:
            flags.append("evidencia_contraria")
        if c["category"] in ("contested", "open_question", "uncorroborated"):
            flags.append(c["category"])
        if c["date_precision"] in ("disputed", "unknown"):
            flags.append("datacion_incierta")
        if not bal["challenges"] and c["category"] in ("contested",):
            flags.append("controversia_sin_evidencia_contraria_en_biblioteca")
        if c["insufficient_evidence_note"]:
            uncertainties.append(f"{_name(c)}: {c['insufficient_evidence_note']}")
        if c["category"] in ("contested", "open_question"):
            uncertainties.append(f"{_name(c)}: {c['statement']}")
        examined.append({"claim_id": c["id"], "balance": bal, "flags": flags, "perspectives": len(c["perspectives"])})
    one_sided = [e["claim_id"] for e in examined if e["balance"]["challenges"] == 0]
    ctx.log(f"{len(examined)} afirmaciones contrastadas; {len(examined) - len(one_sided)} con evidencia contraria registrada")
    return {"examined": examined, "uncertainties": uncertainties,
            "note": "La ausencia de evidencia contraria en la biblioteca no equivale a ausencia de debate académico."}


def _evidence_item(e: dict[str, Any], keys: dict[str, int] | None = None, tiers: dict[int, str] | None = None) -> EvidenceItem:
    status, notes = verify_evidence_link(e)
    ref = None
    if e["reference_id"]:
        ref = BibRef(id=e["reference_id"], slug=e["reference_slug"], authors=e["reference_authors"], title=e["reference_title"],
                     container_title=e["reference_container"], publisher=e["reference_publisher"], year=e["reference_year"],
                     edition=e["reference_edition"], identifiers=e["reference_identifiers"] or {},
                     identifier_check=e["identifier_check"])
    return EvidenceItem(
        id=e["id"], stance=e["stance"], fragment=e["exact_fragment"], locator=e["locator"],
        document=DocumentRef(id=e["document_id"], title=e["document_title"], slug=e["document_slug"],
                             license_code=e["license_code"], review_status=e["document_review_status"], kind=e["doc_kind"]),
        reference=ref, verification=status, verification_notes=notes,
        citation_key=(keys or {}).get(e["id"]), tier=(tiers or {}).get((keys or {}).get(e["id"], -1)))


def citation_verifier(ctx: AgentContext) -> dict[str, Any]:
    ctx.tool("evidence.read")
    if ctx.task_input["mode"] == "verify":
        ids = [e["claim_id"] for e in ctx.deps["cross_examine"]["examined"]]
        with ctx.as_owner() as conn:
            claims = get_claims(conn, ids)
            licenses = {r["code"]: r for r in conn.execute("select * from public.licenses").fetchall()}
        verified, rejected, warnings = [], [], set()
        ctx.tool("evidence.verify")
        with service_tx() as w:
            for c in claims:
                ok_support = 0
                for e in c["evidence"]:
                    status, notes = verify_evidence_link(e)
                    w.execute("update public.evidence_links set verification_status=%s, verified_at=now() where id=%s",
                              (status, e["id"]))
                    warnings.update(notes)
                    lic = licenses.get(e["license_code"])
                    if status == "fragment_verified" and e["stance"] == "supports" and lic and lic["allows_display"]:
                        ok_support += 1
                if ok_support:
                    verified.append(c["id"])
                else:
                    rejected.append({"claim_id": c["id"], "reason": "Sin evidencia de apoyo verificada y publicable"})
        ctx.log(f"Verificadas {len(verified)} afirmaciones; rechazadas {len(rejected)}")
        return {"verified_claim_ids": verified, "rejected": rejected, "warnings": sorted(warnings)}

    # package: Knowledge Compiler
    ver = ctx.deps["verify"]
    bib = ctx.deps.get("bibliography") or {"entries": [], "evidence_keys": {}, "excluded_evidence": [], "metrics": {}}
    keys: dict[str, int] = bib["evidence_keys"]
    tiers = {e["key"]: e["tier"] for e in bib["entries"]}
    excluded_ev = {x["evidence_id"] for x in bib["excluded_evidence"]} | set((ctx.deps.get("licenses") or {}).get("blocked_evidence", []))
    with ctx.as_owner() as conn:
        claims = get_claims(conn, ver["verified_claim_ids"])
        run = conn.execute("""select i.prompt, i.intent from public.harness_runs r join public.investigations i
                              on i.id = r.investigation_id where r.id = %s""", (ctx.run_id,)).fetchone()
    pclaims, retracted_out = [], []
    for c in claims:
        good = [e for e in c["evidence"] if verify_evidence_link(e)[0] == "fragment_verified" and e["id"] not in excluded_ev]
        if not any(e["stance"] == "supports" for e in good):
            retracted_out.append({"claim_id": c["id"], "reason": "su única evidencia de apoyo procede de una obra retractada"})
            continue
        attrs = c["place_attrs"] or {}
        pclaims.append(PacketClaim(
            id=c["id"], slug=c["slug"], statement=c["statement"],
            statement_sha256=hashlib.sha256(c["statement"].encode()).hexdigest(),
            asserted_by=c["asserted_by"], discipline=c["discipline"], category=c["category"],
            category_label=c["category_label"], is_event=c["is_event"],
            date=DateInfo(start=c["date_start"], end=c["date_end"], precision=c["date_precision"],
                          precision_label=c["date_precision_label"], label=c["date_label"]) if c["date_start"] is not None else None,
            place=Place(name=c["place_name"], lat=attrs.get("lat"), lon=attrs.get("lon")) if c["place_name"] else None,
            subject=c["subject_name"], illustration_kind=(c["subject_attrs"] or {}).get("illustration"),
            consensus_note=c["consensus_note"], insufficient_evidence_note=c["insufficient_evidence_note"],
            future_research_note=c["future_research_note"], review_status=c["review_status"],
            origin=c.get("origin") or "curated", generated_by=c.get("generated_by") or {},
            evidence=[_evidence_item(e, keys, tiers) for e in good],
            perspectives=[PerspectiveItem(label=p["label"], tradition=p["tradition"], summary=p["summary"],
                                          held_by=p["held_by"]) for p in c["perspectives"]]))
    kinds = {e.document.kind for c in pclaims for e in c.evidence}
    limitations = []
    if "editorial_note" in kinds:
        limitations.append("Parte de las fuentes son notas editoriales del proyecto que resumen bibliografía secundaria; "
                           "están pendientes de revisión por especialistas.")
    if "connector_record" in kinds:
        limitations.append("Las fuentes externas se citan a partir de sus resúmenes publicados (no del texto completo).")
    if any(c.origin == "llm_extracted" for c in pclaims):
        model = next((c.generated_by.get("model") for c in pclaims if c.origin == "llm_extracted"), "un LLM")
        limitations.append(f"Algunas afirmaciones fueron propuestas por {model} a partir de fragmentos verificados literalmente; "
                           "están pendientes de revisión humana.")
    limitations.append("La búsqueda semántica local usa un modelo léxico (hashing), no un modelo neuronal.")
    if not bib["metrics"].get("doi_resolved"):
        limitations.append("Los identificadores de las referencias externas no se han resuelto en línea en esta ejecución.")
    limitations += [w for w in ver["warnings"] if "en línea" not in w]
    used_keys = {e.citation_key for c in pclaims for e in c.evidence}
    entries = [BibEntry(**{k: v for k, v in e.items() if k in BibEntry.model_fields}) for e in bib["entries"] if e["key"] in used_keys]
    dims: dict[str, Any] = {"library": {"claims_curated": sum(c.origin == "curated" for c in pclaims)},
                            "question": {"wide": bool((run["intent"] or {}).get("wide"))}}
    with ctx.as_owner() as conn:
        dims["memory"] = origins(conn, [c.id for c in pclaims], ctx.run_id)
    if "acquire_published" in ctx.deps:
        d1 = ctx.deps["acquire_published"]
        dims["published"] = {"documents": len(d1.get("documents", [])), "sources": d1.get("sources", []),
                             "queries": d1.get("queries", []), "candidates_seen": d1.get("candidates_seen", 0),
                             "mode": d1.get("mode", "quick"), "catalog_matches": d1.get("catalog_matches"),
                             "full_texts": d1.get("full_texts", 0),
                             "subquestions": [q["question"] for q in d1.get("subquestions", [])]}
    if "acquire_experts" in ctx.deps:
        d2 = ctx.deps["acquire_experts"]
        dims["experts"] = {"experts": [{k: x.get(k) for k in ("name", "h_index", "institution", "openalex_id")}
                                       for x in d2.get("experts", [])],
                           "documents": len(d2.get("documents", [])), "note": d2.get("note")}
    readings = [v for k, v in sorted(ctx.deps.items()) if k.startswith("extract")]
    if readings:
        rescued = set((ctx.deps.get("extract_recovery") or {}).get("recovered", []))
        planned = {k: v for k, v in ctx.deps.items() if k.startswith("extract") and k != "extract_recovery"}
        errors = [v["llm_error"][:300] for k, v in sorted(planned.items()) if v.get("llm_error") and k not in rescued]
        failed = len(errors)
        dims["llm"] = {"model": next((x["model"] for x in readings if x.get("model")), None),
                       "provider": next((x["provider"] for x in readings if x.get("provider")), None),
                       "error": errors[0] if errors else None,
                       "proposed": sum(x.get("proposed", 0) for x in readings), "accepted": sum(x.get("accepted", 0) for x in readings),
                       "unanswered": " ".join(x["unanswered"] for x in readings if x.get("unanswered"))[:2000],
                       "readings": sum(bool(x.get("chunks_sent")) for x in planned.values()), "readings_failed": failed,
                       "fragments_read": sum(x.get("chunks_sent", 0) for x in readings),
                       "dates_removed": sum(x.get("undated", 0) for x in readings)}
        if failed and len(planned) > 1:
            limitations.append(f"{failed} de las lecturas previstas no se completaron: la cronología puede tener lagunas.")
    dims["operations"] = {k: {a: b for a, b in v.items() if a not in ("_usage", "claim_ids", "found", "blocked_evidence")}
                          for k in ("route", "bridge", "supervise", "extract_recovery", "licenses", "identifiers") if (v := ctx.deps.get(k))}
    council = assemble(ctx, pclaims)
    if council and any(m.code in CLINICAL for m in council.members):
        limitations.append("Trata de salud física o mental: es información académica, no un diagnóstico ni un consejo clínico. "
                           "Ante un problema personal, consulta a un profesional sanitario; si hay riesgo inmediato, a los servicios de emergencia.")
    packet = KnowledgePacket(
        run_id=ctx.run_id, question=run["prompt"], topic=(run["intent"] or {}).get("topic"),
        generated_at=datetime.now(UTC).isoformat(), claims=pclaims, excluded_claims=ver["rejected"] + retracted_out,
        bibliography=entries, bibliography_metrics=bib["metrics"], dimensions=dims,
        uncertainties=ctx.deps["cross_examine"]["uncertainties"],
        limitations=limitations,
        coverage={"by_era": ctx.deps["analyze"]["coverage_by_era"], "gaps": ctx.deps["analyze"]["gaps"]},
        answer=_answer(ctx, run["prompt"], claims, {c.id for c in pclaims}), council=council, studio=build_studio(ctx, pclaims))
    packet.sha256 = packet_hash(packet)
    return {"knowledge_packet": packet.model_dump()}
