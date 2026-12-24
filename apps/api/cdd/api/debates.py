"""ChatDe: API de los debates entre agentes."""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import debate
from ..auth import Principal, require_user
from ..config import get_settings
from ..db import service_tx, user_tx

router = APIRouter(prefix="/v1/debates")


class DebateIn(BaseModel):
    topic: str = Field(min_length=5, max_length=1000)
    seats: list[str] | None = Field(default=None, max_length=10)
    engine: Literal["ollama", "gemini"] | None = None
    run_id: str | None = None


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def _do(action: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return action(*args, **kwargs)
    except debate.DebateError as e:
        raise HTTPException(e.status, str(e)) from e


def _view(p: Principal, debate_id: str) -> dict[str, Any]:
    return json.loads(json.dumps(_do(debate.view, p, debate_id), default=str))


@router.get("/participants")
def participants(p: Principal = Depends(require_user)) -> list[dict[str, str]]:
    return debate.debaters()


@router.get("")
def my_debates(p: Principal = Depends(require_user)) -> list[dict[str, Any]]:
    with user_tx(p.claims) as conn:
        rows = conn.execute("""select d.id, d.topic, d.status, d.created_at, (select count(*) from public.debate_messages m where m.debate_id = d.id) as messages
                               from public.debates d where d.owner_id = %s order by d.created_at desc limit 200""", (p.user_id,)).fetchall()
    return json.loads(json.dumps(rows, default=str))


@router.post("", status_code=201)
def open_debate(body: DebateIn, p: Principal = Depends(require_user)) -> dict[str, Any]:
    limit = get_settings().investigations_per_hour
    if limit > 0 and not p.is_owner:
        with service_tx() as conn:
            n = conn.execute("select count(*) n from public.debates where owner_id=%s and created_at > now() - interval '1 hour'", (p.user_id,)).fetchone()["n"]
        if n >= limit:
            raise HTTPException(429, f"Has alcanzado el límite de {limit} debates por hora. Inténtalo más tarde.")
    return _view(p, _do(debate.create, p, body.topic, body.seats, body.engine, body.run_id))


@router.get("/{debate_id}")
def read_debate(debate_id: str, p: Principal = Depends(require_user)) -> dict[str, Any]:
    return _view(p, debate_id)


@router.post("/{debate_id}/messages")
def say(debate_id: str, body: MessageIn, p: Principal = Depends(require_user)) -> dict[str, Any]:
    _do(debate.say, p, debate_id, body.text)
    return _view(p, debate_id)


@router.post("/{debate_id}/turn")
def next_turn(debate_id: str, p: Principal = Depends(require_user)) -> dict[str, Any]:
    _do(debate.turn, p, debate_id)
    return _view(p, debate_id)


@router.post("/{debate_id}/close")
def close(debate_id: str, p: Principal = Depends(require_user)) -> dict[str, Any]:
    _do(debate.turn, p, debate_id, closing=True)
    return _view(p, debate_id)


@router.delete("/{debate_id}", status_code=204)
def delete(debate_id: str, p: Principal = Depends(require_user)) -> None:
    with service_tx() as conn:
        if not conn.execute("delete from public.debates where id=%s and owner_id=%s returning id", (debate_id, p.user_id)).fetchone():
            raise HTTPException(404, "Debate no encontrado")
