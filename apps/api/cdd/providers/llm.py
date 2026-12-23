"""Qué modelo atiende cada investigación: la rápida, el modelo local (Ollama); la profunda, Gemini.

Si el modelo local falla o no consigue nada útil, la rápida recurre a Gemini cuando hay clave y CDD_OLLAMA_FALLBACK_GEMINI lo permite.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from ..config import get_settings
from . import gemini, ollama

LLMError = gemini.GeminiError
LLMResult = gemini.LLMResult


def configured(deep: bool = False) -> bool:
    return gemini.configured() or (not deep and ollama.enabled())


def clients(deep: bool, on_error: Callable[[str], None]) -> Iterator[Any]:
    """Clientes por orden de preferencia. Quien los usa pasa al siguiente si el anterior no resuelve la tarea."""
    if not deep and ollama.enabled():
        try:
            yield ollama.OllamaClient()
        except LLMError as e:
            on_error(str(e))
        if not get_settings().ollama_fallback_gemini:
            return
    if gemini.configured():
        yield gemini.GeminiClient()


def label(deep: bool = False) -> dict[str, Any]:
    s = get_settings()
    if not deep and ollama.enabled():
        return {"provider": "ollama", "model": s.ollama_model}
    if gemini.configured():
        return {"provider": "gemini", "model": s.gemini_model}
    return {"provider": "none", "model": None}
