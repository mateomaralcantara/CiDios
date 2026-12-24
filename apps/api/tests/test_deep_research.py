"""Investigación profunda: búsqueda amplia, selección, lectura por lotes, fechas comprobadas y cronología extensa."""
from __future__ import annotations

import json
import re

import httpx
import pytest

from cdd import net
from cdd.config import get_settings
from cdd.connectors.base import Author, Candidate, ConnectorReport
from cdd.db import service_tx
from cdd.evidence.dates import grounded_range, readable
from cdd.experience.contracts import DateInfo, KnowledgePacket, PacketClaim
from cdd.harness import engine
from cdd.harness.agents import deep
from cdd.harness.agents.experience import compile_timeline
from cdd.harness.agents.quality import validate

QUESTION = "¿Cómo ha cambiado la explicación del origen del universo en la cosmología a lo largo de la historia?"
YEARS = {f"W{i}": 1500 + i * 9 for i in range(1, 41)}


# ------------------------------------------------------------------ fechas
@pytest.mark.parametrize(("year", "text"), [
    (1915, "Einstein published general relativity in 1915."),
    (1968, "during the 1960s the debate grew"),
    (-586, "the destruction of Jerusalem in 586 BCE"),
    (-450, "a fifth century BC philosopher"),
    (1250, "in the thirteenth century, Aquinas"),
    (1650, "durante el siglo XVII"),
    (-13_800_000_000, "an age of 13.8 billion years for the universe; 13.8 Gyr"),
    (-13_787_000_000, "The universe is 13.787 ± 0.020 Gyr old"),
    (-3_700_000_000, "fossils 3.5-3.8 billion years old"),
    (-66_000_000, "hace 66 millones de años"),
    (-70_000, "about 70,000 years ago"),
    (1918, "the war of 1914-18"),
    (70, "in AD 70 the temple fell"),
])
def test_dates_that_can_be_read(year, text):
    assert readable(year, text)


@pytest.mark.parametrize(("year", "text"), [
    (1927, "Lemaître proposed an expanding universe."),
    (-586, "the destruction of Jerusalem in 586"),
    (1543, "In the 1960s and in 1915 the theory changed"),
    (-13_800_000_000, "the universe expands at 70 km/s"),
    (-4_500_000_000, "13.8 billion years ago"),
    (1300, "during the sixteenth century"),
])
def test_dates_that_the_source_does_not_give(year, text):
    assert not readable(year, text)


def test_grounded_range_keeps_only_what_the_text_supports():
    assert grounded_range(1905, 1915, "from 1905 to 1915") == (1905, 1915)
    assert grounded_range(1905, 1990, "in 1905 he wrote") == (1905, 1905)
    assert grounded_range(1700, 1905, "in 1905 he wrote") == (None, None)
    assert grounded_range(5000, None, "in 5000 years") == (None, None)


# ------------------------------------------------------------------ selección
def cand(title, *, doi=None, cited=0, retracted=False, abstract=None, **extra):
    return Candidate(source="openalex", title=title, authors=[Author("A")], year=2000, doi=doi, cited_by=cited, is_retracted=retracted,
                     abstract=(abstract if abstract is not None else f"{title}. " * 20), extra=extra)


def test_selection_takes_turns_and_discards_noise():
    subs = [{"question": "a", "queries": ["cosmic expansion"]}, {"question": "b", "queries": ["medieval creation"]}]
    found = [(0, ConnectorReport("openalex", "cosmic expansion", True, [cand(f"Cosmic expansion {i}", doi=f"10/{i}") for i in range(50)]
                                 + [cand("Cosmic expansion retracted", doi="10/r", retracted=True), cand("Recetas de cocina"),
                                    cand("Cosmic expansion short", abstract="corto")])),
             (1, ConnectorReport("crossref", "medieval creation", True, [cand(f"Medieval creation {i}") for i in range(3)]
                                 + [cand("Cosmic expansion 1", doi="10/1"), cand("Cosmic expansion retracted", doi="10/r")]))]
    picked, stats = deep.select_works(found, subs, 10)
    assert len(picked) == 10 and sum(c.extra["facet"] == 1 for c in picked) == 3
    assert stats["retracted"] == 2 and stats["without_abstract"] == 1 and stats["off_topic"] >= 1
    assert len({c.title for c in picked}) == 10


def test_rejected_source_is_abandoned_and_others_continue(monkeypatch):
    monkeypatch.setattr(deep, "RETRY_PAUSE_S", 0)
    seen = []

    def handler(req):
        seen.append(req.url.host)
        if req.url.host == "api.crossref.org":
            return httpx.Response(429, text="slow down")
        return httpx.Response(200, json={"meta": {"count": 7}, "results": []})
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    found = deep.broad_search([{"question": "x", "queries": [f"q{i}"]} for i in range(5)], ["openalex", "crossref"])
    assert sum(r.connector == "openalex" and r.ok and r.total == 7 for _, r in found) == 5
    assert seen.count("api.crossref.org") == 2       # un reintento y se abandona


def test_reading_batches_are_deterministic_and_complete():
    disc = {"subquestions": [{"question": "a", "queries": ["cosmic"]}, {"question": "b", "queries": ["creation"]}],
            "documents": [{"document_id": f"d{i}", "facet": i % 2, "relevance": 0.5} for i in range(30)]}
    rows = [{"id": f"{i}-{o}", "doc_id": f"d{i}", "locator": loc, "ordinal": o, "content": "cosmic creation in 1900"}
            for i in range(30) for o, loc in enumerate(["Datos de la obra", "Resumen"])]
    a, b = deep.reading_batches(rows, disc, 4, 10), deep.reading_batches(rows[::-1], disc, 4, 10)
    assert [[r["id"] for r in x] for x in a] == [[r["id"] for r in x] for x in b]
    ids = [r["id"] for x in a for r in x]
    assert len(a) == 3 and len(ids) == len(set(ids)) == 30 and all(i.endswith("-1") for i in ids)
    assert deep.reading_batches([], disc, 4, 10) == []


# ------------------------------------------------------------------ investigación completa (servicios simulados)
class State:
    readings = 0
    fail_batches: set[int] = set()
    truncate_first = False
    names: list[str] = []
    critics = False


def inverted(text):
    d: dict[str, list[int]] = {}
    for i, w in enumerate(text.split()):
        d.setdefault(w, []).append(i)
    return d


def abstract(wid):
    y = YEARS[wid]
    return (f"This study number {wid} explains how in {y} a new account of the origin of the universe was proposed by natural "
            f"philosophers, and how cosmology changed the explanation of cosmic history after that debate among scholars of the period.")


def works():
    return [{"id": f"https://openalex.org/{w}", "display_name": f"Cosmology universe origin history {w}", "publication_year": 2010, "type": "article",
             "doi": f"https://doi.org/10.5/{w.lower()}", "abstract_inverted_index": inverted(abstract(w)), "authorships": [],
             "cited_by_count": 10, "is_retracted": False, "primary_location": {"source": {"display_name": "J", "type": "journal"}}} for w in YEARS]


def council_reply(body):
    """El Consejo simulado mezcla puntos válidos con otros que el sistema debe rechazar."""
    asked = body["generationConfig"]["responseSchema"]["properties"]
    seen = re.findall(r"(A\d+) \[([^ ]+) · [^]]*\] En (\d{4})", body["contents"][0]["parts"][0]["text"])
    if "objections" in asked:
        a, _, y = seen[0]
        return {"objections": [{"claims": [a], "kind": "evidencia_debil", "text": f"El cambio de {y} descansa en un solo estudio ({a}). Afecta a 777 autores."},
                               {"claims": ["A999"], "kind": "generalizacion", "text": "Objeción sin afirmación real."}]}
    if "defenses" in asked:
        a, _, y = seen[0]
        return {"defenses": [{"claims": [a], "position": "La explicación antigua", "text": f"La propuesta de {y} explicaba lo que entonces se veía."},
                             {"claims": [a], "position": "Postura 999", "text": "Su nombre trae una cifra inventada."}]}
    if "paragraphs" in asked:
        return {"title": "Una idea que cambia", "paragraphs": [{"claims": [a], "text": f"En {y} alguien propuso otra explicación."} for a, _, y in seen[:3]]
                + [{"claims": [seen[0][0]], "text": "Había 5000 personas en la sala."}]}
    if "easy" in asked:
        return {"easy": "La explicación ha cambiado muchas veces.", "english": "There were 98765 theories."}
    if "people" in asked:
        a, _, y = seen[0]
        return {"people": [{"claims": [a], "name": "Aristarco Inventado", "who": "Nadie", "text": "No aparece en los hechos."}]}
    if "verdict" in asked:
        return {"verdict": "en_parte", "headline": {"claims": [seen[0][0]], "text": "La explicación ha cambiado con el tiempo."}, "missing": ["Qué opinan hoy.", "Los 333 autores."]}
    if "tensions" in asked:
        return {"tensions": [{"claims": [seen[0][0], seen[1][0]], "kind": "contradiccion", "text": "Ambas se presentan como la primera explicación."},
                             {"claims": [seen[0][0]], "kind": "contradiccion", "text": "Una afirmación no choca consigo misma."}]}
    if "views" in asked:
        by = {}
        for a, who, y in seen:
            by.setdefault(who, []).append((a, y))
        names = list(by)
        views = [{"specialist": n, "claims": [by[n][0][0]], "text": f"Documenta la propuesta de {by[n][0][1]}."} for n in names]
        views.append({"specialist": "Merlín", "claims": [seen[0][0]], "text": "No existe."})
        State.names, State.critics = names, "Críticas de otros miembros" in body["contents"][0]["parts"][0]["text"]
        other = by[names[1]][0][0] if len(names) > 1 else seen[0][0]
        return {"views": views, "agreements": [{"claims": [by[names[0]][0][0], other], "text": "La explicación cambió con el tiempo."},
                                               {"claims": [x[0] for x in by[names[0]][:2]], "text": "Acuerdo de uno consigo mismo."}],
                "conclusion": {"claims": [seen[0][0]], "text": "La explicación ha cambiado muchas veces. Hubo 4321 teorías."}}
    return None


def handler(req: httpx.Request) -> httpx.Response:
    if req.url.host == "api.openalex.org":
        return httpx.Response(200, json={"meta": {"count": 5000}, "results": works() if req.url.path == "/works" else []})
    if req.url.host != "generativelanguage.googleapis.com":
        return httpx.Response(404)
    body = json.loads(req.content)
    finish = "STOP"
    if list(body["generationConfig"]["responseSchema"]["properties"]) == ["queries_en"]:          # la traducción para la biblioteca no es una lectura
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps({"queries_en": ["universe origin"]})}]}, "finishReason": "STOP"}],
                                         "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 20}})
    if "subquestions" in body["generationConfig"]["responseSchema"]["properties"]:
        data = {"subquestions": [{"question": f"Subpregunta {i}", "queries_en": [f"universe origin cosmology {w}"], "queries_es": []}
                                 for i, w in enumerate(["history", "origin", "cosmology"])]}
    elif "science" in body["generationConfig"]["responseSchema"]["properties"]:
        data = {"science": {"datum": "", "explanation": "Hay varias explicaciones.", "certainty": "none", "claims": ["A1"]}, "others": [],
                "plain": {"claims": ["A1", "A999"], "text": "La explicación ha cambiado con el tiempo (A1).\n\nHubo 8642 teorías. Hoy se sigue estudiando."}}
    elif council := council_reply(body):
        data = council
    else:
        State.readings += 1
        part = int(re.search(r"parte (\d+) de", body["systemInstruction"]["parts"][0]["text"]).group(1))
        if part in State.fail_batches:
            return httpx.Response(400, json={"error": {"message": "fallo simulado"}})
        docs = re.findall(r'<document id="(C\d+)"[^>]*>\n\[.*?\]\n(.*?)\n</document>', body["contents"][0]["parts"][0]["text"], re.S)
        if State.truncate_first and len(docs) > 6:
            finish = "MAX_TOKENS"
        claims = []
        for cid, text in docs:
            y = int(re.search(r"how in (\d{4})", text).group(1))
            claims.append({"title": f"Propuesta de {y}", "statement": f"En {y} se propuso una nueva explicación del origen del universo.",
                           "category": "historical_document", "discipline": "Historia", "asserted_by": "Estudio", "is_event": True,
                           "date_start": y, "date_end": None, "date_precision": "exact_year", "date_label": str(y),
                           "evidence": [{"chunk": cid, "quote": " ".join(text.split()[:20]), "stance": "supports"}]})
        first = docs[0]
        claims.append({**claims[0], "title": "Fecha inventada", "statement": "Un hecho real con una fecha que la fuente no da.", "date_start": 1111})
        claims.append({**claims[0], "statement": "Cita inventada.", "evidence": [{"chunk": first[0], "quote": "esto no aparece en la fuente", "stance": "supports"}]})
        data = {"claims": claims, "unanswered": ""}
    text = json.dumps(data)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text[:50] if finish == "MAX_TOKENS" else text}]}, "finishReason": finish}],
                                     "usageMetadata": {"promptTokenCount": 8000, "candidatesTokenCount": 3000}, "modelVersion": "modelo-de-prueba"})


@pytest.fixture(scope="module", autouse=True)
def leave_no_trace():
    """Otras pruebas cuentan afirmaciones y documentos: se retira lo creado aquí."""
    yield
    with service_tx() as conn:
        conn.execute("delete from public.claims where run_id in (select r.id from public.harness_runs r join public.investigations i "
                     "on i.id = r.investigation_id where i.prompt = %s)", (QUESTION,))
        conn.execute("delete from public.investigations where prompt = %s", (QUESTION,))
        conn.execute("delete from public.documents where doi like '10.5/%%'")
        conn.execute("delete from public.bibliographic_references where doi like '10.5/%%'")


@pytest.fixture
def deep_env(monkeypatch):
    s = get_settings()
    for k, v in {"gemini_api_key": "k", "connectors_enabled": ["openalex"], "deep_batches": 4, "deep_chunks_per_batch": 10}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    State.readings, State.fail_batches, State.truncate_first = 0, set(), False


def run_deep(user, budget=None, modality="timeline"):
    r = engine.create_investigation(user, QUESTION, {"search_mode": "deep", "modality": modality}, budget, force_new=True)
    return r["run_id"], engine.process_run(r["run_id"])


def packet_of(run_id):
    with service_tx() as conn:
        e = conn.execute("select knowledge_packet p, experience_spec s from public.experiences where run_id=%s", (run_id,)).fetchone()
        run = conn.execute("select spent_usd, budget_usd from public.harness_runs where id=%s", (run_id,)).fetchone()
        ledger = conn.execute("select coalesce(sum(amount_usd),0) t from public.cost_ledger where run_id=%s and kind='actual'", (run_id,)).fetchone()["t"]
    return e["p"], e["s"], run, ledger


def test_deep_run_builds_a_long_verified_timeline(deep_env, user):
    run_id, state = run_deep(user)
    assert state == "READY"
    packet, spec, run, ledger = packet_of(run_id)
    assert len(spec["events"]) == 40 and State.readings == 4
    assert [e["sort_key"] for e in spec["events"]] == sorted(e["sort_key"] for e in spec["events"])
    assert {s["id"] for s in spec["stages"]} == {"edad-moderna", "siglo-xix"}
    assert spec["events"][0]["title"] == "Propuesta de 1509"
    # La fecha inventada se retira (el hecho queda sin fecha y sin repetir) y la cita inventada se descarta
    undated = [c for c in packet["claims"] if not c["is_event"]]
    assert len(undated) == 1 and undated[0]["date"] is None and not any(c["statement"] == "Cita inventada." for c in packet["claims"])
    d = packet["dimensions"]
    assert d["published"]["mode"] == "deep" and d["published"]["documents"] == 40 and d["published"]["catalog_matches"] == 15000
    assert d["llm"]["readings"] == 4 and d["llm"]["fragments_read"] == 40 and d["llm"]["dates_removed"] == 4
    # Lo gastado coincide con lo medido: no queda ninguna reserva colgada
    assert run["spent_usd"] == ledger > 0


def test_deep_gamified_timeline_is_valid(deep_env, user):
    run_id, state = run_deep(user, modality="gamified_timeline")
    assert state == "READY"


def test_failed_and_unaffordable_readings_do_not_lose_the_rest(deep_env, user, owner):
    State.fail_batches = {2}
    run_id, state = run_deep(user)
    packet, spec, run, ledger = packet_of(run_id)
    assert state == "READY" and packet["dimensions"]["llm"]["accepted"] == 33 and run["spent_usd"] == ledger
    assert packet["dimensions"]["memory"]["claims"] == 10 and len(spec["events"]) == 40   # lo ya aprendido cubre la lectura perdida
    assert any("no se completaron" in x for x in packet["limitations"])
    # Con el presupuesto justo se hacen las lecturas que caben y nunca se supera el tope
    State.fail_batches = set()
    run_id, state = run_deep(owner, budget=0.20)
    packet, spec, run, ledger = packet_of(run_id)
    assert state == "READY" and 0 < len(spec["events"]) < 40
    assert run["spent_usd"] == ledger <= run["budget_usd"]


def test_truncated_answer_is_split_and_its_cost_recorded(deep_env, user):
    State.truncate_first = True
    run_id, state = run_deep(user)
    _, spec, run, ledger = packet_of(run_id)
    assert state == "READY" and len(spec["events"]) == 40 and State.readings == 12      # 4 cortadas + 8 mitades
    assert run["spent_usd"] == ledger


def test_repeating_an_interrupted_reading_does_not_duplicate(deep_env, user):
    run_id, _ = run_deep(user)
    with service_tx() as conn:
        n = conn.execute("select count(*) n from public.claims where run_id=%s", (run_id,)).fetchone()["n"]
        conn.execute("update public.harness_tasks set status='running' where run_id=%s and task_key='extract_01'", (run_id,))
    engine.execute_task(run_id, "extract_01")
    with service_tx() as conn:
        assert conn.execute("select count(*) n from public.claims where run_id=%s", (run_id,)).fetchone()["n"] == n


def test_quick_mode_is_the_default(user, monkeypatch):
    from cdd.harness.agents.governance import build_plan, interpret
    monkeypatch.setattr(get_settings(), "connectors_enabled", ["openalex"])
    monkeypatch.setattr(get_settings(), "gemini_api_key", "k")
    from cdd.harness.registry import AGENTS
    ops = {a.code for a in AGENTS if a.status == "operational"}
    keys = [t["key"] for t in build_plan(interpret(QUESTION), QUESTION, ops)["tasks"]]
    assert "extract" in keys and "extract_01" not in keys
    keys = [t["key"] for t in build_plan(interpret(QUESTION, {"search_mode": "deep"}), QUESTION, ops)["tasks"]]
    assert "extract" not in keys and "extract_10" in keys


def test_daily_limit_of_deep_investigations(monkeypatch):
    from fastapi.testclient import TestClient

    from cdd.main import app
    monkeypatch.setattr(get_settings(), "deep_investigations_per_day", 1)
    with TestClient(app) as client:
        tok = client.post("/v1/auth/dev-token", json={"user": "user2"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        body = {"prompt": QUESTION, "preferences": {"search_mode": "deep"}, "force_new": True}
        assert client.post("/v1/investigations", json=body, headers=h).status_code == 201
        assert client.post("/v1/investigations", json=body, headers=h).status_code == 429
        assert client.post("/v1/investigations", json={**body, "preferences": {}}, headers=h).status_code == 201


# ------------------------------------------------------------------ cronología del Big Bang a hoy
def test_timeline_from_the_big_bang_to_today():
    claims = [PacketClaim(id=str(i), slug=f"c{i}", statement=f"Hecho {i}", statement_sha256="x", asserted_by="", discipline="", category="empirical_fact",
                          category_label="Hecho", is_event=True, review_status="pending_review", evidence=[],
                          date=DateInfo(start=y, end=None, precision="exact_year", precision_label="", label=str(y)))
              for i, y in enumerate([-13_800_000_000, -4_000_000_000, -66_000_000, -300_000, -3000, -500, 325, 1274, 1687, 1859, 1927, 1965, 2015])]
    packet = KnowledgePacket(run_id="r", question="q", topic=None, generated_at="", claims=claims, sha256="s")
    spec = compile_timeline(packet, True, "t")
    assert len(spec.stages) == 13 and spec.stages[0].id == "cosmos" and all(s.mission for s in spec.stages)
    checks = {c["check"]: c["passed"] for c in validate(packet.model_dump(), spec.model_dump())}
    assert checks["missions_completable"] and checks["chronological_order"] and checks["missions_present"]


def test_deep_time_fits_in_the_database():
    with service_tx() as conn:
        assert conn.execute("select data_type t from information_schema.columns where table_name='claims' and column_name='date_start'").fetchone()["t"] == "bigint"
