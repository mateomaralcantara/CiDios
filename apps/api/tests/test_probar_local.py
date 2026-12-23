"""La prueba en el PC no puede tocar nunca la base pública."""
import os

from cdd.config import Settings
from cdd.dbreset import adapt
from cdd.probar_local import isolate


def test_isolation_beats_env_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("CDD_ENV=production\nCDD_DATABASE_URL=postgresql://x:y@aws-0.pooler.supabase.com/postgres\n"
                   "CDD_SUPABASE_URL=https://ejemplo.supabase.co\nCDD_DEV_AUTH=false\nCDD_GEMINI_API_KEY=clave\n", encoding="utf-8")
    monkeypatch.setattr(os, "environ", dict(os.environ))
    isolate("postgresql://postgres:@127.0.0.1:5999/cdd_local")
    monkeypatch.delenv("CDD_GEMINI_API_KEY", raising=False)
    s = Settings(_env_file=env)
    assert "supabase" not in s.database_url and s.supabase_url == "" and s.env == "development" and s.dev_auth
    assert s.gemini_api_key == "clave"


def test_schema_is_untouched_when_everything_is_available():
    sql = "create extension if not exists unaccent;\nwith unaccent, spanish_stem;"
    assert adapt(sql, {"unaccent", "pg_trgm", "pgcrypto"}) == sql
    assert "unaccent" not in adapt(sql, set())


def test_expired_session_is_not_blamed_on_supabase():
    import pytest
    from fastapi import HTTPException

    from cdd.auth import decode_token, issue_dev_token
    with pytest.raises(HTTPException) as e:
        decode_token(issue_dev_token("00000000-0000-0000-0000-000000000001", "a@b.c", ttl_s=-60))
    assert e.value.status_code == 401 and "ha caducado" in e.value.detail and "SUPABASE" not in e.value.detail
