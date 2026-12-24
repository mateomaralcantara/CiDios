"""Plutarco (#63): quiénes son las personas que nombran los hechos.

Dos fuentes, siempre separadas: lo que dicen los hechos comprobados y la ficha pública de Wikidata (CC0), solo cuando el nombre lleva a una única persona.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

from ...config import get_settings
from ...net import http_client, patient_get
from ..context import AgentContext
from ..registry import BY_CODE
from .answer import _grounded
from .deliberation import _STR, _ask, _claims, _list, _listing, _refs, _sentences, choose
from .governance import _fold
from .operations import never_fatal
from .studio import names_in, places

WIKIDATA = "https://www.wikidata.org/w/api.php"
MAX_PEOPLE = 8
SCHEMA = {"type": "OBJECT", "properties": {"people": _list(name=_STR, who=_STR, text=_STR)}, "required": ["people"]}
HUMAN = "Q5"


def _year(claim: dict[str, Any]) -> str | None:
    value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
    m = re.match(r"([+-])0*(\d+)-", str(value.get("time") or ""))
    if not m or value.get("precision", 0) < 7:
        return None
    year, era = int(m[2]), " a. C." if m[1] == "-" else ""
    if value["precision"] == 7:
        return f"siglo {_roman((year + 99) // 100)}{era}"
    return f"{'hacia ' if value['precision'] == 8 else ''}{year}{era}"


def _roman(n: int) -> str:
    out = ""
    for value, sign in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + sign, n - value
    return out


def _when(entity: dict[str, Any], prop: str) -> str:
    claims = [c for c in (entity.get("claims") or {}).get(prop, []) if c.get("rank") != "deprecated"]
    best = [c for c in claims if c.get("rank") == "preferred"] or claims
    return " o ".join(list(dict.fromkeys(y for c in best if (y := _year(c))))[:2])      # si las fuentes discrepan, se dicen las dos


def lookup(client: httpx.Client, name: str) -> dict[str, Any] | None:
    """Ficha de la persona a la que ese nombre señala sin duda. Ante la duda, no se elige."""
    r = patient_get(client, WIKIDATA, {"action": "wbsearchentities", "format": "json", "search": name, "language": "es", "uselang": "es", "type": "item", "limit": 10})
    r.raise_for_status()
    same = [x["id"] for x in r.json().get("search", []) if _fold(str((x.get("match") or {}).get("text") or x.get("label") or "")).strip() == _fold(name).strip()]
    if not same:
        return None
    r = patient_get(client, WIKIDATA, {"action": "wbgetentities", "format": "json", "ids": "|".join(same), "props": "labels|descriptions|claims|sitelinks",
                                       "languages": "es|en", "sitefilter": "eswiki"})
    r.raise_for_status()
    people = [e for e in (r.json().get("entities") or {}).values() if any(
        (((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}).get("id") == HUMAN for c in (e.get("claims") or {}).get("P31", []))]
    # Con ese nombre exacto Wikipedia dedica el artículo a una sola persona; los homónimos llevan una aclaración entre paréntesis
    people = [e for e in people if _fold(str(((e.get("sitelinks") or {}).get("eswiki") or {}).get("title") or "")).strip() == _fold(name).strip()]
    if len(people) != 1:
        return None
    e = people[0]
    title = e["sitelinks"]["eswiki"]["title"]
    return {"who": ((e.get("descriptions") or {}).get("es") or {}).get("value", "")[:200], "born": _when(e, "P569"), "died": _when(e, "P570"),
            "url": f"https://www.wikidata.org/wiki/{e['id']}", "article": f"https://es.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"}


def _written(ctx: AgentContext, claims: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict]]:
    """Con IA: identifica a las personas y resume lo que los hechos cuentan de ellas."""
    listing, by_ref = _listing(choose(claims))
    ctx.tool("llm.generate")
    data, _, usage = _ask(ctx, "Devuelve en «people» hasta 8 personas concretas (no grupos, obras ni lugares) que importen para la pregunta y que las afirmaciones nombren. "
                               "«name»: el nombre tal como aparece en ellas. «who»: quién es, en 10 palabras como máximo. «text»: de 1 a 4 frases sobre su vida, sus ideas o su papel, "
                               "solo con lo que dicen esas afirmaciones.", listing, SCHEMA)
    out: dict[str, dict[str, Any]] = {}
    for item in data.get("people") or []:
        cited = _refs(item.get("claims"), by_ref) if isinstance(item, dict) else []
        name = re.sub(r"\s+", " ", str(item.get("name") or "")).strip()[:80] if cited else ""
        source = _fold(" ".join(f"{c['statement']} {c['asserted_by']} " + " ".join(e["exact_fragment"] for e in c["evidence"]) for c in cited))
        if not name or _fold(name).strip() not in source or name in out or not (text := _sentences(item.get("text"), cited)):
            continue
        who = re.sub(r"\s+", " ", str(item.get("who") or "")).strip(" .")[:120]
        out[name] = {"name": name, "who": who if _grounded(who, cited) else "", "text": text, "claim_ids": [c["id"] for c in cited]}
    return list(out.values()), usage


def candidates(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sin IA: nombres propios que aparecen en los hechos. Solo quedarán los que Wikidata reconozca como personas."""
    located = {p["name"] for p in places()} | {a for p in places() for a in p["aliases"]}
    where: dict[str, list[str]] = {}
    for c in claims:
        for n in names_in(c["statement"]) - located:
            where.setdefault(n, []).append(c["id"])
    return [{"name": n, "who": "", "text": "", "claim_ids": where[n]} for n in sorted(where, key=lambda n: (-len(where[n]), -len(n.split()), n))[:MAX_PEOPLE]]


@never_fatal
def biographer(ctx: AgentContext) -> dict[str, Any]:
    claims = _claims(ctx)
    ai = bool(ctx.task_input.get("ai"))
    people, usage = _written(ctx, claims) if ai and claims else (candidates(claims), [])
    if ctx.task_input.get("lookup") and get_settings().biography_lookup and people:
        ctx.tool("connectors.query")
        with http_client() as client:
            for x in people[:MAX_PEOPLE]:
                try:
                    x["record"] = lookup(client, x["name"])
                except (httpx.HTTPError, ValueError, KeyError) as e:
                    ctx.log(f"{BY_CODE[ctx.agent_code].label}: Wikidata no responde ({type(e).__name__})", level="warning")
                    break
    people = [x for x in people if x["text"] or x.get("record")][:MAX_PEOPLE]
    ctx.log(f"{BY_CODE[ctx.agent_code].label}: {len(people)} biografías")
    return {"people": people, "_usage": usage}
