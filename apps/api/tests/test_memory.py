"""Memoria: nada se pierde, se puede buscar y las investigaciones nuevas aprovechan las anteriores."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from cdd.db import service_tx
from cdd.evidence.recall import relevance, terms
from cdd.harness import engine
from cdd.main import app
from cdd.memoria import Memory, dump

from .test_gemini_dimensions import external  # noqa: F401 — fixture

JESUS = ("Ciencia y Dios, presenta en orden cronológico qué se dijo sobre Jesucristo desde el huerto del Edén hasta antes de su nacimiento. "
         "Incluye las promesas, profecías, figuras simbólicas y textos bíblicos.")


@pytest.mark.parametrize("question,claim,earlier,useful", [
    ("¿Cuándo vivió el profeta Isaías?", "El libro de Isaías se atribuye a un profeta del siglo VIII a. C.", "¿Qué es el Siervo Sufriente?", True),
    ("¿Cuál es la edad de la Tierra?", "La Tierra tiene unos 4.540 millones de años de edad.", "¿Cómo se datan las rocas?", True),
    ("¿Cuál es la edad del universo?", "La edad de los olivos de Getsemaní es de unos 900 años.", "¿Son antiguos los olivos?", False),
    (JESUS, "El Códice Vaticano conserva textos griegos.", "¿Dónde está el Códice Vaticano?", False),
    (JESUS, "Isaías 53 se leyó como profecía mesiánica.", JESUS.lower(), True),
    ("¿Qué profecías mesiánicas hay en Isaías?", "Isaías anuncia al Mesías como Siervo Sufriente.", "¿Qué es el Siervo?", True),
    ("¿Qué es la gravedad cuántica?", "La gravedad de la crisis fue notable.", "¿Cuándo fue la crisis?", False),
    (JESUS, "Miqueas anuncia un gobernante nacido en Belén.", JESUS.lower(), True),
    ("¿Cuándo vivió Adán?", "La selección natural fue propuesta por Darwin.", "¿Quién propuso la evolución?", False),
])
def test_only_relevant_facts_are_recalled(question, claim, earlier, useful):
    assert (relevance(terms(question), terms(claim), terms(earlier)) > 0) is useful


def test_the_name_of_the_program_is_not_a_subject():
    assert not terms("Ciencia y Dios, presenta en orden cronológico") and "bibli" in terms(JESUS)


def _run(p, text, **prefs):
    r = engine.create_investigation(p, text, prefs, force_new=True)
    assert engine.process_run(r["run_id"]) == "READY"
    with service_tx() as c:
        return r["run_id"], c.execute("select knowledge_packet from experiences where run_id=%s", (r["run_id"],)).fetchone()["knowledge_packet"]


Q = "Según la cosmología, ¿qué evidencia hay de la inflación cósmica en el fondo cósmico de microondas?"


def test_a_new_investigation_uses_and_declares_what_was_learned(external, user, user2, monkeypatch):  # noqa: F811
    first, packet = _run(user, Q)
    learned = {c["id"] for c in packet["claims"] if c["origin"] == "llm_extracted"}
    assert learned and packet["dimensions"]["memory"]["claims"] == 0
    # Sin buscadores ni modelo, la memoria sigue respondiendo
    from cdd.config import get_settings
    monkeypatch.setattr(get_settings(), "connectors_enabled", [])
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    second, again = _run(user, Q + " Explícalo.")
    assert learned & {c["id"] for c in again["claims"]}
    assert again["dimensions"]["memory"]["claims"] > 0 and first in again["dimensions"]["memory"]["runs"]
    with TestClient(app) as client:
        h = {"Authorization": "Bearer " + client.post("/v1/auth/dev-token", json={"user": "user"}).json()["access_token"]}
        assert first in [m["run_id"] for m in client.get(f"/v1/runs/{second}", headers=h).json()["memory"]]
        # Otra persona no recibe nada de esa memoria
        other = engine.create_investigation(user2, Q, {}, force_new=True)["run_id"]
        engine.process_run(other)
        with service_tx() as c:
            row = c.execute("select knowledge_packet k from experiences where run_id=%s", (other,)).fetchone()
        assert not row or not learned & {c["id"] for c in row["k"]["claims"]}


def test_memory_can_be_searched_without_accents(external, user):  # noqa: F811
    run_id, packet = _run(user, Q)
    word = max(packet["claims"][0]["statement"].split(), key=len).strip(".,;:«»()")
    with TestClient(app) as client:
        h = {"Authorization": "Bearer " + client.post("/v1/auth/dev-token", json={"user": "user"}).json()["access_token"]}

        def find(q):
            return {i["run_id"]: i for i in client.get("/v1/investigations", params={"q": q}, headers=h).json()}
        assert run_id in find("INFLACION cósmica") and run_id not in find("inflacion dinosaurio")
        assert word in find(word)[run_id]["match"]
        assert find("")[run_id]["match"] is None and not find("100%_")


def test_backup_brings_everything_back(external, user, tmp_path):  # noqa: F811
    run_id, _ = _run(user, Q)
    memory = Memory(tmp_path)
    assert memory.save_new() >= 1 and memory.save_new() == 0
    assert Memory(tmp_path).save_new() == 0            # tras reiniciar el programa no se repite
    with service_tx() as c:
        before = dump(c, run_id)
        docs = [d["id"] for d in before["tables"]["documents"]]
        assert before["tables"]["claims"] and docs
        c.execute("delete from claims where id in (select l.claim_id from evidence_links l join document_chunks h on h.id=l.chunk_id "
                  "where h.document_id = any(%s::uuid[])) or run_id=%s", (docs, run_id))
        c.execute("delete from documents where id = any(%s::uuid[])", (docs,))
        c.execute("delete from experiences where run_id=%s", (run_id,))
        c.execute("delete from investigations where id=%s", (before["tables"]["investigations"][0]["id"],))
    (tmp_path / "roto.json").write_text("{", encoding="utf-8")
    again = Memory(tmp_path)
    assert again.damaged == ["roto.json"]
    done, failed = again.restore_all()
    assert done >= 1 and len(failed) == 1 and failed[0].startswith("roto.json")
    with service_tx() as c:
        after = dump(c, run_id)
        assert c.execute("select count(*) n from document_chunks where document_id = any(%s::uuid[]) and content_tsv is not null", (docs,)).fetchone()["n"]
    for name, rows in before["tables"].items():
        key = lambda r: json.dumps(r, sort_keys=True)  # noqa: E731
        assert sorted(after["tables"][name], key=key) == sorted(rows, key=key), name
    assert any(f.suffix == ".md" and "#" in f.read_text(encoding="utf-8") for f in tmp_path.iterdir())
    assert again.restore_all()[0] == 0                 # repetirlo no duplica nada
