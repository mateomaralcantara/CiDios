"""Familia I — Gobernanza: Intérprete de intención (#1), Planificador DAG (#2), Custodio de presupuesto (#5)."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from typing import Any

from ...config import get_settings
from ...db import service_tx
from ...providers import llm
from .. import budget
from ..context import AgentContext
from ..council import convene, scores
from ..registry import BY_CODE, SPECIALIST_CODES

SUPPORTED_MODALITIES = {"article", "comparison_matrix", "timeline", "gamified_timeline"}

_TOPIC_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("biblia-manuscritos-critica-textual", ("manuscrit", "critica textual", "textos biblicos", "transmision", "transmitier",
                                            "copista", "historia de la biblia", "codice", "papiro", "septuaginta", "qumran",
                                            "mar muerto", "masoret", "vulgata")),
    ("cosmologia-astrofisica", ("cosmolog", "big bang", "universo", "galaxia", "astrofis")),
    ("evolucion-origen-vida", ("evolucion", "darwin", "origen de la vida", "abiogenesis")),
    ("neurociencia-conciencia", ("neurocien", "conciencia", "cerebro")),
    ("filosofia-metafisica", ("metafisic", "argumento cosmologico", "ontologic")),
    ("mal-sufrimiento-libertad-causalidad", ("problema del mal", "sufrimiento", "libre albedrio")),
    ("religiones-del-mundo", ("religiones", "islam", "budis", "hindu")),
    ("ia-mente-conciencia", ("inteligencia artificial", " ia ", "mente artificial")),
    ("teologia-comparada", (" adan ", "genesis", "pecado original", "jesus", "cristo", "trinidad", "teolog", "diluvio", " dios ",
                            "biblia", "biblic", " eden ", "mesias", "mesianic", "profec", "profeta", "promesa", "evangelio")),
]

_MODALITY_KEYWORDS = [
    ("gamified_timeline", ("gamificad", "juego", "misiones", "mision")),
    ("timeline", ("linea de tiempo", "linea temporal", "cronologia", "cronologic", "timeline")),
    ("comparison_matrix", ("compara", "matriz", "perspectivas")),
    ("research_report", ("informe academico", "informe de investigacion")),
    ("atlas", ("atlas",)), ("podcast", ("podcast",)), ("mini_documentary", ("documental",)),
    ("knowledge_graph", ("grafo",)), ("debate", ("debate",)), ("explorable_3d", (" 3d",)),
    ("article", ("articulo", "explica", "que es")),
]

_WANTS = {
    "maps": ("mapa",), "narration": ("narracion", "narrador", "narrada"), "sources": ("fuentes", "citas", "referencias"),
    "quizzes": ("preguntas", "quiz", "test"), "missions": ("mision",), "illustrations": ("ilustr", "imagen"),
    "uncertainties": ("incertidumbre", "dudas"), "positions": ("posiciones", "posturas", "perspectivas"),
    "dates": ("datacion", "fechas", "cronolog"), "evidence": ("evidencia", "pruebas"),
}

# Plan de recuperación por épocas para el área bíblica (subconsultas de la investigación).
_BIBLE_ERAS: list[tuple[str, list[str]]] = [
    ("antiguedad", ["amuletos de plata bendición sacerdotal datación", "papiro Nash Decálogo Shemá",
                    "traducción griega del Pentateuco Septuaginta Alejandría",
                    "manuscritos de Qumrán datación radiocarbono", "gran rollo de Isaías", "pluriformidad textual Segundo Templo",
                    "comunidad de Qumrán esenios debate"]),
    ("papiros_codices", ["papiro P52 Juan datación paleográfica", "papiro P46 cartas paulinas", "papiro P75 Lucas Juan Vaticano",
                         "Códice Sinaítico Nuevo Testamento completo", "Códice Vaticano siglo IV", "Códice Alejandrino"]),
    ("medieval", ["Vulgata Jerónimo traducción del hebreo", "masoretas vocales acentos masora Tiberíades",
                  "Códice de Alepo", "Códice de Leningrado colofón"]),
    ("moderna", ["Biblia de Gutenberg imprenta", "Políglota Complutense Alcalá", "Erasmo Nuevo Testamento griego 1516",
                 "Segunda Biblia Rabínica Bomberg", "Biblia del Oso Casiodoro de Reina", "Textus Receptus Elzevir",
                 "Westcott Hort edición crítica", "Biblia Hebraica Stuttgartensia Quinta", "Nestle-Aland Editio Critica Maior",
                 "descubrimiento manuscritos mar Muerto cuevas", "autógrafo manuscrito original", "reconstruir texto original"]),
]


# El recorrido por épocas solo sirve si se pregunta por la historia de los manuscritos en conjunto, no por uno ni por otro asunto bíblico
_BROAD_HISTORY = re.compile(r"transmi(sion|tier)|historia de la biblia|(historia|linea de tiempo|linea temporal|cronolog\w*)\b.*"
                            r"\b(manuscritos|codices|papiros|textos biblicos)\b")


def _topic(folded: str) -> str | None:
    """El área con más términos en la pregunta (a igualdad, la primera). Una sola palabra suelta no puede decidir una pregunta larga."""
    hits = {slug: sum(k in folded for k in kws) for slug, kws in _TOPIC_KEYWORDS}
    best = max(hits, key=lambda slug: hits[slug])
    return best if hits[best] else None


# Preguntas que piden un recorrido, no un dato: necesitan más fuentes, varias lecturas y otra forma de responder
_WIDE = re.compile(r"cronolog|line?a (de tiempo|temporal|del tiempo)|a lo largo de|a traves de (la historia|los siglos)|\bhistoria de|\brecorrido\b"
                   r"|\bdesde\b.+\bhasta\b|timeline|history of")


def is_wide(prompt: str) -> bool:
    return bool(_WIDE.search(_fold(prompt)))


_GENERIC = {"manuscrito", "manuscritos", "codice", "papiro", "papiros", "datacion", "siglo", "texto", "textual", "original", "nuevo", "testamento",
            "completo", "biblia", "edicion", "critica", "griego", "griega", "hebreo", "traduccion", "descubrimiento", "comunidad", "debate"}


def _matching_queries(prompt: str) -> list[str]:
    """De las búsquedas sobre manuscritos, solo las que nombran algo que aparece en la pregunta («Alepo», «Qumrán»…)."""
    asked = set(_fold(prompt).split()) - _GENERIC
    return [q for _, qs in _BIBLE_ERAS for q in qs
            if any(len(w) >= 4 or re.fullmatch(r"p\d+", w) for w in asked & set(_fold(q).split()))]


def spans_bible_history(prompt: str, topic: str | None) -> bool:
    return topic == "biblia-manuscritos-critica-textual" and bool(_BROAD_HISTORY.search(_fold(prompt)))


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " " + re.sub(r"[^\w-]+", " ", t).strip() + " "


def interpret(prompt: str, preferences: dict[str, Any] | None = None) -> dict[str, Any]:
    prefs = preferences or {}
    f = _fold(prompt)
    topic = _topic(f)
    requested = prefs.get("modality") or next((m for m, kws in _MODALITY_KEYWORDS if any(k in f for k in kws)), "article")
    modality, notes = requested, []
    if requested not in SUPPORTED_MODALITIES:
        modality = "article"
        notes.append(f"La modalidad «{requested}» aún no está implementada en esta versión; se entrega un artículo enciclopédico.")
    wants = sorted(k for k, kws in _WANTS.items() if any(kw in f for kw in kws))
    english = len(re.findall(r"\b(the|and|of|show|history|timeline)\b", prompt.lower()))
    spanish = len(re.findall(r"\b(el|la|de|los|las|y|muéstrame|historia)\b", prompt.lower()))
    ambiguities = []
    if topic is None and not any(scores(f, None).values()):
        ambiguities.append("No se identificó un área de la enciclopedia con contenido; la investigación usará la biblioteca completa.")
    return {
        "topic": topic, "modality": modality, "requested_modality": requested, "wants": wants,
        "language": prefs.get("language") or ("en" if english > spanish else "es"),
        "depth": prefs.get("depth") or ("deep" if any(k in f for k in ("investiga", "academic", "evidencias")) else "standard"),
        "audience": prefs.get("level") or "general",
        "time_scope": "full" if (" desde " in f and " hasta " in f) else "unspecified",
        "academic_mode": bool(prefs.get("academic_mode", False)),
        # La investigación profunda cuesta más tiempo y dinero: solo si se pide expresamente
        "engine": prefs["engine"] if prefs.get("engine") in llm.ENGINES and prefs.get("search_mode") != "deep" else None,
        "search_mode": "deep" if prefs.get("search_mode") == "deep" else "quick",
        "wide": is_wide(prompt),
        "ambiguities": ambiguities, "notes": notes,
    }


def intent_interpreter(ctx: AgentContext) -> dict[str, Any]:
    ctx.tool("intent.classify")
    intent = interpret(ctx.task_input["prompt"], ctx.task_input.get("preferences"))
    for n in intent["notes"] + intent["ambiguities"]:
        ctx.log(n, level="warning")
    return {"intent": intent}


_EXTRAS = ("repository_connector", "execution_supervisor", "failure_recovery", "license_analyst", "identifier_normalizer", "graph_designer",
           "historical_cartographer", "educational_game_designer", "illustration_director", "historical_scriptwriter", "audio_video_producer",
           "accessibility_localization", "final_editorial_auditor", "visual_auditor", "biographer")


def build_plan(intent: dict[str, Any], prompt: str, operational: set[str]) -> dict[str, Any]:
    if spans_bible_history(prompt, intent["topic"]):
        groups = [(name, qs) for name, qs in _BIBLE_ERAS]
    else:
        groups = [("general", _matching_queries(prompt) if intent["topic"] == "biblia-manuscritos-critica-textual" else [])]
    tasks: list[dict[str, Any]] = []
    acq_keys = []
    working = [c for c in _EXTRAS if c in operational]      # imprescindibles no son: si uno está apagado, el resto sigue
    s = get_settings()
    engine, wide = intent.get("engine"), bool(intent.get("wide"))
    deep = intent.get("search_mode") == "deep" and bool(s.connectors_enabled)
    for name, qs in groups:
        key = f"acquire_{name}"
        acq_keys.append(key)
        tasks.append({"key": key, "agent": "universal_librarian", "phase": "ACQUIRING", "depends_on": [],
                      "input": {"queries": qs + ([prompt] if name == groups[0][0] else []), "topic": intent["topic"],
                                # Solo una rama consulta la memoria de investigaciones anteriores
                                **({"question": prompt, "engine": engine, "deep": deep, "language": intent.get("language"), "recall_limit": 60 if intent.get("search_mode") == "deep" else 12}
                                   if name == groups[0][0] else {})},
                      "completion_criteria": "Al menos un fragmento recuperado o ausencia documentada"})
    # Dimensiones 1 (textos publicados) y 2 (expertos) cuando hay repositorios externos habilitados
    council = convene(_fold(prompt), intent["topic"], operational & set(SPECIALIST_CODES), s.council_size)
    seats = [council[i % len(council)] for i in range(s.deep_batches)] if council else []       # a quién toca cada lectura
    if s.connectors_enabled:
        if "repository_connector" in working:
            tasks.append({"key": "bridge", "agent": "repository_connector", "phase": "ACQUIRING", "depends_on": [],
                          "input": {"topic": intent["topic"], "council": council if deep else council[:1]}, "completion_criteria": BY_CODE["repository_connector"].mission})
        tasks.append({"key": "acquire_published", "agent": "bibliographic_discoverer", "phase": "ACQUIRING",
                      "depends_on": ["bridge"] if "repository_connector" in working else [],
                      "input": {"mode": "deep" if deep else "published", "engine": engine, "question": prompt, "topic": intent["topic"], "wide": wide,
                                "council": council if deep else council[:1], "seats": seats if deep else []},
                      "completion_criteria": "Obras publicadas del área incorporadas con procedencia, o ausencia documentada"})
        acq_keys.append("acquire_published")
        if "openalex" in s.connectors_enabled:
            tasks.append({"key": "acquire_experts", "agent": "bibliographic_discoverer", "phase": "ACQUIRING",
                          "depends_on": ["acquire_published"], "input": {"mode": "experts", "question": prompt, "topic": intent["topic"]},
                          "completion_criteria": "Obras revisadas por pares de autores expertos (índice h ≥ umbral), o ausencia documentada"})
            acq_keys.append("acquire_experts")
    analysis_deps = list(acq_keys)
    has_llm = llm.configured(deep, engine) and bool(council)
    specialist = council[0] if council else None         # quien dirige: el único que lee en la rápida
    if has_llm and deep:
        # Una tarea por lote: se leen en paralelo y un reinicio no obliga a repetir (ni a pagar) los ya leídos
        for i in range(1, s.deep_batches + 1):
            key = f"extract_{i:02d}"
            tasks.append({"key": key, "agent": seats[i - 1], "phase": "ANALYZING", "depends_on": list(acq_keys),
                          "input": {"question": prompt, "topic": intent["topic"], "batch": i, "batches": s.deep_batches, "seats": seats, "optional": True},
                          "completion_criteria": f"Lectura {i}, a cargo de {BY_CODE[seats[i - 1]].label}: hechos con citas literales y fechas comprobadas en el texto"})
            analysis_deps.append(key)
    elif has_llm:
        tasks.append({"key": "extract", "agent": specialist, "phase": "ANALYZING", "depends_on": list(acq_keys),
                      "input": {"question": prompt, "topic": intent["topic"], "engine": engine, "wide": wide},
                      "completion_criteria": "Afirmaciones propuestas con citas literales verificadas"})
        analysis_deps.append("extract")
    if has_llm and {"execution_supervisor", "failure_recovery"} <= set(working):
        tasks += [{"key": "supervise", "agent": "execution_supervisor", "phase": "ANALYZING", "depends_on": [k for k in analysis_deps if k.startswith("extract")],
                   "input": {}, "completion_criteria": BY_CODE["execution_supervisor"].mission},
                  {"key": "extract_recovery", "agent": "failure_recovery", "phase": "ANALYZING", "depends_on": [*acq_keys, "supervise"],
                   "input": {"question": prompt, "optional": True}, "completion_criteria": BY_CODE["failure_recovery"].mission}]
        analysis_deps.append("extract_recovery")
    # El Consejo delibera después de verificar: dos críticas independientes y una presidencia que las reúne
    critics = [c for c in ("methodological_skeptic", "logic_analyst", "hypothesis_advocate") if c in operational] if has_llm and deep else []
    chair = ["council_chair"] if has_llm and deep and "council_chair" in operational else []
    auditor = ["impartiality_auditor"] if "impartiality_auditor" in operational else []
    keys_of = {"methodological_skeptic": "council_skeptic", "logic_analyst": "council_logic", "hypothesis_advocate": "council_advocate", "council_chair": "council_chair",
               "impartiality_auditor": "council_balance"}
    checked = ["verify", "bibliography"]
    deliberation = [{"key": keys_of[c], "agent": c, "phase": "VERIFYING", "depends_on": checked + (
                         [keys_of[x] for x in critics] if c == "council_chair" else []),
                     "input": {"question": prompt, "council": council if deep else council[:1], "optional": True},
                     "completion_criteria": BY_CODE[c].mission} for c in critics + chair + auditor]
    base, ai = {"question": prompt, "wide": wide, "ai": has_llm and deep, "lookup": bool(s.connectors_enabled), "optional": True}, has_llm and deep
    said = [k for k, on in (("answer", has_llm), ("council_chair", bool(chair))) if on]
    workshop: list[dict[str, Any]] = []

    def add(key: str, agent: str, needs: list[str], when: bool = True) -> None:
        ready = {t["key"] for t in workshop}
        if when and agent in working:
            workshop.append({"key": key, "agent": agent, "phase": "VERIFYING", "input": base, "completion_criteria": BY_CODE[agent].mission,
                             "depends_on": checked + [n for n in needs if n in said or n in ready]})
    add("licenses", "license_analyst", [])
    add("identifiers", "identifier_normalizer", [])
    add("studio_graph", "graph_designer", [])
    add("studio_atlas", "historical_cartographer", [])
    add("studio_games", "educational_game_designer", [])
    add("studio_images", "illustration_director", ["studio_atlas"], bool(s.connectors_enabled) and s.free_images)
    add("studio_story", "historical_scriptwriter", ["council_chair"], ai)
    lookup = bool(s.connectors_enabled) and s.biography_lookup
    add("studio_people", "biographer", [], ai or lookup)
    add("studio_audio", "audio_video_producer", ["studio_story", "council_chair"])
    add("studio_language", "accessibility_localization", ["answer", "council_chair"])
    add("studio_review", "final_editorial_auditor", ["answer", "council_chair"])
    deliberation += workshop
    extra_package_deps = [k for k in analysis_deps if k in ("acquire_published", "acquire_experts") or k.startswith("extract")] + [
        t["key"] for t in tasks if t["key"] in ("bridge", "supervise")]
    tasks += [
        {"key": "analyze", "agent": "consensus_analyst", "phase": "ANALYZING", "depends_on": analysis_deps,
         "input": {"mode": "analyze", "topic": intent["topic"]},
         "completion_criteria": "Afirmaciones candidatas agrupadas y cobertura temporal evaluada"},
        {"key": "cross_examine", "agent": "consensus_analyst", "phase": "CROSS_EXAMINING", "depends_on": ["analyze"],
         "input": {"mode": "cross_examine"},
         "completion_criteria": "Cada afirmación con balance de evidencia, perspectivas e incertidumbres"},
        {"key": "verify", "agent": "citation_verifier", "phase": "VERIFYING", "depends_on": ["cross_examine"],
         "input": {"mode": "verify"}, "completion_criteria": "Toda cita comprobada literalmente contra su fuente"},
        {"key": "bibliography", "agent": "provenance_auditor", "phase": "VERIFYING", "depends_on": ["verify"],
         "input": {"max_resolve": 100} if deep else {},
         "completion_criteria": "Cada evidencia con referencia numerada, DOI resueltos y obras retractadas excluidas"},
        *([{"key": "answer", "agent": specialist, "phase": "VERIFYING", "depends_on": ["verify", "bibliography"],
            "input": {"mode": "answer", "question": prompt, "deep": deep, "engine": engine, "optional": True},
            "completion_criteria": "Dato exacto según la ciencia, con cada cifra comprobada en las afirmaciones, o su ausencia declarada"}]
          if has_llm else []),
        *deliberation,
        {"key": "package", "agent": "citation_verifier", "phase": "PACKAGING",
         "depends_on": ["verify", "cross_examine", "analyze", "bibliography"] + extra_package_deps + (["answer"] if has_llm else [])
                       + [t["key"] for t in deliberation],
         "input": {"mode": "package"}, "completion_criteria": "KnowledgePacket con hash de integridad"},
    ]
    renderer = "timeline_director" if intent["modality"] in ("timeline", "gamified_timeline") else "pedagogical_architect"
    tasks += [
        {"key": "render", "agent": renderer, "phase": "RENDERING", "depends_on": ["package"],
         "input": {"modality": intent["modality"], "gamified": intent["modality"] == "gamified_timeline"},
         "completion_criteria": "ExperienceSpec que solo referencia afirmaciones del paquete"},
        *([{"key": "look", "agent": "visual_auditor", "phase": "QA", "depends_on": ["render", "package"], "input": {},
            "completion_criteria": BY_CODE["visual_auditor"].mission}] if "visual_auditor" in working else []),
        {"key": "qa", "agent": "contract_validator", "phase": "QA", "depends_on": ["render", "package"], "input": {},
         "completion_criteria": "Todas las comprobaciones de contrato superadas"},
    ]
    missing = sorted({t["agent"] for t in tasks} - operational)
    if missing:
        raise RuntimeError(f"El plan requiere agentes no operativos o deshabilitados: {missing}")
    return {"tasks": tasks, "renderer": renderer, "parallel_groups": [acq_keys], "council": council if deep and has_llm else council[:1] if has_llm else []}


def dag_planner(ctx: AgentContext) -> dict[str, Any]:
    ctx.tool("plan.build")
    intent = {**ctx.deps["intent"]["intent"]}
    route = ctx.deps.get("route") or {}
    intent["engine"] = intent.get("engine") or route.get("engine")       # Jano solo cambia de modelo si el previsto no responde
    with service_tx() as conn:
        operational = {r["code"] for r in conn.execute(
            "select code from public.agent_definitions where status='operational' and enabled").fetchall()}
    plan = build_plan(intent, ctx.task_input["prompt"], operational)
    if route:
        next(t for t in plan["tasks"] if t["key"] == "package")["depends_on"].append("route")      # el resultado dice qué modelo se usó y por qué
    ctx.log(f"Plan con {len(plan['tasks'])} tareas; adquisición paralela en {len(plan['parallel_groups'][0])} ramas")
    if plan["council"]:
        ctx.log(("El Consejo se reúne: " if len(plan["council"]) > 1 else "Investiga ") + ", ".join(BY_CODE[c].label for c in plan["council"]))
    return {"plan": plan}


def budget_custodian(ctx: AgentContext) -> dict[str, Any]:
    ctx.tool("budget.read")
    plan = ctx.deps["plan"]["plan"]
    with service_tx() as conn:
        costs = {r["code"]: Decimal(r["unit_cost_usd"]) for r in conn.execute(
            "select code, unit_cost_usd from public.agent_definitions").fetchall()}
        paid = [t for t in plan["tasks"] if t["input"].get("ai", True)]         # sin IA, el agente no gasta
        estimate = sum((costs.get(t["agent"], Decimal(0)) for t in paid), Decimal(0))
        run = conn.execute("select * from public.harness_runs where id=%s", (ctx.run_id,)).fetchone()
        threshold = budget.approval_threshold(conn)
        ctx.tool("budget.reserve")
        budget.record(conn, run_id=ctx.run_id, user_id=ctx.owner_id, agent_code=None, kind="estimate", amount=estimate,
                      note="Estimación del plan completo")
        conn.execute("update public.harness_runs set estimated_usd=%s where id=%s", (estimate, ctx.run_id))
    # La deliberación se omite si no queda dinero: no puede impedir una investigación que sí cabe en el presupuesto
    needed = estimate - sum((costs.get(t["agent"], Decimal(0)) for t in paid if t["key"].startswith(("council_", "studio_", "extract_recovery"))), Decimal(0))
    within = Decimal(run["spent_usd"]) + needed <= Decimal(run["budget_usd"])
    requires_approval = estimate > threshold and run["approved_at"] is None
    return {"estimate_usd": str(estimate), "needed_usd": str(needed), "budget_usd": str(run["budget_usd"]), "within_budget": within,
            "requires_approval": requires_approval, "auto_approve_below_usd": str(threshold)}
