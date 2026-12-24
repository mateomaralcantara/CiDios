"""Los agentes que antes no trabajaban: supervisión, recuperación, bibliotecas nuevas, licencias, identificadores y taller."""
from __future__ import annotations

import httpx
import pytest

from cdd import net
from cdd.config import get_settings
from cdd.connectors.registry import CONNECTORS
from cdd.db import service_tx
from cdd.harness.agents import operations, studio
from cdd.harness.agents.deliberation import readability
from cdd.harness.registry import AGENTS

from . import test_deep_research as dr
from .test_deep_research import deep_env, leave_no_trace  # noqa: F401


def claim(i, statement, *, date=None, category="empirical_fact", title="Obra", license_code="CITATION-ONLY", fragment="una cita literal"):
    return {"id": f"c{i}", "slug": f"s{i:02d}", "statement": statement, "date_start": date, "date_label": str(date) if date else None, "is_event": date is not None,
            "category": category, "place_name": None, "place_attrs": None,
            "evidence": [{"id": f"e{i}", "stance": "supports", "document_title": title, "document_id": f"d{i}", "license_code": license_code, "exact_fragment": fragment}]}


# ------------------------------------------------------------------ investigación completa
def test_every_new_agent_leaves_its_work_in_the_packet(owner, deep_env):  # noqa: F811
    run_id, state = dr.run_deep(owner)
    packet, *_ = dr.packet_of(run_id)
    assert state == "READY"
    s, ops = packet["studio"], packet["dimensions"]["operations"]
    assert ops["route"]["provider"] == "gemini" and ops["bridge"]["checked"][0]["ok"] and ops["supervise"]["failed"] == {}
    assert ops["licenses"]["works_by_license"] and ops["identifiers"]["distinct_works"] >= 1
    # El párrafo, la cifra y la traducción inventados no llegan
    assert len(s["story"]["paragraphs"]) == 3 and "5000" not in str(s["story"])
    assert packet["answer"]["text"] == "La explicación ha cambiado con el tiempo.\n\nHoy se sigue estudiando." and packet["answer"]["text_claim_ids"]
    assert s["people"] == []                                  # una persona que los hechos no nombran no tiene biografía
    assert s["language"]["easy"] and s["language"]["english"] == ""
    assert s["review"]["verdict"] == "Responde en parte" and s["review"]["missing"] == ["Qué opinan hoy."] and s["review"]["headline"]
    assert [d["kind"] for d in packet["council"]["defenses"]] == ["La explicación antigua"]
    assert {g["id"] for g in s["games"]} >= {"orden"} and len(s["narration"]) >= 4
    with service_tx() as conn:
        used = {r["agent_code"] for r in conn.execute("select agent_code from public.harness_tasks where run_id=%s and status='succeeded'", (run_id,)).fetchall()}
        run = conn.execute("select estimated_usd from public.harness_runs where id=%s", (run_id,)).fetchone()
    # Todos trabajan salvo quienes esta pregunta no necesita: otros especialistas, el otro compilador y las fotos (apagadas en pruebas)
    idle = {a.code for a in AGENTS if a.number <= 40 and a.family != "III-Investigación científica y humanística"} - used
    assert idle <= {"pedagogical_architect", "timeline_director", "illustration_director", "document_archivist"}, idle
    assert float(run["estimated_usd"]) <= 0.5                 # no debe empezar a pedir aprobación


def test_a_reading_lost_to_a_passing_failure_is_recovered(owner, deep_env, monkeypatch):  # noqa: F811
    dr.State.fail_batches = {2}
    original = operations.execution_supervisor

    def repaired(ctx):
        out = original(ctx)
        assert out["failed"]
        dr.State.fail_batches = set()                         # Gemini vuelve a responder
        return {**out, "retry": sorted(out["failed"])}
    from cdd.harness import engine
    monkeypatch.setitem(engine.AGENT_FUNCTIONS, "execution_supervisor", repaired)
    try:
        run_id, state = dr.run_deep(owner)
    finally:
        dr.State.fail_batches = set()
    packet, *_ = dr.packet_of(run_id)
    got = packet["dimensions"]["operations"]["extract_recovery"]
    assert state == "READY" and len(got["recovered"]) == 1 and got["accepted"] > 0
    assert packet["dimensions"]["llm"]["readings_failed"] == 0 and packet["dimensions"]["llm"]["error"] is None


@pytest.mark.parametrize("error,again", [("Gemini no disponible temporalmente (503).", True), ("Cuota o límite de peticiones de Gemini alcanzado.", True),
                                         ("Clave de Gemini no válida", False), ("budget", False), ("El modelo local x tardó más de 600 s.", False)])
def test_only_passing_failures_are_repeated(error, again):
    assert bool(operations._PASSING.search(error)) is again


# ------------------------------------------------------------------ Jano
def test_router_moves_to_gemini_only_when_allowed(monkeypatch):
    s = get_settings()
    for k, v in {"ollama_model": "qwen3:8b", "gemini_api_key": "k", "ollama_fallback_gemini": True}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(operations.ollama, "status", lambda: (None, "Ollama no responde"))

    class Ctx:
        agent_code = "model_router"
        task_input: dict = {"preferences": {}}
        tool = log = staticmethod(lambda *a, **k: None)
    assert operations.model_router(Ctx)["engine"] == "gemini"
    Ctx.task_input = {"preferences": {"engine": "ollama"}}    # si se pidió Ollama, no se cambia sin permiso
    assert operations.model_router(Ctx)["engine"] is None


# ------------------------------------------------------------------ Puente
LONG = "Un resumen suficientemente largo sobre el Génesis. " * 6
REPLIES = {
    "doaj.org": {"total": 7, "results": [{"id": "x1", "bibjson": {"title": "El Génesis", "abstract": LONG, "year": "2019", "author": [{"name": "Ana Ruiz"}],
                                                                "identifier": [{"type": "doi", "id": "10.1/AB"}], "journal": {"title": "Revista", "language": ["ES"]}}}]},
    "api.archives-ouvertes.fr": {"response": {"numFound": 9, "docs": [{"halId_s": "hal-1", "title_s": ["La Genèse"], "abstract_s": [LONG], "authFullName_s": ["Luc B"],
                                                                      "producedDateY_i": 2001, "docType_s": "ART", "uri_s": "https://hal.science/hal-1", "language_s": ["fr"]}]}},
    "api.datacite.org": {"meta": {"total": 3}, "data": [{"id": "10.2/z", "attributes": {"doi": "10.2/z", "titles": [{"title": "Tesis"}], "creators": [{"name": "Paz, Eva"}],
                                                                                        "descriptions": [{"descriptionType": "Abstract", "description": LONG}], "publicationYear": 2010,
                                                                                        "types": {"resourceTypeGeneral": "Dissertation"}, "publisher": "UAM", "url": "https://uam.es/z"}}]},
    "es.wikisource.org": {"query": {"pages": {"5": {"pageid": 5, "index": 1, "title": "La ciudad de Dios", "extract": LONG, "fullurl": "https://es.wikisource.org/wiki/X"}}}},
}


def libraries(req: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=REPLIES[req.url.host]) if req.url.host in REPLIES else httpx.Response(503)


@pytest.mark.parametrize("name,title,year,tier", [("doaj", "El Génesis", 2019, "peer_reviewed"), ("hal", "La Genèse", 2001, "published"),
                                                  ("datacite", "Tesis", 2010, "published"), ("wikisource", "La ciudad de Dios", None, "published")])
def test_new_libraries(monkeypatch, name, title, year, tier):
    from cdd.library.external import usable
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(libraries))
    rep = CONNECTORS[name]().search("génesis: ¿historia?", limit=3)
    assert rep.ok, rep.error
    c = rep.candidates[0]
    assert (c.title, c.year, c.tier) == (title, year, tier) and usable(c) and c.url.startswith("https://")


def test_closed_libraries_are_left_out(monkeypatch):
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(libraries))
    for k, v in {"connectors_enabled": ["openalex"], "bridge_libraries": ["doaj", "hal"]}.items():
        monkeypatch.setattr(get_settings(), k, v)

    class Ctx:
        agent_code = "repository_connector"
        task_input = {"topic": None, "council": ["historian"]}
        tool = log = staticmethod(lambda *a, **k: None)
    out = operations.repository_connector(Ctx)
    assert out["sources"] == ["doaj", "hal"] and [c["library"] for c in out["checked"] if not c["ok"]] == ["openalex"]


# ------------------------------------------------------------------ Lex y Cifra
def test_licenses_block_what_cannot_be_quoted():
    lic = {"CITATION-ONLY": {"name": "Solo cita", "allows_excerpt": True, "allows_full_text": False}, "NO": {"name": "Cerrada", "allows_excerpt": False, "allows_full_text": False}}
    out = operations.review_licenses([claim(1, "a"), claim(2, "b", license_code="NO"), claim(3, "c", fragment="palabra " * 90)], lic)
    assert out["blocked_evidence"] == ["e2"] and out["long_excerpts"] == 1 and out["works_by_license"] == {"Cerrada": 1, "Solo cita": 2}


def test_same_work_and_identifiers():
    assert operations.doi("https://doi.org/10.1000/ABC.") == "10.1000/abc" and operations.doi("once") is None
    assert operations.isbn13("0-306-40615-2") == operations.isbn13("978-0-306-40615-7") == "9780306406157" and operations.isbn13("0306406153") is None
    e = [{"key": 1, "title": "The age of the oldest scrolls", "authors": ["Doe, Jane"], "doi": "10.1000/a"}, {"key": 2, "title": "The Age of the Oldest Scrolls.", "authors": ["Doe, J."], "doi": None},
         {"key": 3, "title": "Genesis", "authors": ["A"], "doi": "malo"}, {"key": 4, "title": "Genesis", "authors": ["A"], "doi": None}]
    assert operations.same_works(e) == {"distinct_works": 3, "same_work": [[1, 2]], "invalid_doi": [3]}


# ------------------------------------------------------------------ Atlas, Nexo, Dédalo, Iris, Orfeo, Lince, Babel
def test_people_are_not_places():
    names = lambda t: [p["name"] for p in studio.find_places(t)]  # noqa: E731
    assert names("Agustín de Hipona predicó en Roma y en Cartago.") == ["Cartago", "Roma"]
    assert names("Jesús de Nazaret") == [] and names("Se halló en Qumrán") == ["Qumrán"] and names("El aroma romano") == []
    assert names("El Códice Vaticano es del siglo IV") == [] and names("En Roma se copió") == ["Roma"]
    twice = studio.atlas([{**claim(1, "Se halló en Qumrán."), "place_name": "Qumrán (mar Muerto)", "place_attrs": {"lat": 31.7, "lon": 35.4}}, claim(2, "Un taller en Qumrán.")])
    assert [(p["name"], p["claim_ids"]) for p in twice] == [("Qumrán (mar Muerto)", ["c1", "c2"])]


def test_graph_links_only_what_the_facts_mention_together():
    g = studio.graph([claim(1, "Los escribas de Qumrán copiaron Isaías."), claim(2, "En Qumrán se halló un rollo de Isaías cerca de Jericó."),
                      claim(3, "Hay cerámica de Jericó y de Qumrán del siglo III."), claim(4, "Muchos opinan otra cosa.")])
    assert {n["id"] for n in g["nodes"]} == {"Qumrán", "Isaías", "Jericó"}
    assert {(e["a"], e["b"]): e["claim_ids"] for e in g["edges"]}[("Isaías", "Qumrán")] == ["c1", "c2"]


def test_games_have_solution():
    cs = [claim(i, f"En {1000 + i} pasó la cosa {i}.", date=1000 + i, title=f"Obra {i}") for i in range(1, 6)] + [claim(9, "Dios creó el mundo.", category="religious_belief", title="Credo")]
    out = {g["id"]: g for g in studio.games(cs)}
    assert set(out) == {"orden", "tipo", "obra"}
    assert all(i["answer"] in g["options"] for g in out.values() for i in g["items"])
    assert not any("100" in i["text"] for i in out["orden"]["items"])                 # el año no se chiva
    assert studio.games(cs[:2]) == []


def page(title="File:Qumran caves.jpg", license_="CC BY-SA 4.0", mime="image/jpeg"):
    return {"title": title, "imageinfo": [{"thumburl": "https://upload.wikimedia.org/a.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/F", "mime": mime,
                                           "extmetadata": {"LicenseShortName": {"value": license_}, "Artist": {"value": "<a>Ana</a>"}}}]}


def test_only_free_images_of_the_place():
    ok = studio.free_image(page(), "Qumrán", ["Qumrán", "Qumran"])
    assert ok["author"] == "Ana" and ok["license"] == "CC BY-SA 4.0"
    for bad in (page(license_="CC BY-NC 2.0"), page(license_="Fair use"), page(title="File:Otro sitio.jpg"), page(mime="image/svg+xml")):
        assert studio.free_image(bad, "Qumrán", ["Qumrán", "Qumran"]) is None


def test_narration_without_ai_uses_the_facts_themselves():
    out = studio.script("¿Qué pasó?", [claim(2, "Segundo.", date=20), claim(1, "Primero.", date=10)], None, None)
    assert [x["text"] for x in out] == ["¿Qué pasó?", "10. Primero.", "20. Segundo."] and studio.script("¿?", [], None, None) == []


def test_visual_and_reading_checks():
    spec = {"title": "t", "events": [{"title": "x" * 95, "illustration": {"alt": " "}}], "stages": []}
    assert len(operations.look({"claims": [{"statement": "a" * 500}]}, spec)) == 3
    easy = readability("El sol sale. La luz es buena. El mar es azul. La casa es roja. El pan es de hoy. Yo como pan. Tú ves el mar. " * 2)
    hard = readability("La interpretación epistemológica contemporánea de las manifestaciones historiográficas institucionalizadas presupone consideraciones metodológicas "
                       "extraordinariamente complejas, necesariamente interdisciplinarias y fundamentalmente controvertidas entre especialistas universitarios internacionales.")
    assert easy[1] == "fácil" and hard[1] == "difícil" and readability("Corto.") is None


def test_busy_sites_are_asked_once_more(monkeypatch):
    calls = []

    def busy(req):
        calls.append(req)
        return httpx.Response(429, headers={"retry-after": "0"}) if len(calls) == 1 else libraries(req)
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(busy))
    assert CONNECTORS["wikisource"]().search("dios").ok and len(calls) == 2


def test_self_published_deposits_are_not_presented_as_published():
    from cdd.connectors.bridge import DataCiteConnector
    x = REPLIES["api.datacite.org"]["data"][0]
    assert DataCiteConnector._candidate({**x, "attributes": {**x["attributes"], "publisher": "Zenodo"}}).tier == "preprint"
