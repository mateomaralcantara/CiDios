"""Recolector web: API. Solo el propietario decide qué sitios visita el servidor."""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import Principal, require_owner
from ..db import user_tx
from ..harvest import service

router = APIRouter(prefix="/v1/harvest")


class TaskIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    seeds: list[str] = Field(min_length=1, max_length=50)
    scope: Literal["page", "prefix", "host"] = "prefix"
    keywords: list[str] = Field(default=[], max_length=30)
    max_pages: int = Field(default=100, ge=1, le=2000)
    max_depth: int = Field(default=2, ge=0, le=6)
    delay_s: float = Field(default=2, ge=1, le=120)
    doc_kind: Literal["primary_text", "secondary_text"] = "secondary_text"
    authors: list[str] = Field(default=[], max_length=10)
    license_code: Literal["PUBLIC-DOMAIN", "USER-PRIVATE"] | None = None
    rights_statement: str = Field(default="", max_length=500)


def _do(action: Any, *args: Any) -> Any:
    try:
        return action(*args)
    except service.HarvestError as e:
        raise HTTPException(e.status, str(e)) from e


def _view(p: Principal, task_id: str) -> dict[str, Any]:
    return json.loads(json.dumps(_do(service.view, p, task_id), default=str))


@router.get("/templates")
def templates(p: Principal = Depends(require_owner)) -> list[dict[str, Any]]:
    return service.TEMPLATES


@router.get("/tasks")
def tasks(p: Principal = Depends(require_owner)) -> list[dict[str, Any]]:
    with user_tx(p.claims) as conn:
        rows = conn.execute("""select t.id, t.name, t.status, t.created_at, count(g.id) as pages, count(*) filter (where g.status='saved') as saved
                               from public.harvest_tasks t left join public.harvest_pages g on g.task_id = t.id
                               where t.owner_id=%s group by t.id order by t.created_at desc limit 200""", (p.user_id,)).fetchall()
    return json.loads(json.dumps(rows, default=str))


@router.post("/tasks", status_code=201)
def create(body: TaskIn, p: Principal = Depends(require_owner)) -> dict[str, Any]:
    return _view(p, _do(service.create, p, body.model_dump()))


@router.get("/tasks/{task_id}")
def read(task_id: str, p: Principal = Depends(require_owner)) -> dict[str, Any]:
    return _view(p, task_id)


@router.post("/tasks/{task_id}/{action}")
def act(task_id: str, action: Literal["preview", "start", "pause"], p: Principal = Depends(require_owner)) -> dict[str, Any]:
    _do({"preview": service.preview, "start": service.start, "pause": service.pause}[action], p, task_id)
    return _view(p, task_id)


@router.delete("/tasks/{task_id}", status_code=204)
def remove(task_id: str, p: Principal = Depends(require_owner)) -> None:
    _do(service.remove, p, task_id)
