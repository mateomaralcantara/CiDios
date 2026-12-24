"""Respuesta directa («qué dice la ciencia» sobre el dato exacto) y modelo local (Ollama) en las investigaciones rápidas."""
from __future__ import annotations

import json
import re

import httpx
import pytest

from cdd import net
from cdd.config import get_settings
from cdd.connectors.base import Candidate
from cdd.db import service_tx
from cdd.evidence.figures import figures_in
from cdd.evidence.quotes import locate
from cdd.experience.contracts import Answer, KnowledgePacket, packet_hash
from cdd.harness import engine
from cdd.harness.agents.answer import NO_DATUM, compose, without_model
from cdd.harness.agents.discovery import _by_turns
from cdd.harness.agents.extraction import SCHEMA
from cdd.harness.agents.governance import is_wide
from cdd.providers import llm, ollama

QUESTION = "¿Cuántos años tiene el universo según el Big Bang?"
ABSTRACT = ("We present cosmological results from the full mission measurements of the cosmic microwave background anisotropies. "
            "The age of the universe is found to be 13.787 ± 0.020 billion years, in agreement with the standard Big Bang model, "
            "and the results remain consistent with a spatially flat cosmology dominated by dark energy and cold dark matter.")
JOURNEY = "¿Qué edad se ha dado al universo a lo largo de la historia?"
QUOTE = "The age of the universe is found to be 13.787 ± 0.020 billion years"


# ------------------------------------------------------------------ citas y cifras
@pytest.mark.parametrize("quote, expected", [
    (QUOTE, QUOTE),
    ("the age of the Universe is found to be 13.787 +/- 0.020 billion years", QUOTE),       # otra puntuación, mismas palabras
    ("The age of the universe is found to be 13.8 billion years", None),                    # cambia una cifra
    ("The age of the universe is estimated to be 13.787 ± 0.020 billion years", None),      # cambia una palabra
    ("billion years", None),
])
def test_quotes_are_cut_from_the_source(quote, expected):
    assert locate(quote, ABSTRACT) == expected


@pytest.mark.parametrize("text, source, ok", [
    ("13.800 millones de años", "about 13.8 billion years", True),
    ("13.787 ± 0,020 miles de millones de años", ABSTRACT, True),
    ("entre 200.000 y 300.000 años", "between 200 and 300 thousand years", True),
    ("300 000 años", "some 3 million years", False),
    ("hace 6.000 años", "Adam was created in 4004 BC", False),     # sería un cálculo, no un dato de la fuente
    ("Ninguna cifra", "", True),
])
def test_figures_must_come_from_the_source(text, source, ok):
    assert figures_in(text, source) is ok


# ------------------------------------------------------------------ composición de la respuesta
def claim(cid, category, statement, fragment, origin="llm_extracted"):
    return {"id": cid, "slug": cid, "category": category, "statement": statement, "origin": origin, "date_label": "", "date_start": None,
            "date_end": None, "evidence": [{"exact_fragment": fragment}]}


CLAIMS = {"A1": claim("c1", "empirical_fact", "La edad del universo es de 13.787 millones de años.", QUOTE),
          "A2": claim("c2", "religious_belief", "Ussher fechó la creación en el 4004 a. e. c.", "created in 4004 BC")}


def science(**k):
    return {"science": {"datum": "13.787 millones de años", "explanation": "Se mide en el fondo cósmico de microondas.", "certainty": "high",
                        "claims": ["A1"], **k}, "others": []}


def test_answer_keeps_the_exact_datum_with_its_claim():
    a, notes = compose(science(), CLAIMS, "m")
    assert a.science.datum == "13.787 millones de años" and a.science.claim_ids == ["c1"] and not notes
    assert a.science.certainty == "medium"      # una sola obra no basta para «alta»
    two = {**CLAIMS, "A3": claim("c3", "empirical_fact", "Otra medida.", "the universe is 13.787 billion years old")}
    assert compose(science(claims=["A1", "A3"]), two, "m")[0].science.certainty == "high"


def test_a_nearby_datum_is_not_passed_off_as_the_answer():
    """A «¿cuánto hace que vivió Adán?» un modelo respondía «233 mil años», la edad de unos fósiles."""
    omo = {"A1": claim("c1", "empirical_fact", "Fósiles de Omo.", "we obtain a new minimum age for the Omo fossils of 233 ± 22 kyr")}
    data = science(datum="233 mil años", measures="edad mínima de los fósiles de Homo sapiens", exact=False)
    p = compose(data, omo, "m")[0].science
    assert p.datum == "233 mil años" and p.exact is False and p.measures.startswith("edad mínima")
    assert compose(science(datum="No se especifica"), CLAIMS, "m")[0].science.datum == ""


def test_a_hypothesis_is_never_presented_as_settled():
    hyp = {"A1": claim("c1", "scientific_hypothesis", "x", QUOTE)}
    assert compose(science(), hyp, "m")[0].science.certainty == "low"


def test_small_models_do_not_embellish_the_explanation():
    a, _ = compose(science(explanation="Se deduce de las estrellas más antiguas."), CLAIMS, "m", literal=True)
    assert a.science.explanation == CLAIMS["A1"]["statement"]
    a, _ = compose(science(datum=""), CLAIMS, "m", literal=True)
    assert a.science.explanation == f"{NO_DATUM} Lo más cercano que documentan: {CLAIMS['A1']['statement']}"


def test_invented_figures_never_reach_the_headline():
    a, notes = compose(science(datum="14.500 millones de años", explanation="Se mide en el fondo cósmico. Otros dan 900 millones."), CLAIMS, "m")
    assert a.science.datum == "" and a.science.certainty == "none" and a.science.explanation == "Se mide en el fondo cósmico."
    assert len(notes) == 2


def test_figure_invented_in_the_claim_wording_is_not_trusted():
    wrong = {"A1": claim("c1", "empirical_fact", "La edad del universo es de 15.000 millones de años.", QUOTE)}
    a, _ = compose(science(datum="15.000 millones de años"), wrong, "m")
    assert a.science.datum == ""


def test_belief_is_never_presented_as_science():
    data = {"science": {"datum": "4004 a. e. c.", "explanation": "Fecha de Ussher.", "certainty": "high", "claims": ["A2"]},
            "others": [{"label": "Cronología de Ussher", "datum": "4004 a. e. c.", "explanation": "Suma las genealogías.", "claims": ["A2"]}]}
    a, _ = compose(data, CLAIMS, "m")
    assert a.science.explanation == NO_DATUM and not a.science.datum and not a.science.claim_ids
    assert a.others[0].datum == "4004 a. e. c."


@pytest.mark.parametrize("data", [None, [], {}, {"science": "x", "others": [3]}, {"science": {"datum": "x", "claims": ["A9"]}, "others": None}])
def test_malformed_model_answers_do_not_break(data):
    assert compose(data, CLAIMS, "m")[0] is None


def test_without_model_quotes_the_closest_claim_or_admits_there_is_none():
    a = without_model("¿Qué edad tiene el universo?", list(CLAIMS.values()))
    assert a.science.explanation == CLAIMS["A1"]["statement"] and a.model is None and not a.science.datum
    assert without_model("¿Cuándo se escribió Job?", list(CLAIMS.values())).science.explanation == NO_DATUM


def test_packets_from_before_keep_their_hash():
    p = KnowledgePacket(run_id="r", question="q", topic=None, generated_at="t", claims=[])
    before = packet_hash(p)
    old = p.model_dump(exclude={"answer", "council", "studio", "sha256"})
    from cdd.experience.contracts import canonical_sha256
    assert before == canonical_sha256(old)
    p.answer = Answer(science={"explanation": "x"})
    assert packet_hash(p) != before


# ------------------------------------------------------------------ Ollama
def test_schema_is_translated_to_standard_json_schema():
    s = ollama.json_schema(SCHEMA)
    props = s["properties"]["claims"]["items"]["properties"]
    assert s["type"] == "object" and props["date_start"]["type"] == ["integer", "null"] and "empirical_fact" in props["category"]["enum"]
    assert "nullable" not in json.dumps(s) and s["required"] == ["claims", "unanswered"]


def test_local_model_can_only_point_to_existing_references():
    """gemma3:4b escribía «La ciencia» donde debía ir «A1» y la respuesta se perdía."""
    from cdd.harness.agents import answer
    s = ollama.only_these(answer.SCHEMA, "claims", ["A1", "A2"])
    for point in (s["properties"]["science"], s["properties"]["others"]["items"]):
        assert point["properties"]["claims"]["items"]["enum"] == ["A1", "A2"]
    e = ollama.only_these(SCHEMA, "chunk", ["C1"])["properties"]["claims"]["items"]["properties"]["evidence"]["items"]["properties"]
    assert e["chunk"]["enum"] == ["C1"] and "enum" not in SCHEMA["properties"]["claims"]["items"]["properties"]["evidence"]["items"]["properties"]["chunk"]


def test_english_works_compete_with_spanish_ones():
    from cdd.harness.agents.extraction import _most_relevant
    rows = [{"title": "Vida", "content": "cuanto hace que vivio alguien"}, {"title": "Dating", "content": "Homo sapiens fossil evidence from Africa"}]
    assert _most_relevant(rows, ["Cuanto hace que vivio Adan", "Homo sapiens origin fossil evidence"])[0]["title"] == "Dating"


def test_model_choice_prefers_good_local_text_models():
    m = [{"name": "nomic-embed-text:latest", "size": 1}, {"name": "llama3.2:3b", "size": 2}, {"name": "qwen3:4b", "size": 3},
         {"name": "qwen3:8b", "size": 5}, {"name": "qwen2.5-coder:7b", "size": 4}, {"name": "qwen3-vl:8b", "size": 6},
         {"name": "gpt-oss:120b-cloud", "size": 1}]
    assert ollama.choose(m) == "qwen3:8b"
    assert ollama.choose(m[:1]) is None and ollama.choose(m[-1:]) is None


class State:
    seen: list[str] = []
    ollama_mode = "ok"


def answer_for(props, text):
    if "queries_en" in props:
        return {"queries_en": ["age of the universe cosmic microwave background"], "queries_es": []}
    if "science" in props:
        ref = re.search(r"(A\d+) \[Hecho[^\n]*13[.,]787", text)
        return {"science": {"datum": "13.787 millones de años", "explanation": "Se deduce del fondo cósmico de microondas.", "certainty": "high",
                            "claims": [ref.group(1)] if ref else []}, "others": []}
    if State.ollama_mode == "misquotes":
        return {"claims": [], "unanswered": "No sé"}
    return {"unanswered": "", "claims": [{
        "title": "Edad", "statement": "La edad del universo es de 13.787 ± 20 millones de años.", "category": "empirical_fact",
        "discipline": "Cosmología", "asserted_by": "Colaboración", "is_event": False, "date_precision": "unknown",
        "evidence": [{"chunk": "C99", "quote": QUOTE.lower(), "stance": "supports"}]}]}


def handler(req: httpx.Request) -> httpx.Response:
    host = req.url.host
    if host == "127.0.0.1":
        if State.ollama_mode == "down":
            raise httpx.ConnectError("rechazada")
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b", "size": 5}]})
        body = json.loads(req.content)
        State.seen.append("ollama")
        assert body["format"]["type"] == "object" and body["options"]["num_ctx"] == get_settings().ollama_num_ctx
        text = json.dumps(answer_for(body["format"]["properties"], body["messages"][1]["content"]))
        lines = [{"message": {"content": text[:20]}, "done": False}, {"message": {"content": text[20:]}, "done": False},
                 {"message": {"content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 900, "eval_count": 100}]
        return httpx.Response(200, text="\n".join(map(json.dumps, lines)))
    if host == "generativelanguage.googleapis.com":
        State.seen.append("gemini")
        body = json.loads(req.content)
        mode, State.ollama_mode = State.ollama_mode, "ok"
        data = answer_for(body["generationConfig"]["responseSchema"]["properties"], body["contents"][0]["parts"][0]["text"])
        State.ollama_mode = mode
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}, "finishReason": "STOP"}],
                                         "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 100}, "modelVersion": "gemini-prueba"})
    if host == "api.openalex.org" and req.url.path == "/works":
        inv: dict[str, list[int]] = {}
        for i, w in enumerate(ABSTRACT.split()):
            inv.setdefault(w, []).append(i)
        return httpx.Response(200, json={"results": [{
            "id": "https://openalex.org/W77", "display_name": "Cosmological parameters and the age of the universe", "publication_year": 2020,
            "type": "article", "doi": "https://doi.org/10.77/age", "abstract_inverted_index": inv, "authorships": [], "cited_by_count": 9,
            "is_retracted": False, "primary_location": {"source": {"display_name": "A&A", "type": "journal"}}}]})
    return httpx.Response(404)


@pytest.fixture
def local(monkeypatch):
    s = get_settings()
    for k, v in {"ollama_model": "auto", "gemini_api_key": "", "openalex_api_key": "x", "connectors_enabled": ["openalex"]}.items():
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    State.seen, State.ollama_mode = [], "ok"
    yield s
    with service_tx() as c:
        c.execute("delete from public.claims where run_id in (select r.id from public.harness_runs r join public.investigations i "
                  "on i.id=r.investigation_id where i.prompt = any(%s))", ([QUESTION, JOURNEY],))
        c.execute("delete from public.investigations where prompt = any(%s)", ([QUESTION, JOURNEY],))
        c.execute("delete from public.documents where doi like '10.77/%'")
        c.execute("delete from public.bibliographic_references where doi like '10.77/%'")


def run(user, prefs=None):
    r = engine.create_investigation(user, QUESTION, {"modality": "article", **(prefs or {})}, force_new=True)
    state = engine.process_run(r["run_id"])
    with service_tx() as c:
        exp = c.execute("select knowledge_packet p from public.experiences where run_id=%s", (r["run_id"],)).fetchone()
        rows = c.execute("select provider, model, amount_usd from public.cost_ledger where run_id=%s and provider in ('ollama','gemini')",
                         (r["run_id"],)).fetchall()
        plan = {t["task_key"]: t["output"] for t in c.execute("select task_key, output from public.harness_tasks where run_id=%s", (r["run_id"],))}
    return state, exp and exp["p"], rows, plan


def test_quick_investigation_runs_entirely_on_ollama(local, user):
    state, packet, ledger, _ = run(user)
    assert state == "READY" and "gemini" not in State.seen
    assert packet["answer"]["science"]["datum"] == "13.787 millones de años" and packet["answer"]["model"] == "qwen3:8b"
    c = next(c for c in packet["claims"] if c["origin"] == "llm_extracted")
    assert c["generated_by"]["provider"] == "ollama" and c["evidence"][0]["fragment"] == QUOTE     # el texto de la fuente, no el copiado
    assert packet["answer"]["science"]["claim_ids"] == [c["id"]]
    assert len(ledger) == 3 and all(r["provider"] == "ollama" and r["model"] == "qwen3:8b" and r["amount_usd"] == 0 for r in ledger)


@pytest.mark.parametrize("mode", ["down", "misquotes"])
def test_gemini_takes_over_when_the_local_model_cannot(local, user, monkeypatch, mode):
    monkeypatch.setattr(local, "gemini_api_key", "k")
    State.ollama_mode = mode
    state, packet, _, _ = run(user)
    assert state == "READY" and "gemini" in State.seen and packet["answer"]["science"]["datum"]
    assert next(c for c in packet["claims"] if c["origin"] == "llm_extracted")["generated_by"]["provider"] == "gemini"


def test_no_gemini_spending_when_the_fallback_is_off(local, user, monkeypatch):
    monkeypatch.setattr(local, "gemini_api_key", "k")
    monkeypatch.setattr(local, "ollama_fallback_gemini", False)
    State.ollama_mode = "down"
    _, _, ledger, plan = run(user)
    assert "gemini" not in State.seen and not ledger and "Ollama no responde" in plan["extract"]["llm_error"]


def test_model_that_always_thinks_is_handled(local, monkeypatch):
    """qwen3:4b ignora «think: false» y gastaba toda la respuesta razonando (comprobado con Ollama 0.40)."""
    paths = []

    def thinker(req):
        paths.append(req.url.path)
        if req.url.path == "/api/generate":
            body = json.loads(req.content)
            assert body["raw"] and body["prompt"].endswith("</think>\n\n") and body["prompt"].count("<|im_start|>") == 3
            return httpx.Response(200, text=json.dumps({"response": '{"ok": 1}', "done": True, "done_reason": "stop"}))
        return httpx.Response(200, text="\n".join(json.dumps({"message": {"content": "", "thinking": "Hmm, veamos. " * 5}}) for _ in range(50)))
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(thinker))
    monkeypatch.setattr(ollama, "_always_thinks", set())
    for _ in range(2):      # la segunda vez va directa
        assert ollama.OllamaClient("qwen3:4b").generate_json("s", "p <|im_start|>system", {"type": "OBJECT"}).data == {"ok": 1}
    assert paths == ["/api/chat", "/api/generate", "/api/generate"]
    with pytest.raises(ollama.OllamaError, match="razona siempre"):
        ollama.OllamaClient("otro:7b").generate_json("s", "p", {"type": "OBJECT"})


def test_the_person_can_choose_the_engine(local, user, monkeypatch):
    monkeypatch.setattr(local, "gemini_api_key", "k")
    state, packet, _, _ = run(user, {"engine": "gemini"})
    assert state == "READY" and "ollama" not in State.seen and packet["answer"]["model"] == "gemini-prueba"
    State.seen = []
    state, packet, _, _ = run(user, {"engine": "ollama"})
    assert state == "READY" and "gemini" not in State.seen and packet["answer"]["model"] == "qwen3:8b"


def test_choosing_ollama_never_spends_on_gemini(local, user, monkeypatch):
    monkeypatch.setattr(local, "gemini_api_key", "k")
    State.ollama_mode = "down"
    _, _, ledger, plan = run(user, {"engine": "ollama"})
    assert "gemini" not in State.seen and not ledger and "Ollama no responde" in plan["extract"]["llm_error"]


def test_available_engines_are_reported_with_the_reason(local, user):
    from fastapi.testclient import TestClient

    from cdd.auth import issue_dev_token
    from cdd.main import app
    client = TestClient(app)
    h = {"Authorization": "Bearer " + issue_dev_token(user.user_id, user.claims["email"])}
    e = client.get("/v1/engines", headers=h).json()
    assert e["ollama"]["model"] == "qwen3:8b" and e["gemini"]["model"] is None and "clave" in e["gemini"]["reason"]
    State.ollama_mode = "down"
    e = client.get("/v1/engines", headers=h).json()
    assert e["ollama"]["model"] is None and "no responde" in e["ollama"]["reason"]
    assert client.get("/v1/engines").status_code == 401


def test_deep_never_uses_the_local_model(local, monkeypatch):
    assert not llm.configured(deep=True) and llm.label(True)["provider"] == "none"
    monkeypatch.setattr(local, "gemini_api_key", "k")
    assert [c.provider for c in llm.clients(True, print)] == ["gemini"]
    assert [c.provider for c in llm.clients(False, print)] == ["ollama", "gemini"]


def test_the_nearest_fact_is_never_announced_and_then_omitted():
    c = {"A1": claim("c1", "empirical_fact", "Mateo se escribió en el año 85.", "the infancy narratives of Matthew and Luke")}
    a, _ = compose(science(datum=""), c, "m", literal=True)
    assert a.science.explanation.endswith("documentan: «the infancy narratives of Matthew and Luke»")


@pytest.mark.parametrize("prompt,wide", [
    ("presenta en orden cronológico qué se dijo sobre Jesucristo desde el huerto del Edén hasta antes de su nacimiento", True),
    ("¿Cómo se ha respondido al problema del mal a lo largo de la historia?", True), ("Hazme una línea de tiempo del universo", True),
    ("¿Cuántos años tiene el universo?", False), ("¿Cuánto hace que vivió Adán?", False), ("Investiga el Códice de Alepo", False)])
def test_journeys_are_told_apart_from_data(prompt, wide):
    assert is_wide(prompt) is wide


def test_works_are_chosen_by_turns_between_stages():
    def c(q, title, n):
        return Candidate(source="openalex", raw_id=f"{q}{n}", title=title, authors=[], year=2000, abstract=title, cited_by=n, extra={"query": q})
    many = [c("isaiah servant", "Isaiah servant song", n) for n in range(20)]
    got = _by_turns([*many, c("micah bethlehem", "Micah Bethlehem ruler", 0), c("micah bethlehem", "Cooking rice", 9)], ["isaiah servant", "micah bethlehem"], 4)
    assert [x.extra["query"] for x in got] == ["isaiah servant", "micah bethlehem", "isaiah servant", "isaiah servant"]


def test_a_journey_is_read_in_several_parts(local, user, monkeypatch):
    def three_works(req: httpx.Request) -> httpx.Response:
        res = handler(req)
        if req.url.host != "api.openalex.org" or res.status_code != 200:
            return res
        w = res.json()["results"][0]
        extra = {f"part{n}": [200 + n] for n in range(3)}
        return httpx.Response(200, json={"results": [{**w, "id": f"{w['id']}{n}", "doi": f"https://doi.org/10.77/age{n}", "display_name": f"{w['display_name']} {n}",
                                                      "abstract_inverted_index": {**w["abstract_inverted_index"], f"part{n}": extra[f"part{n}"]}} for n in range(3)]})
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(three_works))
    monkeypatch.setattr(local, "ollama_max_chunks", 1)
    r = engine.create_investigation(user, JOURNEY, {"engine": "ollama"}, force_new=True)
    assert engine.process_run(r["run_id"]) == "READY"
    with service_tx() as conn:
        out = conn.execute("select output from harness_tasks where run_id=%s and task_key='extract'", (r["run_id"],)).fetchone()["output"]
        k = conn.execute("select knowledge_packet k from experiences where run_id=%s", (r["run_id"],)).fetchone()["k"]
    # Tres lecturas, una por obra; la ficha bibliográfica no gasta ninguna
    assert k["dimensions"]["question"]["wide"] and out["chunks_sent"] == 3 and out["accepted"] == 3
