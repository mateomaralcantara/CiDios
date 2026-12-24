"""Recrea una base local de desarrollo o pruebas (multiplataforma, sin psql).

Aplica el shim local de Supabase y todas las migraciones. NUNCA lo uses contra Supabase.
Uso: python -m cdd.dbreset [postgresql://postgres:postgres@localhost:5432/cdd]
     (por defecto usa CDD_DATABASE_URL)
"""
from __future__ import annotations

import os
import sys
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

from .paths import repo_root

# El PostgreSQL portátil (cdd.probar_local) trae pgvector, pero no estos complementos. Sin ellos la aplicación funciona igual,
# salvo que la búsqueda distingue tildes y no existe cdd.cuenta. Solo se adapta la copia local: Supabase los tiene todos.
_WITHOUT = {
    "unaccent": [("create extension if not exists unaccent;", ""), ("with unaccent, spanish_stem;", "with spanish_stem;")],
    "pg_trgm": [("create extension if not exists pg_trgm;", ""),
                ("create index on public.documents using gin (title gin_trgm_ops);", "")],
    "pgcrypto": [("create extension if not exists pgcrypto with schema extensions;", ""), ("create extension if not exists pgcrypto;", "")],
}


def adapt(text: str, available: set[str]) -> str:
    for ext, changes in _WITHOUT.items():
        if ext not in available:
            for old, new in changes:
                text = text.replace(old, new)
    return text


def reset(database_url: str) -> None:
    parts = urlsplit(database_url)
    name = parts.path.lstrip("/")
    admin_url = urlunsplit(parts._replace(path="/postgres"))
    if not name or name in ("postgres", "template0", "template1"):
        raise SystemExit(f"Nombre de base no válido: {name!r}")
    if "supabase.co" in database_url or "pooler.supabase" in database_url:
        raise SystemExit("cdd.dbreset es solo para bases locales; no lo ejecutes contra Supabase.")
    from .db import check_connection
    check_connection(admin_url)
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(name)))
        admin.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
    root = repo_root()
    files = [root / "supabase" / "tests" / "00_local_supabase_shim.sql",
             *sorted((root / "supabase" / "migrations").glob("*.sql"))]
    with psycopg.connect(database_url, autocommit=True) as conn:
        available = {r[0] for r in conn.execute("select name from pg_available_extensions").fetchall()}
        for f in files:
            print(f"→ {f.name}")
            conn.execute(adapt(f.read_text(encoding="utf-8"), available))
        _record(conn, [f.name.split("_", 1) for f in files[1:]])
    print(f"Base {name} lista.")


def _record(conn: psycopg.Connection, versions: list[list[str]]) -> None:
    from .migrate import _ensure_table
    _ensure_table(conn)
    for v, n in versions:
        conn.execute("insert into supabase_migrations.schema_migrations (version, name) values (%s,%s) on conflict (version) do nothing",
                     (v, n.removesuffix(".sql")))


FIRST_RECORDED = "20261224000011"     # las bases locales anteriores no anotaban qué migraciones tenían; todas llegaban hasta la previa a esta


def update_local(database_url: str) -> list[str]:
    """Pone al día una base local que ya existe, sin borrar nada. Devuelve las migraciones aplicadas."""
    from .migrate import applied_versions, migration_files
    applied = []
    with psycopg.connect(database_url, autocommit=True) as conn:
        done = applied_versions(conn)
        if not done:
            _record(conn, [[v, n] for v, n, _ in migration_files() if v < FIRST_RECORDED])
            done = applied_versions(conn)
        available = {r[0] for r in conn.execute("select name from pg_available_extensions").fetchall()}
        for v, n, f in migration_files():
            if v not in done:
                with conn.transaction():
                    conn.execute(adapt(f.read_text(encoding="utf-8"), available))
                    _record(conn, [[v, n]])
                applied.append(n)
    return applied


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CDD_DATABASE_URL")
    if not url:
        from .config import get_settings
        url = get_settings().database_url
    from .db import DatabaseUnavailable
    try:
        reset(url)
    except DatabaseUnavailable as e:
        raise SystemExit(f"ERROR: {e}") from None
