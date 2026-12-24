"""Agentes que cuidan la investigación por dentro: Jano (#4), Argos (#3), Fénix (#6), Puente (#9), Lex (#10), Cifra (#11) y Lince (#38).

Trabajan con reglas, sin IA. Un fallo suyo queda en la traza y nunca detiene la investigación.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import wraps
from typing import Any

from ...config import get_settings
from ...connectors.registry import CONNECTORS, sources_for
from ...db import service_tx
from ...evidence.service import get_claims
from ...library.embeddings import _norm
from ...providers import llm, ollama
from .. import council
from ..context import AgentContext
from ..registry import BY_CODE


def never_fatal(agent: Callable[[AgentContext], dict[str, Any]]) -> Callable[[AgentContext], dict[str, Any]]:
    """Para los agentes que añaden valor pero no son imprescindibles: un error suyo no echa a perder lo ya leído y pagado."""
    @wraps(agent)
    def run(ctx: AgentContext) -> dict[str, Any]:
        try:
            return agent(ctx)
        except Exception as e:  # noqa: BLE001 — queda en la traza y el resultado sale sin esta parte
            ctx.log(f"{BY_CODE[ctx.agent_code].label}: error inesperado, se omite ({type(e).__name__}: {e})", level="error")
            return {}
    return run


# ------------------------------------------------------------------ Jano: qué modelo trabaja
@never_fatal
def model_router(ctx: AgentContext) -> dict[str, Any]:
    """Decide una sola vez. Si el modelo local no responde y Gemini puede sustituirlo, ninguna tarea pierde tiempo intentándolo."""
    ctx.tool("providers.list")
    prefs = ctx.task_input.get("preferences") or {}
    deep, asked = prefs.get("search_mode") == "deep", prefs.get("engine")
    out = {**llm.label(deep, asked), "engine": None, "reason": "Investigación profunda: siempre Gemini" if deep else ""}
    if out["provider"] == "ollama":
        ready, why = ollama.status()
        if ready:
            out.update(model=ready, reason="Modelo local disponible")
        elif asked != "ollama" and llm.configured(engine="gemini") and get_settings().ollama_fallback_gemini:
            out.update(llm.label(engine="gemini"), engine="gemini", reason=f"El modelo local no está disponible: {why}")
        else:
            out["reason"] = why
    if out["provider"] == "none":
        out["reason"] = "No hay ningún modelo configurado: se trabaja solo con la biblioteca"
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {out['provider']} {out['model'] or ''}. {out['reason']}".strip())
    return out


# ------------------------------------------------------------------ Puente: qué bibliotecas responden hoy
def wanted_sources(topic: str | None, specialists: list[str]) -> list[str]:
    s = get_settings()
    return list(dict.fromkeys([*sources_for(topic, s.connectors_enabled, council.sources(specialists)), *(x for x in s.bridge_libraries if x in s.libraries)]))


@never_fatal
def repository_connector(ctx: AgentContext) -> dict[str, Any]:
    """Llama a la puerta de cada catálogo antes de la búsqueda: los que no contestan no hacen esperar a nadie."""
    ctx.tool("connectors.query")
    specialists = ctx.task_input.get("council") or []
    wanted = wanted_sources(ctx.task_input.get("topic"), specialists)
    probe = council.discipline(specialists[0]).vocabulary[0] if specialists else "history"

    def knock(name: str) -> dict[str, Any]:
        started = time.monotonic()
        rep = CONNECTORS[name]().search(probe, limit=1)
        return {"library": name, "ok": rep.ok, "error": rep.error, "seconds": round(time.monotonic() - started, 2)}
    with ThreadPoolExecutor(max_workers=max(1, len(wanted))) as pool:
        checked = list(pool.map(knock, wanted))
    up = [c["library"] for c in checked if c["ok"]]
    down = [f"{c['library']} ({c['error']})" for c in checked if not c["ok"]]
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: responden {', '.join(up) or 'ninguna'}" + (f"; no responden {'; '.join(down)}" if down else ""),
            level="warning" if down else "info")
    return {"sources": up or wanted, "checked": checked}       # si ninguna contesta, que la búsqueda lo confirme y lo explique


# ------------------------------------------------------------------ Argos y Fénix: lecturas que fallan
# Lo que puede arreglarse solo con esperar. Una clave mala o un presupuesto agotado no mejoran por insistir.
_PASSING = re.compile(r"temporalmente|l[ií]mite de peticiones|no se pudo contactar|no devolvi[oó]|JSON no v[aá]lido", re.I)
RECOVERY_PAUSE_S = 20.0
MAX_RECOVERIES = 3


@never_fatal
def execution_supervisor(ctx: AgentContext) -> dict[str, Any]:
    readings = {k: v for k, v in ctx.deps.items() if k.startswith("extract")}
    failed = {k: str(v["llm_error"]) for k, v in sorted(readings.items()) if v.get("llm_error") and not v.get("accepted")}
    again = [k for k, why in failed.items() if _PASSING.search(why)][:MAX_RECOVERIES]
    with service_tx() as conn:
        run = conn.execute("select budget_usd, spent_usd from public.harness_runs where id=%s", (ctx.run_id,)).fetchone()
    left = float(run["budget_usd"] - run["spent_usd"])
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(readings) - len(failed)} de {len(readings)} lecturas completas"
            + (f"; {len(again)} se repetirán" if again else "") + f". Quedan {left:.2f} USD", level="warning" if failed else "info")
    return {"readings": len(readings), "failed": failed, "retry": again, "budget_left_usd": round(left, 4)}


@never_fatal
def failure_recovery(ctx: AgentContext) -> dict[str, Any]:
    """Repite, tras una pausa, solo las lecturas caídas por un fallo pasajero. El especialista es el mismo que debía hacerlas."""
    from .extraction import area_specialist
    keys = (ctx.deps.get("supervise") or {}).get("retry") or []
    if not keys:
        return {"recovered": [], "claim_ids": []}
    with service_tx() as conn:
        tasks = conn.execute("select task_key, agent_code, input from public.harness_tasks where run_id=%s and task_key = any(%s) order by task_key",
                             (ctx.run_id, keys)).fetchall()
    time.sleep(RECOVERY_PAUSE_S)
    recovered, claims, usage, found = [], [], [], {}
    total = {"proposed": 0, "accepted": 0, "chunks_sent": 0, "undated": 0}
    for t in tasks:
        out = area_specialist(replace(ctx, agent_code=t["agent_code"], task_input=t["input"]))
        usage += out.get("_usage", [])
        if out.get("llm_error") and not out.get("accepted"):
            continue
        recovered.append(t["task_key"])
        claims += out["claim_ids"]
        found[t["agent_code"]] = found.get(t["agent_code"], 0) + out["accepted"]
        for k in total:
            total[k] += out.get(k) or 0
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(recovered)} de {len(tasks)} lecturas recuperadas")
    return {"recovered": recovered, "claim_ids": claims, "found": found, **total, "_usage": usage}


# ------------------------------------------------------------------ Lex: qué permite cada licencia
MAX_EXCERPT_WORDS = 80          # un extracto más largo deja de ser una cita


@never_fatal
def license_analyst(ctx: AgentContext) -> dict[str, Any]:
    ctx.tool("licenses.read")
    with ctx.as_owner() as conn:
        claims = get_claims(conn, ctx.deps["verify"]["verified_claim_ids"])
        licenses = {r["code"]: r for r in conn.execute("select * from public.licenses").fetchall()}
    return review_licenses(claims, licenses)


def review_licenses(claims: list[dict[str, Any]], licenses: dict[str, dict[str, Any]]) -> dict[str, Any]:
    works: dict[str, set[str]] = {}
    blocked, long_ = [], 0
    for c in claims:
        for e in c["evidence"]:
            lic = licenses.get(e["license_code"])
            works.setdefault(lic["name"] if lic else "Sin licencia registrada", set()).add(str(e["document_id"]))
            if not lic or not lic["allows_excerpt"]:
                blocked.append(e["id"])
            elif not lic["allows_full_text"] and len(e["exact_fragment"].split()) > MAX_EXCERPT_WORDS:
                long_ += 1
    return {"works_by_license": {k: len(v) for k, v in sorted(works.items())}, "blocked_evidence": blocked, "long_excerpts": long_}


# ------------------------------------------------------------------ Cifra: una obra, un identificador
def doi(raw: str | None) -> str | None:
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", (raw or "").strip(), flags=re.I).rstrip(".,;)").lower()
    return d if re.fullmatch(r"10\.\d{4,9}/\S+", d) else None


def isbn13(raw: str | None) -> str | None:
    """ISBN-10 o 13 comprobado con su dígito de control, en su forma de 13."""
    d = re.sub(r"[\s-]", "", raw or "").upper()
    if re.fullmatch(r"\d{9}[\dX]", d):
        if sum((10 - i) * (10 if x == "X" else int(x)) for i, x in enumerate(d)) % 11:
            return None
        body = "978" + d[:9]
        return body + str(-sum(int(x) * (3 if i % 2 else 1) for i, x in enumerate(body)) % 10)
    if re.fullmatch(r"97[89]\d{10}", d) and not sum(int(x) * (3 if i % 2 else 1) for i, x in enumerate(d)) % 10:
        return d
    return None


@never_fatal
def identifier_normalizer(ctx: AgentContext) -> dict[str, Any]:
    out = same_works((ctx.deps.get("bibliography") or {}).get("entries", []))
    if out["same_work"]:
        ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(out['same_work'])} obras aparecen con más de una referencia")
    return out


def same_works(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Borrador y artículo publicado son la misma obra: contarlos como dos fuentes independientes engaña."""
    groups: dict[tuple[str, str], list[int]] = {}
    invalid = []
    for e in entries:
        if e.get("doi") and not doi(e["doi"]):
            invalid.append(e["key"])
        words = _norm(e["title"])
        first = (_norm((e.get("authors") or [""])[0].split(",")[0]) or [""])[-1]
        # Títulos cortos («Genesis», «Introduction») se repiten entre obras distintas
        key = (" ".join(words), first) if len(e["title"].split()) >= 4 else (f"#{e['key']}", "")
        groups.setdefault(key, []).append(e["key"])
    return {"distinct_works": len(groups), "same_work": [k for k in groups.values() if len(k) > 1], "invalid_doi": invalid}


# ------------------------------------------------------------------ Lince: qué se verá mal
@never_fatal
def visual_auditor(ctx: AgentContext) -> dict[str, Any]:
    issues = look(ctx.deps["package"]["knowledge_packet"], ctx.deps["render"]["experience_spec"])
    for i in issues:
        ctx.log(f"{BY_CODE[ctx.agent_code].label}: {i}", level="warning")
    if not issues:
        ctx.log(f"{BY_CODE[ctx.agent_code].label}: nada que se vea mal")
    return {"issues": issues}


def look(packet: dict[str, Any], spec: dict[str, Any]) -> list[str]:
    out = []
    if n := sum(len(c["statement"]) > 400 for c in packet["claims"]):
        out.append(f"{n} hechos pasan de 400 caracteres: cuesta leerlos en un teléfono")
    if n := sum(len(e["title"]) > 90 for e in spec["events"]):
        out.append(f"{n} títulos de la línea de tiempo pasan de 90 caracteres")
    if n := sum(len(s["event_claim_ids"]) > 25 for s in spec["stages"]):
        out.append(f"{n} etapas tienen más de 25 hechos")
    if n := sum(not e["illustration"]["alt"].strip() for e in spec["events"]):
        out.append(f"{n} ilustraciones no tienen descripción para quien no puede verlas")
    studio = packet.get("studio") or {}
    if n := sum(not i["title"].strip() for i in studio.get("images", [])):
        out.append(f"{n} imágenes no tienen descripción")
    spots = [(round(p["lat"], 1), round(p["lon"], 1)) for p in studio.get("atlas", [])]
    if len(spots) != len(set(spots)):
        out.append("Hay lugares tan próximos que algunos no llevan rótulo en el mapa")
    if len(spec["title"]) > 110:
        out.append("El título es demasiado largo")
    return out
