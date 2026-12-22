"""Fallos reales de producción: reinicios a mitad de una investigación, base caída y peticiones malformadas."""
from __future__ import annotations

import time

import psycopg
import pytest
from fastapi.testclient import TestClient

from cdd import db, main
from cdd.config import get_settings
from cdd.db import DatabaseMisconfigured, DatabaseUnavailable, service_tx
from cdd.harness import engine
from cdd.main import app

PROMPT = "Investiga el Códice Sinaítico y su datación"


class ProcessKilled(BaseException):
    """Simula que el sistema mata el proceso: nadie llega a limpiar nada."""


def q(sql, *args):
    with service_tx() as c:
        return c.execute(sql, args).fetchone()


@pytest.fixture(autouse=True)
def empty_queue():
    with service_tx() as c:
        c.execute("update public.harness_runs set queued=false, worker_lease_until=null")


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def crash_at(monkeypatch, user, agent):
    """Lanza una investigación cuyo worker muere mientras ejecuta `agent`."""
    run_id = engine.create_investigation(user, PROMPT, force_new=True)["run_id"]

    def die(_ctx):
        raise ProcessKilled
    with monkeypatch.context() as m:
        m.setitem(engine.AGENT_FUNCTIONS, agent, die)
        assert engine.claim_next_run() == run_id
        with pytest.raises(ProcessKilled):
            engine.process_run(run_id)
    return run_id


def expire(run_id):
    with service_tx() as c:
        c.execute("update public.harness_runs set worker_lease_until = now() - interval '1 second' where id=%s", (run_id,))


def test_run_is_recovered_after_the_server_dies(monkeypatch, user):
    run_id = crash_at(monkeypatch, user, "citation_verifier")
    assert engine.claim_next_run() is None          # mientras el arrendamiento siga vigente nadie se la quita
    expire(run_id)
    assert engine.claim_next_run() == run_id
    assert engine.process_run(run_id) == "READY"
    events = [r["event_type"] for r in _events(run_id)]
    assert {"run_recovered", "task_interrupted", "checkpoint_reused"} <= set(events)
    assert q("select count(*) n from public.experiences where run_id=%s", run_id)["n"] == 1
    engine.release_lease(run_id)
    assert engine.claim_next_run() is None


def _events(run_id):
    with service_tx() as c:
        return c.execute("select * from public.harness_events where run_id=%s order by id", (run_id,)).fetchall()


def test_task_that_always_kills_the_server_ends_in_failed(monkeypatch, user):
    run_id = crash_at(monkeypatch, user, "citation_verifier")
    with service_tx() as c:
        c.execute("update public.harness_tasks set attempts=3 where run_id=%s and status='running'", (run_id,))
    expire(run_id)
    assert engine.claim_next_run() == run_id
    assert engine.process_run(run_id) == "FAILED"


def test_crash_cannot_bypass_owner_approval(monkeypatch, user, reset_costs):
    with service_tx() as c:
        c.execute("update public.agent_definitions set unit_cost_usd=0.4 where code='timeline_director'")
        c.execute("update public.budget_policies set auto_approve_below_usd=0.1 where scope='investigation'")
    run_id = engine.create_investigation(user, PROMPT + " en una línea de tiempo", force_new=True)["run_id"]

    def die(_run_id):
        raise ProcessKilled
    with monkeypatch.context() as m:                 # muere justo entre guardar el plan y pedir la aprobación
        m.setattr(engine, "_budget_gate", die)
        engine.claim_next_run()
        with pytest.raises(ProcessKilled):
            engine.process_run(run_id)
    assert engine.process_run(run_id) == "AWAITING_APPROVAL"


def test_worker_survives_database_errors_and_stops_cleanly(monkeypatch):
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise psycopg.OperationalError("base caída")
        return None
    monkeypatch.setattr(engine, "claim_next_run", flaky)
    w = engine.Worker(0.01)
    w.start()
    deadline = time.time() + 5
    while len(calls) < 5 and time.time() < deadline:
        time.sleep(0.01)
    assert w.is_alive() and len(calls) >= 5
    w.stop()
    w.join(5)
    assert not w.is_alive()


def test_worker_keeps_lease_when_processing_blows_up(monkeypatch):
    """Si la base cae a mitad, el hilo no muere y la ejecución conserva el arrendamiento para poder retomarse."""
    released, claims = [], ["run-1"]
    monkeypatch.setattr(engine, "claim_next_run", lambda: claims.pop() if claims else None)
    monkeypatch.setattr(engine, "release_lease", released.append)

    def boom(_run_id):
        raise psycopg.OperationalError("base caída")
    monkeypatch.setattr(engine, "process_run", boom)
    w = engine.Worker(0.01)
    w.start()
    time.sleep(0.2)
    assert w.is_alive() and released == []
    w.stop()
    w.join(5)


def test_heartbeat_renews_the_lease(monkeypatch, user):
    run_id = engine.create_investigation(user, PROMPT, force_new=True)["run_id"]
    engine.claim_next_run()
    expire(run_id)
    monkeypatch.setattr(engine, "HEARTBEAT_S", 0.02)
    with engine._heartbeat(run_id):
        time.sleep(0.2)
    assert q("select worker_lease_until > now() ok from public.harness_runs where id=%s", run_id)["ok"]


def test_api_starts_degraded_without_database_and_recovers(monkeypatch):
    s = get_settings()
    good = s.database_url
    db.close_pool()
    monkeypatch.setattr(s, "env", "production")
    # puerto cerrado en una IP que no es «localhost» (esa configuración sí debe impedir el arranque)
    monkeypatch.setattr(s, "database_url", "postgresql://u:p@127.0.0.2:1/x")
    with TestClient(app) as c:
        h = c.get("/v1/health")
        assert h.status_code == 200 and h.json()["status"] == "degraded" and h.json()["database"] == "unavailable"
        monkeypatch.setattr(db.get_pool(), "timeout", 0.2)
        r = c.get("/v1/topics", headers={"Origin": "http://localhost:3000"})
        assert r.status_code == 503 and "base de datos" in r.json()["detail"]
        assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    monkeypatch.setattr(s, "env", "test")
    monkeypatch.setattr(s, "database_url", good)
    with TestClient(app) as c:
        assert c.get("/v1/health").json()["status"] == "ok"


def test_wrong_configuration_still_prevents_startup(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "env", "production")
    monkeypatch.setattr(s, "database_url", "postgresql://postgres@localhost:5432/cdd")
    with pytest.raises(DatabaseMisconfigured), TestClient(app):
        pass
    monkeypatch.setattr(s, "env", "development")
    monkeypatch.setattr(s, "database_url", "postgresql://u:p@127.0.0.2:1/x")
    with pytest.raises(DatabaseUnavailable), TestClient(app):
        pass


@pytest.mark.parametrize("path", ["/v1/claims/x", "/v1/library/documents/x", "/v1/experiences/x", "/v1/experiences/x/export"])
def test_malformed_ids_are_404_not_500(client, path):
    assert client.get(path).status_code == 404


def test_null_bytes_are_422_not_500(client):
    assert client.get("/v1/library/search", params={"q": "abc\x00def"}).status_code == 422


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    from cdd.api import v1

    def boom(*_a):
        raise RuntimeError("secreto interno")
    monkeypatch.setattr(v1, "claims_by_topic", boom)
    r = client.get("/v1/topics/biblia-manuscritos-critica-textual", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 500 and "secreto" not in r.text
    assert r.headers["access-control-allow-origin"]


def test_token_in_url_is_ignored(client):
    t = client.post("/v1/auth/dev-token", json={"user": "owner"}).json()["access_token"]
    assert client.get("/v1/me", params={"access_token": t}).json()["role"] == "anon"


def test_rate_limit_cannot_be_evaded_and_is_readable_by_the_web(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "rate_limit_per_minute", 2)
    monkeypatch.setattr(s, "client_ip_header", "cf-connecting-ip")
    main._hits.clear()
    try:
        res = [client.get("/v1/me", headers={"CF-Connecting-IP": "9.9.9.9", "X-Forwarded-For": f"1.1.1.{i}",
                                             "Origin": "http://localhost:3000"}) for i in range(3)]
        assert [r.status_code for r in res] == [200, 200, 429]
        assert res[2].headers["access-control-allow-origin"] == "http://localhost:3000"
        assert client.get("/v1/me", headers={"CF-Connecting-IP": "8.8.8.8"}).status_code == 200
    finally:
        main._hits.clear()


def test_stream_resumes_after_last_event(client, user):
    run_id = engine.create_investigation(user, PROMPT, force_new=True)["run_id"]
    engine.process_run(run_id)
    h = {"Authorization": f"Bearer {client.post('/v1/auth/dev-token', json={'user': 'user'}).json()['access_token']}"}
    last = _events(run_id)[-1]["id"]
    body = client.get(f"/v1/runs/{run_id}/stream", params={"after": last - 1}, headers=h).text
    assert body.count("event: harness") == 1 and f"id: {last}\n" in body


def test_share_alike_full_text_is_not_relicensed():
    from cdd.connectors.europepmc import fulltext_license_code
    assert fulltext_license_code("CC BY") == "CC-BY-4.0"
    assert fulltext_license_code("cc by-sa") is None


def test_arxiv_retries_once_when_throttled(monkeypatch):
    import httpx

    from cdd.connectors import arxiv
    replies = [httpx.Response(429), httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title></entry></feed>')]
    monkeypatch.setattr(arxiv, "RETRY_S", 0)
    c = arxiv.ArxivConnector(httpx.Client(transport=httpx.MockTransport(lambda _r: replies.pop(0))))
    rep = c.search("dead sea scrolls")
    assert rep.ok and rep.candidates[0].title == "T"
