"""Copia de seguridad de las investigaciones en archivos, fuera de la base de datos.

Cada investigación terminada son dos archivos en la carpeta: «.json» (completo, sirve para recuperarla) y «.md» (para leerla).
La prueba local (cdd.probar_local) guarda sola cada investigación y recupera la carpeta al crear la base de nuevo.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

from .db import service_tx
from .experience.export import to_markdown

FORMAT = 1
FINISHED = ("READY", "PUBLISHED", "PARTIAL")
# En orden de dependencia. «run» es el identificador de la ejecución.
_DOCS = """select ch.document_id from public.evidence_links l join public.claims c on c.id = l.claim_id
           join public.document_chunks ch on ch.id = l.chunk_id where c.run_id = %(run)s
           union select id from public.documents where provenance->>'run_id' = %(run)s::text"""
_TABLES = {
    "bibliographic_references": f"""t.id in (select unnest(cites) from public.documents where id in ({_DOCS}))
                                    or t.id in (select l.reference_id from public.evidence_links l join public.claims c on c.id = l.claim_id
                                                where c.run_id = %(run)s)""",
    "documents": f"t.id in ({_DOCS})",
    "document_chunks": f"t.document_id in ({_DOCS})",
    "investigations": "t.id = (select investigation_id from public.harness_runs where id = %(run)s)",
    "harness_runs": "t.id = %(run)s",
    "harness_tasks": "t.run_id = %(run)s",
    "claims": "t.run_id = %(run)s",
    "evidence_links": "t.claim_id in (select id from public.claims where run_id = %(run)s)",
    "perspectives": "t.claim_id in (select id from public.claims where run_id = %(run)s)",
    "experiences": "t.run_id = %(run)s",
}


def dump(conn, run_id: str) -> dict[str, Any]:
    tables = {name: [r["row"] for r in conn.execute(f"select to_jsonb(t) as row from public.{name} t where {where}", {"run": run_id}).fetchall()]
              for name, where in _TABLES.items()}
    for r in tables["document_chunks"]:
        r.pop("content_tsv", None)          # lo recalcula la base
    topics = {str(t["id"]): t["slug"] for t in conn.execute("select id, slug from public.topics").fetchall()}
    for c in tables["claims"]:
        c["topic_slug"] = topics.get(c.pop("topic_id") or "")
    run = tables["harness_runs"][0]
    return {"format": FORMAT, "run_id": run_id, "version": f"{run['state']} {run['updated_at']}", "tables": tables}


def restore(conn, data: dict[str, Any]) -> bool:
    """Recupera una investigación. Lo que ya exista en la base no se modifica. Devuelve si era nueva."""
    if data.get("format") != FORMAT:
        raise ValueError(f"formato {data.get('format')!r} desconocido")
    if conn.execute("select 1 from public.harness_runs where id = %s", (data["run_id"],)).fetchone():
        return False
    topics = {t["slug"]: str(t["id"]) for t in conn.execute("select id, slug from public.topics").fetchall()}
    for name in _TABLES:
        known = {r["column_name"] for r in conn.execute(
            "select column_name from information_schema.columns where table_schema='public' and table_name=%s", (name,)).fetchall()}
        for row in data["tables"].get(name, []):
            if name == "claims":
                row = {**row, "topic_id": topics.get(row.get("topic_slug") or ""), "place_entity_id": None, "subject_entity_id": None}
            cols = ", ".join(sorted(known & set(row)))
            conn.execute(f"insert into public.{name} ({cols}) select {cols} from jsonb_populate_record(null::public.{name}, %s::jsonb) "
                         "on conflict do nothing", (json.dumps(row),))
    return True


def _name(data: dict[str, Any]) -> str:
    inv = data["tables"]["investigations"][0]
    words = re.sub(r"[^\w]+", "-", inv["prompt"].lower())[:50].strip("-")
    return f"{inv['created_at'][:10]}-{words}-{data['run_id'][:8]}"


def _write(path: Path, text: str) -> None:
    """De una vez: un corte de luz no puede dejar un archivo a medias en el lugar del bueno."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


class Memory:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.saved: dict[str, str] = {}
        self.damaged: list[str] = []
        for f in folder.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                self.saved[data["run_id"]] = data["version"]
            except (ValueError, KeyError, TypeError, OSError):
                self.damaged.append(f.name)

    def save_new(self) -> int:
        """Guarda las investigaciones terminadas que falten o hayan cambiado."""
        with service_tx() as conn:
            runs = [str(r["id"]) for r in conn.execute(
                "select id, state::text || ' ' || (to_jsonb(updated_at) #>> '{}') as version from public.harness_runs "
                "where state::text = any(%s) order by created_at", (list(FINISHED),)).fetchall() if self.saved.get(str(r["id"])) != r["version"]]
        for run_id in runs:
            with service_tx() as conn:
                data = dump(conn, run_id)
            name = _name(data)
            _write(self.folder / f"{name}.json", json.dumps(data, ensure_ascii=False))
            for e in data["tables"]["experiences"][:1]:
                _write(self.folder / f"{name}.md", to_markdown(e["knowledge_packet"], e["experience_spec"]))
            self.saved[run_id] = data["version"]
        return len(runs)

    def restore_all(self) -> tuple[int, list[str]]:
        """Recupera lo que falte en la base. Un archivo dañado no impide recuperar los demás."""
        done, failed = 0, []
        for f in sorted(self.folder.glob("*.json")):
            try:
                with service_tx() as conn:
                    done += restore(conn, json.loads(f.read_text(encoding="utf-8")))
            except Exception as e:  # noqa: BLE001
                failed.append(f"{f.name}: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
        return done, failed

    def watch(self, stop: threading.Event, every_s: float = 15) -> None:
        warned = False
        while not stop.wait(every_s):
            try:
                self.save_new()
                warned = False
            except Exception as e:  # noqa: BLE001 — la copia no puede tumbar la aplicación
                if not warned:
                    print(f"AVISO: no se pudo guardar la copia de las investigaciones: {e}", flush=True)
                warned = True
