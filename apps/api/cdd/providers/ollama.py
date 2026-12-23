"""Cliente de Ollama: modelos de lenguaje que se ejecutan en el propio ordenador, sin coste por uso.

Se usa en las investigaciones rápidas. Requiere Ollama en marcha (https://ollama.com) y un modelo descargado.
CDD_OLLAMA_MODEL: vacío = desactivado · «auto» = el más adecuado de los instalados · o un nombre concreto (qwen3:8b).
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from ..config import get_settings
from ..net import http_client
from .gemini import GeminiError, LLMResult

# Por orden de preferencia para leer en inglés, responder en español y respetar un esquema JSON
PREFERRED = ["qwen3", "qwen2.5", "gemma3", "llama3.3", "llama3.1", "mistral-small", "mistral", "llama3.2", "phi4", "gemma2"]
UNSUITABLE = ("embed", "bge-", "minilm", "coder", "codellama", "starcoder", "vision", "llava", "-vl", "guard", "math")
THINKING_LIMIT = 400         # caracteres de razonamiento tras los que se da por hecho que el modelo no obedece «think: false»
_always_thinks: set[str] = set()
CHARS_PER_TOKEN = 3          # prudente: en español y con nombres propios salen más tokens por palabra


class OllamaError(GeminiError):
    """Hereda de GeminiError para que los agentes traten igual cualquier fallo del modelo."""


def enabled() -> bool:
    return bool(get_settings().ollama_model)


def installed(timeout: float = 3.0) -> list[dict[str, Any]]:
    s = get_settings()
    try:
        with http_client(timeout=timeout, trust_env=False) as client:
            r = client.get(f"{s.ollama_base_url}/api/tags")
        return r.json().get("models", []) if r.status_code == 200 else []
    except (httpx.HTTPError, ValueError) as e:
        raise OllamaError(f"Ollama no responde en {s.ollama_base_url}. Abre Ollama y vuelve a intentarlo.") from e


def choose(models: list[dict[str, Any]]) -> str | None:
    """El mejor modelo instalado. Los modelos «cloud» se descartan: enviarían tus preguntas fuera de este ordenador."""
    names = [m["name"] for m in models if m.get("name") and not m.get("remote_host") and "cloud" not in m["name"].lower()
             and not any(u in m["name"].lower() for u in UNSUITABLE)]
    size = {m.get("name"): m.get("size") or 0 for m in models}
    names.sort(key=lambda n: (next((i for i, p in enumerate(PREFERRED) if n.split("/")[-1].startswith(p)), len(PREFERRED)), -size[n]))
    return names[0] if names else None


def model_name() -> str:
    s = get_settings()
    if s.ollama_model.lower() != "auto":
        return s.ollama_model
    name = choose(installed())
    if name is None:
        raise OllamaError("Ollama está en marcha, pero no tiene ningún modelo de texto. Descarga uno con: ollama pull qwen3:8b")
    return name


def status() -> tuple[str | None, str | None]:
    """(modelo listo para usarse, None) o (None, motivo por el que no se puede)."""
    if not enabled():
        return None, "Ollama no está activado aquí."
    try:
        name = model_name()
        names = [m.get("name", "") for m in installed()]
    except OllamaError as e:
        return None, str(e)
    if name not in names and f"{name}:latest" not in names:
        return None, f"El modelo «{name}» no está descargado: ollama pull {name}"
    return name, None


def json_schema(schema: Any) -> Any:
    """Del formato de Gemini (tipos en mayúsculas, «nullable») al JSON Schema estándar que entiende Ollama."""
    if isinstance(schema, list):
        return [json_schema(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k == "properties":
            out[k] = {name: json_schema(sub) for name, sub in v.items()}
        elif k == "type":
            out[k] = [v.lower(), "null"] if schema.get("nullable") else v.lower()
        elif k in ("enum", "required"):
            out[k] = v
        elif k != "nullable":
            out[k] = json_schema(v)
    return out


def only_these(schema: Any, field: str, refs: list[str]) -> Any:
    """Limita un campo de referencias (en Ollama el esquema se impone al escribir) a las que existen: un modelo pequeño se las inventa."""
    if isinstance(schema, list):
        return [only_these(x, field, refs) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: only_these(v, field, refs) for k, v in schema.items()}
    target = out.get("properties", {}).get(field) if isinstance(out.get("properties"), dict) else None
    if target and target["type"] == "STRING":
        out["properties"][field] = {"type": "STRING", "enum": refs}
    elif target and target.get("items", {}).get("type") == "STRING":
        out["properties"][field] = {"type": "ARRAY", "items": {"type": "STRING", "enum": refs}, "maxItems": 5}
    return out


class _Thinking(Exception):
    """El modelo razona en voz alta aunque se le pida que no: gastaría minutos y agotaría la respuesta."""


class OllamaClient:
    provider = "ollama"

    def __init__(self, model: str | None = None):
        self.model = model or model_name()

    def max_prompt_chars(self) -> int:
        """Lo que cabe en el contexto. Si se pasa, Ollama recorta el principio sin avisar: se perderían las instrucciones."""
        s = get_settings()
        return (s.ollama_num_ctx - s.ollama_max_output_tokens) * CHARS_PER_TOKEN

    def generate_json(self, system: str, prompt: str, schema: dict, *, max_output_tokens: int = 4096,
                      temperature: float = 0.1, attempts: int = 1) -> LLMResult:
        s = get_settings()
        if len(system) + len(prompt) > self.max_prompt_chars():
            raise OllamaError("El texto no cabe en el contexto del modelo local (CDD_OLLAMA_NUM_CTX).")
        body = {"model": self.model, "stream": True, "format": json_schema(schema), "keep_alive": "15m",
                "options": {"temperature": temperature, "num_ctx": s.ollama_num_ctx,
                            "num_predict": min(max_output_tokens, s.ollama_max_output_tokens)}}
        t0 = time.monotonic()
        text, last = None, {}
        if self.model not in _always_thinks:
            try:
                text, last = self._stream("/api/chat", {**body, "think": False, "messages": [
                    {"role": "system", "content": system}, {"role": "user", "content": prompt}]}, t0)
            except _Thinking:
                _always_thinks.add(self.model)
        if text is None:
            if "qwen" not in self.model.lower():
                raise OllamaError(f"El modelo local {self.model} razona siempre en voz alta y no sirve para esto. Prueba qwen3:8b o gemma3:4b.")
            # Las variantes «Thinking» de Qwen (qwen3:4b, entre otras) ignoran «think: false»: se les entrega el razonamiento ya cerrado
            clean = [re.sub(r"<\|[^|>]{1,30}\|>|</?think>", "", x) for x in (system, prompt)]
            text, last = self._stream("/api/generate", {**body, "raw": True, "prompt":
                f"<|im_start|>system\n{clean[0]}<|im_end|>\n<|im_start|>user\n{clean[1]}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"}, t0)
        try:
            data = json.loads(text)
        except ValueError as e:
            err = OllamaError(f"El modelo local {self.model} no completó la respuesta ({last.get('done_reason') or 'interrumpida'}).")
            err.truncated = last.get("done_reason") == "length"
            raise err from e
        return LLMResult(data=data, text=text, model=self.model, input_tokens=int(last.get("prompt_eval_count") or 0),
                         output_tokens=int(last.get("eval_count") or 0), usd=0.0, finish_reason=str(last.get("done_reason") or ""),
                         latency_s=round(time.monotonic() - t0, 2), provider="ollama")

    def _stream(self, path: str, body: dict[str, Any], t0: float) -> tuple[str, dict[str, Any]]:
        s = get_settings()
        parts: list[str] = []
        last: dict[str, Any] = {}
        thinking = 0
        try:
            # Al cerrar la conexión Ollama deja de generar: un modelo lento no se queda ocupando el ordenador
            with http_client(timeout=s.ollama_timeout_s, trust_env=False) as client, client.stream("POST", s.ollama_base_url + path, json=body) as r:
                if r.status_code != 200:
                    raise self._explain(r.status_code, r.read().decode("utf-8", "replace"))
                for line in r.iter_lines():
                    if not line.strip():
                        continue
                    last = json.loads(line)
                    if last.get("error"):
                        raise OllamaError(f"Ollama: {str(last['error'])[:300]}")
                    message = last.get("message") or {}
                    parts.append(message.get("content") or last.get("response") or "")
                    thinking += len(message.get("thinking") or "")
                    if thinking > THINKING_LIMIT and not any(parts):
                        raise _Thinking
                    if time.monotonic() - t0 > s.ollama_timeout_s:
                        raise OllamaError(f"El modelo local {self.model} tardó más de {s.ollama_timeout_s:.0f} s. "
                                          "Prueba uno más pequeño (CDD_OLLAMA_MODEL).")
        except httpx.TimeoutException as e:
            raise OllamaError(f"El modelo local {self.model} tardó más de {s.ollama_timeout_s:.0f} s. "
                              "Prueba uno más pequeño (CDD_OLLAMA_MODEL).") from e
        except httpx.HTTPError as e:
            raise OllamaError(f"Ollama no responde en {s.ollama_base_url}. Abre Ollama y vuelve a intentarlo.") from e
        except ValueError as e:
            raise OllamaError("Ollama devolvió una respuesta ilegible") from e
        return "".join(parts), last

    def _explain(self, status: int, body: str) -> OllamaError:
        try:
            msg = str(json.loads(body).get("error", body))
        except (ValueError, AttributeError):
            msg = body
        if status == 404:
            return OllamaError(f"El modelo «{self.model}» no está descargado en Ollama. Descárgalo con: ollama pull {self.model}", status)
        if "memory" in msg.lower():
            return OllamaError(f"No hay memoria suficiente para el modelo local {self.model}: usa uno más pequeño. {msg[:200]}", status)
        return OllamaError(f"Error de Ollama ({status}): {msg[:300]}", status)
