"""ChatDe y las biografías: turnos, posturas, lo que se admite decir, límites y privacidad."""
from __future__ import annotations

import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from cdd import debate, net
from cdd.config import get_settings
from cdd.db import service_tx
from cdd.harness.agents import biography
from cdd.main import app

from .test_api import tok

TOPIC = "¿Son fiables los manuscritos antiguos de la Biblia?"
SEATS = ["biblical_historian", "historian", "methodological_skeptic"]


class Model:
    prompts: list[str] = []
    fail = False


def handler(req: httpx.Request) -> httpx.Response:
    if req.url.host != "generativelanguage.googleapis.com":
        return httpx.Response(404)
    if Model.fail:
        return httpx.Response(400, json={"error": {"message": "fallo simulado"}})
    body = json.loads(req.content)
    system, prompt = body["systemInstruction"]["parts"][0]["text"], body["contents"][0]["parts"][0]["text"]
    Model.prompts.append(system + prompt)
    if "agree" in body["generationConfig"]["responseSchema"]["properties"]:
        data = {"claims": ["H1"], "agree": ["Las copias se pueden comparar."], "disagree": ["Se perdieron 98765 copias."], "missing": []}
    else:
        data = {"stance": "Se puede confiar con cautela", "claims": ["H1", "H999"], "text": "A mi juicio conviene comparar las copias (H1). Existen 98765 copias perdidas. Eso exige método."}
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}, "finishReason": "STOP"}],
                                     "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 200}, "modelVersion": "simulado"})


@pytest.fixture
def client(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "clave-de-prueba")
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    Model.prompts, Model.fail = [], False
    with TestClient(app) as c:
        yield c
    with service_tx() as conn:      # el gasto simulado no debe contar en otras pruebas
        conn.execute("delete from public.cost_ledger where note='ChatDe'")
        conn.execute("delete from public.debates")


def opened(client, h, **extra):
    r = client.post("/v1/debates", json={"topic": TOPIC, "seats": SEATS, "engine": "gemini", **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_debate_from_opening_to_closing(client):
    h = tok(client, "user")
    d = opened(client, h)
    assert d["facts"] > 0 and [m["code"] for m in d["members"]] == SEATS
    url = f"/v1/debates/{d['id']}"
    assert client.post(url + "/close", headers=h).status_code == 409           # aún no han debatido
    for _ in SEATS:
        d = client.post(url + "/turn", headers=h).json()
    assert [m["author"] for m in d["messages"]] == SEATS                       # hablan todos antes de repetir
    first = d["messages"][0]
    assert first["body"] == "A mi juicio conviene comparar las copias. Eso exige método."     # sin la cifra inventada ni la referencia interna
    assert len(first["facts"]) == 1 and first["facts"][0]["quote"] and d["members"][0]["stance"]
    d = client.post(url + "/messages", json={"text": f"{debate.BY_CODE['historian'].nick}, ¿qué opinas tú?"}, headers=h).json()
    d = client.post(url + "/turn", headers=h).json()
    assert d["messages"][-1]["author"] == "historian"                          # contesta a quien se nombra
    assert "¿qué opinas tú?" in Model.prompts[-1] and "Tu postura desde el principio" in Model.prompts[-1]
    d = client.post(url + "/close", headers=h).json()
    assert d["status"] == "closed" and "En qué coinciden" in d["messages"][-1]["body"] and "98765" not in d["messages"][-1]["body"]
    assert float(d["spent_usd"]) > 0 and client.post(url + "/turn", headers=h).status_code == 409
    assert client.post(url + "/messages", json={"text": "Sigamos"}, headers=h).json()["status"] == "open"
    assert client.get("/v1/debates", headers=h).json()[0]["messages"] == 7


def test_debates_are_private(client):
    d = opened(client, tok(client, "user"))
    other = tok(client, "user2")
    url = f"/v1/debates/{d['id']}"
    assert client.get(url, headers=other).status_code == 404
    assert client.post(url + "/turn", headers=other).status_code == 404
    assert client.post(url + "/messages", json={"text": "hola"}, headers=other).status_code == 404
    assert client.delete(url, headers=other).status_code == 404
    assert client.get(url).status_code == 401
    assert client.get("/v1/debates", headers=other).json() == []
    assert client.delete(url, headers=tok(client, "user")).status_code == 204


def test_limits_and_failures_are_explained(client, monkeypatch):
    h = tok(client, "user")
    for bad in (["historian"], ["historian", "council_chair"], ["historian", "nadie"]):
        assert client.post("/v1/debates", json={"topic": TOPIC, "seats": bad}, headers=h).status_code == 422
    assert client.post("/v1/debates", json={"topic": TOPIC, "run_id": "00000000-0000-4000-8000-000000000009"}, headers=h).status_code == 404
    d = opened(client, h, seats=None)
    assert len(d["members"]) == 4                                              # sin elegir, se convoca a los del tema
    url = f"/v1/debates/{d['id']}"
    Model.fail = True
    r = client.post(url + "/turn", headers=h)
    assert r.status_code == 503 and r.json()["detail"]
    Model.fail = False
    with service_tx() as conn:
        conn.execute("update public.debates set busy_until = now() + interval '1 minute' where id=%s", (d["id"],))
    assert client.post(url + "/turn", headers=h).status_code == 409            # no hablan dos a la vez
    with service_tx() as conn:
        conn.execute("update public.debates set busy_until = null where id=%s", (d["id"],))
    monkeypatch.setattr(get_settings(), "debate_budget_usd", 0.0)
    assert "tope de gasto" in client.post(url + "/turn", headers=h).json()["detail"]
    assert client.get(url, headers=h).json()["messages"] == []


def test_a_debate_seats_both_faith_and_science(client):
    h = tok(client, "user")
    for topic in ("¿Hay conflicto entre el Big Bang y la creación?", "¿Existe el libre albedrío?", "¿Qué dice el Corán sobre María?"):
        seats = {m["code"] for m in opened(client, h, topic=topic, seats=None)["members"]}
        assert len(seats) == 4 and seats & set(debate.FAITH) and seats & set(debate.NATURE), topic


def test_facts_of_an_investigation_are_dropped_if_the_topic_changes(client, owner):
    from cdd.harness import engine

    from .conftest import FINAL_PROMPT
    h = tok(client, "owner")
    run_id = client.post("/v1/investigations", json={"prompt": FINAL_PROMPT, "force_new": True}, headers=h).json()["run_id"]
    assert engine.process_run(run_id) == "READY"
    assert opened(client, h, topic=FINAL_PROMPT[:300], run_id=run_id)["run"]["id"] == run_id
    other = opened(client, h, topic="¿Existe el libre albedrío?", run_id=run_id)
    assert other["run"] is None and other["facts"] == 0


def test_the_agents_of_a_debate_exist():
    assert set(debate.DEBATERS) <= set(debate.BY_CODE) and debate.MODERATOR not in debate.DEBATERS


# ------------------------------------------------------------------ biografías
def when(time, precision=9, rank="normal"):
    return {"rank": rank, "mainsnak": {"datavalue": {"value": {"time": time, "precision": precision}}}}


def entity(i, title, human=True, **claims):
    return {"id": i, "descriptions": {"es": {"value": "descripción"}}, "sitelinks": {"eswiki": {"title": title}} if title else {},
            "claims": {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5" if human else "Q7"}}}}], **claims}}


@pytest.mark.parametrize(("entities", "expected"), [
    ([entity("Q1", "Ana Ruiz", P569=[when("-0384-01-01T00:00:00Z")], P570=[when("+1300-00-00T00:00:00Z", 7)]), entity("Q2", "Ana Ruiz (atleta)")], ("384 a. C.", "siglo XIII")),
    ([entity("Q1", "Ana Ruiz", P569=[when("+1201-01-01T00:00:00Z", 7), when("+1210-01-01T00:00:00Z", 8)])], ("siglo XIII o hacia 1210", "")),
    ([entity("Q1", "Ana Ruiz (atleta)")], None), ([entity("Q1", "Ana Ruiz", human=False)], None), ([], None)])
def test_only_an_unmistakable_person_gets_a_record(entities, expected):
    def wikidata(req):
        if req.url.params["action"] == "wbsearchentities":
            return httpx.Response(200, json={"search": [{"id": e["id"], "label": "Ana Ruiz"} for e in entities] + [{"id": "Q9", "label": "Ana Ruiz Gómez"}]})
        assert re.fullmatch(r"(Q[12]\|?)+", req.url.params["ids"])
        return httpx.Response(200, json={"entities": {e["id"]: e for e in entities}})
    with httpx.Client(transport=httpx.MockTransport(wikidata)) as c:
        r = biography.lookup(c, "Ana Ruiz")
    assert (r and (r["born"], r["died"])) == expected
    assert r is None or r["article"] == "https://es.wikipedia.org/wiki/Ana_Ruiz"


def test_the_plain_answer_survives_without_a_scientific_datum():
    from cdd.harness.agents.answer import compose
    claim = {"id": "c1", "category": "religious_belief", "statement": "Una tradición sitúa la creación hace 6000 años", "date_label": None, "date_start": None, "date_end": None,
             "evidence": [{"exact_fragment": "hace 6000 años", "document_id": "d"}]}
    raw = {"science": {"claims": []}, "others": [], "plain": {"claims": ["A1"], "text": "Una tradición habla de 6000 años. La ciencia da 13800 millones."}}
    answer, _ = compose(raw, {"A1": claim}, "simulado")
    assert answer.text == "Una tradición habla de 6000 años." and answer.text_claim_ids == ["c1"] and not answer.science.datum
