"""Agentes, skills y Consejo: quién se convoca, con qué criterio lee cada uno y qué se admite de su deliberación."""
from __future__ import annotations

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from cdd import net
from cdd.config import get_settings
from cdd.connectors.registry import CONNECTORS
from cdd.db import service_tx
from cdd.export_agents import render
from cdd.harness import council, skills
from cdd.harness.agents import deep, extraction
from cdd.harness.agents.deliberation import balance, points, views
from cdd.harness.agents.governance import _fold, _topic
from cdd.harness.engine import AGENT_FUNCTIONS
from cdd.harness.registry import AGENTS, BY_CODE, OPERATIONAL, SPECIALIST_CODES, STANDALONE
from cdd.main import app
from cdd.paths import repo_root

from . import test_deep_research as dr
from .test_deep_research import deep_env, leave_no_trace  # noqa: F401 — fixtures

ALL = set(SPECIALIST_CODES)


def summon(q: str, n: int = 5) -> list[str]:
    f = _fold(q)
    return council.convene(f, _topic(f), ALL, n)


def test_every_working_agent_exists_and_has_identity():
    assert {a.code for a in OPERATIONAL} == set(AGENT_FUNCTIONS) | STANDALONE          # ninguno se anuncia sin estar programado, ni al revés
    known = skills.load()
    for a in AGENTS:
        assert a.nick and a.mission and all(s in known for s in a.skills)
        assert a.status != "operational" or a.execution_model != "llm" or a.skills, a.code
    assert {s for a in AGENTS for s in a.skills} == set(known)            # no hay skills que nadie use


def test_each_specialist_has_its_own_discipline():
    first = [BY_CODE[c].skills[0] for c in SPECIALIST_CODES]
    assert len(set(first)) == len(first)
    for c in SPECIALIST_CODES:
        d = council.discipline(c)
        assert d.kind == "disciplina" and len(d.rules) >= 5 and d.keywords and d.vocabulary
        assert set(d.sources) <= set(CONNECTORS) and set(d.allies) <= ALL - {c} and len(d.allies) >= 4


@pytest.mark.parametrize(("question", "leader"), [
    ("¿Cuál es la causa de la esquizofrenia?", "psychiatrist"), ("¿Qué edad tiene el universo?", "cosmologist"),
    ("¿Qué dice el Corán sobre María?", "islam_scholar"), ("¿Existe la reencarnación?", "asian_religions_scholar"),
    ("¿Es inmoral la eutanasia?", "ethicist"), ("historia de la Reforma protestante", "church_historian"),
    ("¿Demuestra algo sobre Dios el teorema de Gödel?", "mathematician"), ("¿Quién fue Adán?", "comparative_theologian"), ("¿Cuándo nació el mundo?", "cosmologist"),
    ("¿Qué enseña la Iglesia católica sobre el purgatorio?", "catholic_theologian"), ("¿Cuál es la mejor defensa de la fe cristiana?", "christian_apologist"),
    ("¿Qué demuestran las excavaciones de Jericó?", "archaeologist"), ("zzz", "philosopher_of_religion")])
def test_the_right_specialist_leads(question, leader):
    seats = summon(question)
    assert seats[0] == leader and len(seats) == len(set(seats)) == 5


def test_council_is_diverse_and_respects_disabled_agents():
    adam = summon("¿Quién fue Adán?")
    assert {"evolutionary_biologist", "biblical_historian"} <= set(adam)
    f = _fold("¿Cuál es la causa de la esquizofrenia?")
    assert council.convene(f, None, ALL - {"psychiatrist"}, 5)[0] == "psychologist"
    assert council.convene(f, None, set(), 5) == [] and council.convene(f, None, ALL, 1) == ["psychiatrist"]


def test_skills_reach_the_instructions():
    psy, cosmo = extraction._instructions("psychiatrist"), extraction._instructions("cosmologist")
    assert "nunca des pauta de tratamiento" in psy and "Prudencia clínica" in psy and "tratamiento" not in cosmo
    local = extraction._instructions("psychiatrist", local=True)
    assert "Psiquiatría" in local and "Prudencia clínica" not in local
    with pytest.raises(ValueError):
        skills.parse("x", "---\nname: X\nkind: inventada\n---\n- regla\n")
    assert skills.parse("x", "---\r\nname: X\r\nkind: metodo\r\n---\r\n- una\r\n  regla\r\n").rules == ("una regla",)


def test_readings_go_to_their_specialist_and_nothing_is_left_unread():
    disc = {"subquestions": [{"question": "a", "queries": ["q"], "seat": "historian"}, {"question": "b", "queries": ["r"], "seat": "geneticist"}],
            "documents": [{"document_id": "d0", "facet": 0}, {"document_id": "d1", "facet": 1}]}
    batches = [[{"doc_id": "d0"}], [{"doc_id": "d1"}], [{"doc_id": "d1"}]]
    seats = ["geneticist", "historian", "jurist", "geneticist"]
    given = [deep.batch_for(i, batches, disc, seats) for i in range(1, 5)]
    assert given == [1, 0, None, 2]
    assert sorted(x for x in (deep.batch_for(i, batches, {}, seats) for i in range(1, 5)) if x is not None) == [0, 1, 2]


def test_with_few_works_every_specialist_still_reads():
    disc = {"subquestions": [{"question": str(i), "queries": ["cosmic"], "seat": s} for i, s in enumerate(summon("¿Quién fue Adán?"))],
            "documents": [{"document_id": f"d{i}", "facet": i % 5, "relevance": 0.5} for i in range(40)]}
    rows = [{"doc_id": f"d{i}", "locator": "Resumen", "ordinal": 1, "content": "cosmic"} for i in range(40)]
    seats = [s["seat"] for s in disc["subquestions"]] * 2
    batches = deep.reading_batches(rows, disc, 10, 40, least=5)
    assert len(batches) == 5 and sum(map(len, batches)) == 40
    assert all(deep.batch_for(i, batches, disc, seats) == i - 1 for i in range(1, 6))
    assert len(deep.reading_batches(rows[:6], disc, 10, 40, least=5)) == 1


# ------------------------------------------------------------------ lo que el Consejo no puede hacer
def claim(i, agent, quote="hecho", stance="supports", category="empirical_fact", title="Obra"):
    return {"id": str(i), "slug": str(i), "statement": quote, "category": category, "generated_by": {"agent": agent}, "origin": "llm_extracted",
            "evidence": [{"stance": stance, "exact_fragment": quote, "document_title": title}]}


def test_points_need_real_claims_and_their_figures():
    refs = {"A1": claim(1, "historian", "in 1905 he wrote"), "A2": claim(2, "geneticist")}
    raw = [{"claims": ["A1"], "text": "Lo escribió en 1905 (A1). Vendió 900 copias.", "kind": "x"}, {"claims": ["A9"], "text": "Nada."},
           {"claims": "A1", "text": "Mal formado."}, "basura", {"claims": ["A2"], "text": "Tuvo 12 hijos."}]
    out = points(raw, refs, author="n")
    assert [(p.text, p.claim_ids) for p in out] == [("Lo escribió en 1905.", ["1"])]
    assert points(raw, refs, author="n", least=2) == [] and points(None, refs, author="n") == []


def test_a_voice_cannot_borrow_from_another():
    refs = {"A1": claim(1, "historian"), "A2": claim(2, "geneticist")}
    out = views([{"specialist": "Clío", "claims": ["A2"], "text": "Ajeno."}, {"specialist": "Hélix", "claims": ["A1", "A2"], "text": "Propio."}],
                refs, ["historian", "geneticist"])
    assert [(p.author, p.claim_ids) for p in out] == [("geneticist", ["2"])]


def test_balance_declares_what_is_missing():
    b = balance([claim(i, "historian") for i in range(6)], ["historian", "geneticist"])
    text = " ".join(b["notes"])
    assert "una sola obra" in text and "mismo tipo" in text and "evidencia en contra" in text and "Hélix" in text
    mixed = [claim(i, "historian", title=f"O{i}", stance="supports", category=c) for i, c in
             enumerate(["empirical_fact", "religious_belief", "philosophical_argument", "empirical_fact", "religious_belief"])]
    mixed[0]["evidence"].append({"stance": "challenges", "exact_fragment": "x", "document_title": "Z"})
    assert balance(mixed, ["historian"])["notes"] == []


# ------------------------------------------------------------------ investigación profunda completa
def test_deep_run_deliberates(deep_env, owner):  # noqa: F811
    run_id, state = dr.run_deep(owner)
    packet, _, run, ledger = dr.packet_of(run_id)
    c = packet["council"]
    assert state == "READY" and run["spent_usd"] == ledger and packet["packet_version"] == "1.5.0"
    assert len(c["members"]) == 4 and c["members"][0]["name"] == "Urania" and dr.State.critics
    working = [m for m in c["members"] if m["claims"]]
    assert len(working) >= 3 and {v["author"] for v in c["views"]} == {m["code"] for m in working}
    by_id = {x["id"]: x for x in packet["claims"]}
    assert all(by_id[i]["generated_by"]["agent"] == v["author"] for v in c["views"] for i in v["claim_ids"])
    assert len(c["agreements"]) == 1 and len(c["tensions"]) == 1 and len(c["objections"]) == 1
    assert "777" not in c["objections"][0]["text"] and c["objections"][0]["kind"] == "Evidencia débil"
    assert c["conclusion"]["text"] == "La explicación ha cambiado muchas veces."
    with service_tx() as conn:
        agents = {r["agent_code"] for r in conn.execute("select agent_code from public.harness_tasks where run_id=%s and task_key like 'extract%%' and task_key <> 'extract_recovery'", (run_id,))}
    assert len(agents) == 4             # la prueba usa 4 lecturas: una silla por lectura


def test_a_silent_council_does_not_stop_the_run(deep_env, owner, monkeypatch):  # noqa: F811
    def without_council(req):
        if req.url.host == "generativelanguage.googleapis.com" and b"del Consejo de CIENCIA" in req.content:
            return httpx.Response(400, json={"error": {"message": "caído"}})
        return dr.handler(req)
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(without_council))
    run_id, state = dr.run_deep(owner)
    packet, _, run, ledger = dr.packet_of(run_id)
    assert state == "READY" and run["spent_usd"] == ledger
    assert packet["council"]["views"] == [] and packet["council"]["conclusion"] is None and len(packet["claims"]) >= 40


def test_an_unexpected_error_in_the_council_is_not_fatal(deep_env, owner, monkeypatch):  # noqa: F811
    from cdd.harness.agents import deliberation

    def broken(*_a, **_k):
        raise IndexError("fallo inesperado")
    monkeypatch.setattr(deliberation, "_ask", broken)
    run_id, state = dr.run_deep(owner)
    packet, *_ = dr.packet_of(run_id)
    assert state == "READY" and packet["council"]["objections"] == [] and packet["council"]["balance"]["total"] >= 40
    assert all(m["found"] >= 9 for m in packet["council"]["members"])


def test_agents_are_public_and_documented():
    with TestClient(app) as client:
        got = client.get("/v1/agents")
        assert got.status_code == 200
        rows = {a["code"]: a for a in got.json()["agents"]}
        assert len(rows) == len(AGENTS) and rows["psychiatrist"]["working"] and all(a["working"] for a in rows.values())
        assert rows["psychiatrist"]["skills"][0]["name"] == "Psiquiatría"
    assert (repo_root() / "docs" / "AGENTS.md").read_text(encoding="utf-8") == render()      # python -m cdd.export_agents


def test_existing_local_database_is_updated_without_losing_data():
    from cdd.dbreset import reset, update_local
    url = get_settings().database_url.rsplit("/", 1)[0] + "/cdd_antigua"
    reset(url)
    with psycopg.connect(url, autocommit=True) as conn:       # como quedó en un PC con la versión anterior
        conn.execute("drop schema supabase_migrations cascade")
        conn.execute("alter table public.agent_definitions drop constraint agent_definitions_number_check")
        conn.execute("alter table public.agent_definitions add constraint agent_definitions_number_check check (number between 1 and 40)")
        conn.execute("insert into public.topics (slug, title, summary, sort_order) values ('mio','Mío','x',99)")
    assert update_local(url) == ["agent_council", "debates", "harvest", "chatde_mesa"] and update_local(url) == []
    with psycopg.connect(url, autocommit=True) as conn:
        from psycopg.rows import dict_row

        from cdd.seed import seed_agents
        conn.row_factory = dict_row
        seed_agents(conn)
        assert conn.execute("select count(*) n from public.agent_definitions").fetchone()["n"] == len(AGENTS)
        assert conn.execute("select count(*) n from public.topics where slug='mio'").fetchone()["n"] == 1
    with psycopg.connect(url.rsplit("/", 1)[0] + "/postgres", autocommit=True) as conn:
        conn.execute("drop database cdd_antigua with (force)")

