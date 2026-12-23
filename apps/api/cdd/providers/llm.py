"""Qué modelo atiende cada investigación: la rápida, el modelo local (Ollama); la profunda, Gemini.

La persona puede elegir el motor de una rápida («ollama» o «gemini»): entonces se usa solo ese, sin pasar al otro.
Si no elige y el modelo local falla o no consigue nada útil, la rápida recurre a Gemini cuando hay clave y CDD_OLLAMA_FALLBACK_GEMINI lo permite.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from ..config import get_settings
from . import gemini, ollama

LLMError = gemini.GeminiError
LLMResult = gemini.LLMResult


ENGINES = ("ollama", "gemini")


def _allowed(deep: bool, engine: str | None) -> tuple[bool, bool]:
    """(se puede usar Ollama, se puede usar Gemini)"""
    if deep:
        return False, gemini.configured()
    return ollama.enabled() and engine != "gemini", gemini.configured() and engine != "ollama"


def configured(deep: bool = False, engine: str | None = None) -> bool:
    return any(_allowed(deep, engine))


def clients(deep: bool, on_error: Callable[[str], None], engine: str | None = None) -> Iterator[Any]:
    """Clientes por orden de preferencia. Quien los usa pasa al siguiente si el anterior no resuelve la tarea."""
    use_ollama, use_gemini = _allowed(deep, engine)
    if use_ollama:
        try:
            yield ollama.OllamaClient()
        except LLMError as e:
            on_error(str(e))
        if not get_settings().ollama_fallback_gemini:
            return
    if use_gemini:
        yield gemini.GeminiClient()


def label(deep: bool = False, engine: str | None = None) -> dict[str, Any]:
    s = get_settings()
    use_ollama, use_gemini = _allowed(deep, engine)
    if use_ollama:
        return {"provider": "ollama", "model": s.ollama_model}
    if use_gemini:
        return {"provider": "gemini", "model": s.gemini_model}
    return {"provider": "none", "model": None}
