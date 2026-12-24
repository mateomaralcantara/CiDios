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
    long = False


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
    elif Model.long:
        k = len(Model.prompts)
        data = {"stance": "Con cautela", "claims": [], "text": "\n\n".join(f"Razón {chr(97 + k)}{chr(97 + i)}: " + "conviene comparar las copias con método y paciencia. " * 5 for i in range(25))}
    else:
        data = {"stance": "Se puede confiar con cautela", "claims": ["H1", "H999"], "text": "A mi juicio conviene comparar las copias (H1). Existen 98765 copias perdidas. Eso exige método."}
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}, "finishReason": "STOP"}],
                                     "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 200}, "modelVersion": "simulado"})


@pytest.fixture
def client(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "clave-de-prueba")
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    Model.prompts, Model.fail, Model.long = [], False, False
    with TestClient(app) as c:
        yield c
    with service_tx() as conn:      # el gasto simulado no debe contar en otras pruebas
        conn.execute("delete from public.cost_ledger where note='ChatDe'")
        conn.execute("delete from public.debates")


def opened(client, h, **extra):
    r = client.post("/v1/debates", json={"topic": TOPIC, "seats": SEATS, "engine": "gemini", "moderator": "Martín", **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_debate_from_opening_to_closing(client):
    h = tok(client, "user")
    d = opened(client, h)
    assert d["facts"] > 0 and [m["code"] for m in d["members"]] == SEATS
    url = f"/v1/debates/{d['id']}"
    assert client.post(url + "/close", headers=h).status_code == 409           # aún no han debatido
    assert client.post(url + "/turn", headers=h).status_code == 422             # nadie habla sin que le den la palabra
    assert client.post(url + "/turn", json={"speaker": "cosmologist"}, headers=h).status_code == 422
    assert [m["hand"]["kind"] for m in d["members"]] == ["first"] * 3
    for code in SEATS:
        d = client.post(url + "/turn", json={"speaker": code}, headers=h).json()
    assert [m["author"] for m in d["messages"]] == SEATS
    first = d["messages"][0]
    assert first["body"] == "A mi juicio conviene comparar las copias. Eso exige método."     # sin la cifra inventada ni la referencia interna
    assert len(first["facts"]) == 1 and first["facts"][0]["quote"] and d["members"][0]["stance"]
    d = client.post(url + "/messages", json={"text": f"{debate.BY_CODE['historian'].nick}, ¿qué opinas tú?"}, headers=h).json()
    hands = {m["code"]: m["hand"] for m in d["members"]}
    assert hands["historian"] == {"kind": "cited", "by": ["Martín"]} and hands["biblical_historian"] is None      # suena la campana de a quien se nombra
    d = client.post(url + "/turn", json={"speaker": "historian"}, headers=h).json()
    last = d["messages"][-1]
    assert last["author"] == "historian" and [x["name"] for x in last["reply_to"]] == ["Martín"]
    assert "¿qué opinas tú?" in Model.prompts[-1] and "Tu postura desde el principio" in Model.prompts[-1] and "respondes a Martín." in Model.prompts[-1]
    d = client.post(url + "/turn", json={"speaker": "biblical_historian", "reply_to": ["historian", "methodological_skeptic"]}, headers=h).json()
    nicks = [debate.BY_CODE[c].nick for c in ("historian", "methodological_skeptic")]
    assert f"respondes a {nicks[0]} y {nicks[1]}. Dirígete a cada uno por su nombre" in Model.prompts[-1]
    assert {m["code"]: m["hand"] for m in d["members"]}["historian"]["kind"] == "cited"      # ahora le han contestado
    d = client.post(url + "/close", headers=h).json()
    assert d["status"] == "closed" and "En qué coinciden" in d["messages"][-1]["body"] and "98765" not in d["messages"][-1]["body"]
    assert float(d["spent_usd"]) > 0 and client.post(url + "/turn", json={"speaker": "historian"}, headers=h).status_code == 409
    assert client.post(url + "/messages", json={"text": "Sigamos"}, headers=h).json()["status"] == "open"
    assert client.get("/v1/debates", headers=h).json()[0]["messages"] == 8


def test_debates_are_private(client):
    d = opened(client, tok(client, "user"))
    other = tok(client, "user2")
    url = f"/v1/debates/{d['id']}"
    assert client.get(url, headers=other).status_code == 404
    assert client.post(url + "/turn", json={"speaker": "historian"}, headers=other).status_code == 404
    assert client.put(url + "/seats", json={"seats": SEATS}, headers=other).status_code == 404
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
    assert client.post("/v1/debates/suggest", json={"topic": TOPIC}, headers=h).json()["seats"] == [m["code"] for m in d["members"]]
    assert len(d["members"]) == 4                                              # sin elegir, se convoca a los del tema
    url = f"/v1/debates/{d['id']}"
    Model.fail = True
    turn = {"speaker": d["members"][0]["code"]}
    r = client.post(url + "/turn", json=turn, headers=h)
    assert r.status_code == 503 and r.json()["detail"]
    Model.fail = False
    with service_tx() as conn:
        conn.execute("update public.debates set busy_until = now() + interval '1 minute' where id=%s", (d["id"],))
    assert client.post(url + "/turn", json=turn, headers=h).status_code == 409   # no hablan dos a la vez
    with service_tx() as conn:
        conn.execute("update public.debates set busy_until = null where id=%s", (d["id"],))
    monkeypatch.setattr(get_settings(), "debate_budget_usd", 0.0)
    assert "tope de gasto" in client.post(url + "/turn", json=turn, headers=h).json()["detail"]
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


def test_the_moderator_sets_the_length(client):
    h = tok(client, "user")
    url = f"/v1/debates/{opened(client, h)['id']}"
    Model.long = True

    def give(**extra):
        return client.post(url + "/turn", json={"speaker": "historian", **extra}, headers=h)
    words = [give(**x).json()["messages"][-1]["words"] for x in ({}, {}, {"words": 100}, {"minutes": 1}, {"minutes": 5})]
    for got, limit in zip(words, (500, 300, 100, 140, 700), strict=True):
        assert limit * 0.85 <= got <= limit
    assert len(Model.prompts) == 5 and "nunca más de 500" in Model.prompts[0] and "nunca más de 700" in Model.prompts[-1]
    for bad in ({"words": 501}, {"words": 5}, {"minutes": 8}, {"minutes": 0}):
        assert give(**bad).status_code == 422


def test_cutting_respects_sentences():
    assert debate.fit("Uno dos tres. Cuatro cinco.\n\nSeis siete.", 5) == "Uno dos tres. Cuatro cinco."
    assert debate.fit("Uno dos tres. Cuatro cinco.\n\nSeis siete.", 4) == "Uno dos tres."
    assert debate.fit("Uno dos tres cuatro.", 2) == "Uno dos…" and debate.fit("A b.\n\nC d.", 9) == "A b.\n\nC d."


def test_the_table_changes_between_rounds(client):
    h = tok(client, "user")
    d = opened(client, h)
    url = f"/v1/debates/{d['id']}"
    r = client.put(url + "/seats", json={"seats": ["historian", "archaeologist"]}, headers=h)
    assert [m["code"] for m in r.json()["members"]] == ["historian", "archaeologist"]
    assert client.post(url + "/turn", json={"speaker": "biblical_historian"}, headers=h).status_code == 422
    for bad in (["historian"], ["historian", "nadie"]):
        assert client.put(url + "/seats", json={"seats": bad}, headers=h).status_code == 422


def test_a_concept_is_not_a_call_to_a_participant():
    assert debate.named_in("Logos, no estoy de acuerdo.", ["logic_analyst"]) == ["logic_analyst"]
    assert debate.named_in("Juan habla del Logos y el Logos se hizo carne.", ["logic_analyst"]) == []


def test_every_agent_has_an_id_and_a_code_that_can_call_them(client):
    assert len({a.tag for a in debate.BY_CODE.values()}) == len(debate.BY_CODE)
    h = tok(client, "user")
    d = opened(client, h)
    listed = client.get("/v1/debates/participants", headers=h)
    assert listed.status_code == 200 and {x["code"] for x in listed.json()} == set(debate.DEBATERS)
    member = d["members"][1]
    spec = debate.BY_CODE["historian"]
    assert member["id"] == spec.number and member["tag"] == spec.tag and spec.tag.endswith(f"-{spec.number:03d}")
    d = client.post(f"/v1/debates/{d['id']}/messages", json={"text": f"Pregunta para {spec.tag}: ¿qué fuentes hay?"}, headers=h).json()
    assert [x["code"] for x in d["messages"][-1]["reply_to"]] == ["historian"]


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
