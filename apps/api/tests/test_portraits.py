"""Fotos de los agentes: coste avisado, nada se repite y los fallos no pierden lo hecho."""
from __future__ import annotations

import base64
import io

import httpx
import pytest

from cdd import debate, net, portraits
from cdd.config import get_settings
from cdd.paths import repo_root

Image = pytest.importorskip("PIL.Image")


@pytest.fixture
def studio(monkeypatch, tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), "navy").save(buf, "PNG")
    state = {"calls": [], "status": 200, "empty": False}

    def handler(req):
        state["calls"].append(req)
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error": {"message": "sin saldo"}})
        parts = [{"text": "no"}] if state["empty"] else [{"inlineData": {"data": base64.b64encode(buf.getvalue()).decode()}}]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}]})
    monkeypatch.setattr(net, "TRANSPORT", httpx.MockTransport(handler))
    monkeypatch.setattr(portraits, "folder", lambda: tmp_path)
    monkeypatch.setattr(portraits.time, "sleep", lambda s: None)
    monkeypatch.setattr(get_settings(), "gemini_api_key", "clave-de-prueba")
    return state


def test_every_debater_has_a_distinct_portrait():
    assert set(portraits.PEOPLE) == set(debate.DEBATERS) and len({portraits.prompt_for(c) for c in portraits.PEOPLE}) == len(portraits.PEOPLE)


def test_nothing_is_spent_without_a_yes(studio, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert portraits.main([]) == 0 and not studio["calls"]
    assert "1.64 USD" in capsys.readouterr().out


def test_trial_then_the_rest_without_repeating(studio, tmp_path, capsys):
    assert portraits.main(["--prueba", "--si"]) == 0 and len(studio["calls"]) == 3
    assert Image.open(tmp_path / "cosmologist.webp").size == (512, 512)
    assert portraits.main(["--si"]) == 0 and len(studio["calls"]) == len(portraits.PEOPLE)
    assert portraits.main(["--si"]) == 0 and len(studio["calls"]) == len(portraits.PEOPLE)
    assert portraits.main(["--si", "--rehacer", "ema-015"]) == 0 and len(studio["calls"]) == len(portraits.PEOPLE) + 1
    assert portraits.main(["--si", "--rehacer", "XXX-999"]) == 1
    assert "clave-de-prueba" not in capsys.readouterr().out


def test_failures_stop_or_skip(studio, tmp_path, capsys):
    studio["empty"] = True
    assert portraits.main(["--prueba", "--si"]) == 1 and "Sin foto: Emaús" in capsys.readouterr().out
    studio.update(empty=False, status=403, calls=[])
    assert portraits.main(["--si"]) == 1 and len(studio["calls"]) == 1 and "sin saldo" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())


def test_the_table_ships_with_every_photo():
    shipped = {p.stem for p in (repo_root() / "apps" / "web" / "public" / "agentes").iterdir()}
    assert shipped == set(debate.DEBATERS)          # y ninguna foto de quien modera: el repositorio es público
