"""El taller: convierte hechos verificados en relaciones (Nexo #34), mapa (Atlas #33), juegos (Dédalo #32), imágenes con procedencia
(Iris #35) y una presentación narrada (Orfeo #36). Sin IA: solo ordena, cuenta y dibuja lo que las afirmaciones ya dicen."""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Any

import httpx

from ...connectors.base import strip_markup
from ...evidence.service import get_claims
from ...net import http_client, patient_get
from ..context import AgentContext
from ..registry import BY_CODE
from .answer import NOT_SCIENCE
from .operations import never_fatal

CAP = r"[A-ZÁÉÍÓÚÑ][\wáéíóúñü’'-]+"
_NAME = re.compile(rf"{CAP}(?:\s+(?:(?:de|del|de la|de los|y)\s+)?{CAP})*")
# Palabras que empiezan frase o son demasiado generales para unir ideas
_COMMON = {"el", "la", "los", "las", "un", "una", "en", "se", "no", "según", "su", "sus", "este", "esta", "estos", "estas", "es", "hay", "por", "para", "con",
           "al", "del", "lo", "si", "aunque", "como", "cuando", "desde", "entre", "sobre", "tras", "muchos", "algunos", "algunas", "varios", "otros", "ambos",
           "a", "e", "o", "y", "pero", "también", "más", "existe", "existen", "hubo", "durante", "hasta", "sin", "cada", "todo", "todos", "tanto", "ningún"}
MAX_NODES, MAX_EDGES = 18, 40


@lru_cache
def places() -> list[dict[str, Any]]:
    return json.loads((Path(__file__).parents[1] / "data" / "places.json").read_text(encoding="utf-8"))


def verified(ctx: AgentContext) -> list[dict[str, Any]]:
    ctx.tool("evidence.read")
    gone = {x["evidence_id"] for x in (ctx.deps.get("bibliography") or {}).get("excluded_evidence", [])}
    with ctx.as_owner() as conn:
        claims = get_claims(conn, ctx.deps["verify"]["verified_claim_ids"])
    return [c for c in claims if any(e["stance"] == "supports" and e["id"] not in gone for e in c["evidence"])]


def find_places(text: str) -> list[dict[str, Any]]:
    out = []
    for p in places():
        for name in (p["name"], *p["aliases"]):
            for m in re.finditer(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text):
                # «Agustín de Hipona» o «Códice Vaticano» nombran a una persona o una cosa, no un sitio donde ocurriera algo
                before = re.search(rf"({CAP})\s+(?:de|of|da|di)\s+$|({CAP})\s+$", text[:m.start()])
                if not before or (before[2] or "").lower() in _COMMON:
                    out.append(p)
                    break
            if out and out[-1] is p:
                break
    return out


# ------------------------------------------------------------------ Atlas
def atlas(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    points: dict[str, dict[str, Any]] = {}
    for c in claims:
        attrs = c.get("place_attrs") or {}
        here = [{"name": c["place_name"], "lat": attrs["lat"], "lon": attrs["lon"]}] if c.get("place_name") and attrs.get("lat") is not None else []
        # «Qumrán» y «Qumrán (mar Muerto)» son el mismo punto
        here += [p for p in find_places(c["statement"]) if not any(p["name"] in h["name"] for h in here)]
        for p in here:
            points.setdefault(p["name"], {"name": p["name"], "lat": p["lat"], "lon": p["lon"], "claim_ids": []})["claim_ids"].append(c["id"])
    for name in sorted(points, key=len):
        longer = next((n for n in points if n != name and name in n), None)
        if longer:
            points[longer]["claim_ids"] += [i for i in points.pop(name)["claim_ids"] if i not in points[longer]["claim_ids"]]
    return sorted(points.values(), key=lambda p: (-len(p["claim_ids"]), p["name"]))[:30]


@never_fatal
def historical_cartographer(ctx: AgentContext) -> dict[str, Any]:
    out = atlas(verified(ctx))
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(out)} lugares en el mapa")
    return {"atlas": out}


# ------------------------------------------------------------------ Nexo
def names_in(statement: str) -> set[str]:
    out = set()
    for m in _NAME.finditer(statement):
        words = m[0].split()
        starts = m.start() == 0 or statement[:m.start()].rstrip()[-1:] in ".!?:¿¡«\""
        if starts and words[0].lower() in _COMMON:
            words = words[1:]
            starts = False
            while words and not words[0][0].isupper():
                words = words[1:]
        # Una sola palabra al empezar la frase puede ser un sustantivo corriente en mayúscula por estar ahí
        if words and not re.fullmatch(r"[IVXLCDM]+", words[0]) and not (starts and len(words) == 1 and not find_places(words[0])) and len(words[0]) > 2:
            out.add(" ".join(words))
    return out


def graph(claims: list[dict[str, Any]]) -> dict[str, Any]:
    """Une nombres que aparecen en el mismo hecho. La línea significa «se mencionan juntos», no que uno cause al otro."""
    where: dict[str, list[str]] = {}
    per_claim = [(c["id"], names_in(c["statement"])) for c in claims]
    known = {n for _, names in per_claim for n in names}
    for cid, names in per_claim:
        text = next(c["statement"] for c in claims if c["id"] == cid)
        for n in names | {k for k in known if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text)}:
            where.setdefault(n, []).append(cid)
    top = sorted((n for n in where if len(where[n]) >= 2), key=lambda n: (-len(where[n]), n))[:MAX_NODES]
    edges = [{"a": a, "b": b, "claim_ids": both} for a, b in combinations(sorted(top), 2) if (both := [c for c in where[a] if c in where[b]])
             and a not in b and b not in a]
    edges = sorted(edges, key=lambda e: (-len(e["claim_ids"]), e["a"], e["b"]))[:MAX_EDGES]
    linked = {x for e in edges for x in (e["a"], e["b"])}
    located = {p["name"] for p in places()} | {a for p in places() for a in p["aliases"]}
    nodes = [{"id": n, "kind": "lugar" if n in located else "nombre", "claim_ids": where[n]} for n in top if n in linked]
    return {"nodes": nodes, "edges": edges} if len(nodes) >= 3 else {"nodes": [], "edges": []}


@never_fatal
def graph_designer(ctx: AgentContext) -> dict[str, Any]:
    out = graph(verified(ctx))
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(out['nodes'])} nombres y {len(out['edges'])} relaciones")
    return {"graph": out}


# ------------------------------------------------------------------ Dédalo
def _mixed(items: list[Any], seed: str) -> list[Any]:
    return sorted(items, key=lambda x: hashlib.sha256(f"{seed}{x}".encode()).hexdigest())


def _group(category: str) -> str:
    return "Ciencia e historia" if category not in NOT_SCIENCE else "Filosofía" if category == "philosophical_argument" else "Religión y teología"


def games(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    dated: dict[int, dict[str, Any]] = {}
    for c in sorted(claims, key=lambda c: c["slug"]):
        if c["date_start"] is not None and c["is_event"]:
            dated.setdefault(c["date_start"], c)
    if len(dated) >= 4:
        years = sorted(dated)
        chosen = [dated[years[round(i * (len(years) - 1) / (min(6, len(years)) - 1))]] for i in range(min(6, len(years)))]
        items = [{"text": c["statement"], "claim_id": c["id"], "answer": str(i + 1)} for i, c in enumerate(chosen)]
        # Si la frase dice el año, ordenar no tiene gracia
        items = [{**x, "text": re.sub(r"\b\d{3,4}\b|(?<=siglo )[IVX]+\b|(?<=siglos )[IVX]+\b|(?<=del )[IVX]+\b", "····", x["text"])} for x in items]
        out.append({"id": "orden", "title": "Ponlos en orden", "instructions": "Da a cada hecho su puesto, del más antiguo al más reciente.",
                    "options": [str(i + 1) for i in range(len(items))], "items": _mixed(items, "orden")})
    groups: dict[str, list[dict[str, Any]]] = {}
    for c in sorted(claims, key=lambda c: c["slug"]):
        groups.setdefault(_group(c["category"]), []).append(c)
    if len(groups) >= 2:
        items = [{"text": c["statement"], "claim_id": c["id"], "answer": g} for g, cs in groups.items() for c in cs[:3]]
        out.append({"id": "tipo", "title": "¿De qué clase es?", "instructions": "Un dato, un argumento y una creencia no se comprueban igual. Clasifica cada frase.",
                    "options": sorted(groups), "items": _mixed(items, "tipo")})
    quotes: dict[str, dict[str, Any]] = {}
    for c in sorted(claims, key=lambda c: c["slug"]):
        e = next((e for e in c["evidence"] if e["stance"] == "supports"), None)
        if e and len(e["document_title"]) <= 140:
            quotes.setdefault(e["document_title"], {"text": f"«{e['exact_fragment'][:220]}»", "claim_id": c["id"], "answer": e["document_title"]})
    if len(quotes) >= 3:
        picked = [quotes[t] for t in _mixed(list(quotes), "obra")[:4]]
        out.append({"id": "obra", "title": "¿Qué obra lo dice?", "instructions": "Une cada cita literal con la obra de la que sale.",
                    "options": sorted(q["answer"] for q in picked), "items": _mixed(picked, "cita")})
    return out


@never_fatal
def educational_game_designer(ctx: AgentContext) -> dict[str, Any]:
    out = games(verified(ctx))
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(out)} juegos")
    return {"games": out}


# ------------------------------------------------------------------ Iris
COMMONS = "https://commons.wikimedia.org/w/api.php"
_FREE = re.compile(r"^(cc0|public domain|pd\b|cc by(-sa)? \d)", re.I)      # sin NC ni ND
MAX_IMAGES = 4


def free_image(page: dict[str, Any], subject: str, names: list[str]) -> dict[str, Any] | None:
    info = (page.get("imageinfo") or [{}])[0]
    meta = {k: strip_markup(str((v or {}).get("value") or "")) or "" for k, v in (info.get("extmetadata") or {}).items()}
    url, title = info.get("thumburl") or "", re.sub(r"^\w+:|\.\w{3,4}$", "", page.get("title") or "").replace("_", " ").strip()
    license_ = meta.get("LicenseShortName", "")
    if (info.get("mime") not in ("image/jpeg", "image/png") or not url.startswith("https://upload.wikimedia.org/") or not _FREE.match(license_)
            or not any(n.lower() in title.lower() for n in names)):        # el nombre del archivo debe nombrar el lugar
        return None
    return {"url": url, "page_url": info.get("descriptionurl") or "", "title": title[:160], "author": (meta.get("Artist") or "Autoría no indicada")[:120],
            "license": license_[:60], "license_url": meta.get("LicenseUrl", "") if meta.get("LicenseUrl", "").startswith("http") else "", "subject": subject}


@never_fatal
def illustration_director(ctx: AgentContext) -> dict[str, Any]:
    """Fotografías libres de los lugares del mapa. Solo lugares: buscar personas por su nombre traería a quien no es."""
    ctx.tool("connectors.query")
    spots = (ctx.deps.get("studio_atlas") or {}).get("atlas") or []
    alias = {p["name"]: [p["name"], *p["aliases"]] for p in places()}
    out = []
    with http_client() as client:
        for p in spots[:MAX_IMAGES]:
            names = alias.get(p["name"], [p["name"]])
            try:
                r = patient_get(client, COMMONS, {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 10,
                                                "gsrsearch": f'filetype:bitmap intitle:"{names[1] if len(names) > 1 else names[0]}"', "prop": "imageinfo",
                                                "iiprop": "url|mime|extmetadata", "iiurlwidth": 640})
                r.raise_for_status()
                pages = sorted(((r.json().get("query") or {}).get("pages") or {}).values(), key=lambda x: x.get("index", 99))
            except (httpx.HTTPError, ValueError) as e:
                ctx.log(f"{BY_CODE[ctx.agent_code].label}: Wikimedia Commons no responde ({type(e).__name__})", level="warning")
                break
            image = next((i for x in pages if (i := free_image(x, p["name"], names))), None)
            if image:
                out.append({**image, "claim_ids": p["claim_ids"]})
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(out)} imágenes libres")
    return {"images": out}


# ------------------------------------------------------------------ Orfeo
MAX_SEGMENTS = 14


def script(question: str, claims: list[dict[str, Any]], story: dict[str, Any] | None, conclusion: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Guion de la presentación narrada. Usa el relato de Calíope si lo hay; si no, los propios hechos en orden."""
    first = re.split(r"(?<=[.!?])\s+", question.strip())[0]        # una petición larga no se lee entera
    out = [{"text": first if len(first) <= 300 else first[:300].rsplit(" ", 1)[0] + "…", "claim_ids": []}]
    if story and story.get("paragraphs"):
        out += [{"text": p["text"], "claim_ids": p["claim_ids"]} for p in story["paragraphs"]]
    else:
        ordered = sorted(claims, key=lambda c: (c["date_start"] is None, c["date_start"] or 0, -len(c["evidence"]), c["slug"]))
        out += [{"text": (f"{c['date_label']}. " if c.get("date_label") and c["date_start"] is not None else "") + c["statement"], "claim_ids": [c["id"]]}
                for c in ordered[:MAX_SEGMENTS - 2]]
    if conclusion:
        out.append({"text": conclusion["text"], "claim_ids": conclusion["claim_ids"]})
    return out[:MAX_SEGMENTS] if len(out) > 1 else []


@never_fatal
def audio_video_producer(ctx: AgentContext) -> dict[str, Any]:
    out = script(ctx.task_input["question"], verified(ctx), (ctx.deps.get("studio_story") or {}).get("story"),
                 (ctx.deps.get("council_chair") or {}).get("conclusion"))
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: presentación narrada de {len(out)} escenas")
    return {"narration": out}
