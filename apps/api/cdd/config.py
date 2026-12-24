"""Configuración centralizada. Los secretos solo se leen del entorno; nunca se exponen completos."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _as_list(value: object) -> object:
    """Acepta listas JSON («["a","b"]») y también texto plano separado por comas («a, b»)."""
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            return json.loads(text)
        return [x.strip().strip('"').strip("'").rstrip("/") for x in text.split(",") if x.strip()]
    return value


class Settings(BaseSettings):
    # str_strip_whitespace: al pegar valores en Render o en .env es fácil arrastrar espacios o saltos de línea
    model_config = SettingsConfigDict(env_prefix="CDD_", env_file=".env", extra="ignore", str_strip_whitespace=True)

    env: Literal["development", "staging", "production", "test"] = "development"
    database_url: str = "postgresql://postgres@localhost:54329/cdd"

    # Autenticación Supabase: HS256 (secreto JWT del proyecto) o JWKS (claves asimétricas).
    supabase_url: str = ""
    supabase_jwt_secret: str = Field(default="", repr=False)
    supabase_jwks_url: str = ""
    jwt_audience: str = "authenticated"

    # Tokens de desarrollo: solo se aceptan si env == development|test y dev_auth está activo.
    dev_auth: bool = False
    dev_jwt_secret: str = Field(default="dev-only-insecure-secret-change-me-0123456789", repr=False)

    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    # --- LLM: Google Gemini (opcional). Sin clave, los agentes operan en modo determinista. ---
    gemini_api_key: str = Field(default="", repr=False)
    gemini_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_timeout_s: float = 90.0
    gemini_image_model: str = "gemini-2.5-flash-image"      # solo para python -m cdd.portraits
    gemini_image_usd: float = 0.039                       # precio aproximado por foto
    # Precios en USD por millón de tokens: compruébalos en https://ai.google.dev/pricing y ajústalos.
    gemini_input_usd_per_mtok: float = 0.30
    gemini_output_usd_per_mtok: float = 2.50
    gemini_thinking_budget: int | None = None   # p. ej. 0 para desactivar el «razonamiento» en modelos flash
    # --- Ollama: modelo local para las investigaciones rápidas (la profunda usa Gemini) ---
    ollama_model: str = ""                      # vacío = desactivado; «auto» = el mejor instalado; o un nombre (qwen3:8b)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_num_ctx: int = 8192                  # contexto: más grande = más memoria
    ollama_max_output_tokens: int = 2500
    ollama_timeout_s: float = 420.0             # por llamada; en un PC sin tarjeta gráfica puede tardar minutos
    ollama_max_chunks: int = 6
    ollama_max_claims: int = 4
    ollama_wide_readings: int = 5               # lecturas seguidas si la pregunta pide un recorrido (cada una, ollama_max_chunks)
    ollama_fallback_gemini: bool = True         # si el modelo local no puede, la rápida usa Gemini (con coste)
    # Embeddings: «local» (léxico, gratuito, sin red) o «gemini» (semántico real). Tras cambiarlo: python -m cdd.reembed
    embeddings_provider: Literal["local", "gemini"] = "local"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_usd_per_mtok: float = 0.15
    llm_max_chunks: int = 24                    # fragmentos máximos que se envían al modelo por investigación
    llm_wide_factor: int = 2                    # si la pregunta pide un recorrido, cuánto se amplían esos dos límites
    llm_max_claims: int = 12                    # afirmaciones máximas que se le piden

    # --- Investigación profunda: busca en todo el catálogo, reparte la lectura en lotes y compone cronologías extensas ---
    deep_subquestions: int = 10                 # en cuántas subpreguntas se divide la investigación
    deep_results_per_query: int = 100           # resultados por consulta en OpenAlex (máximo 200)
    deep_max_works: int = 300                   # obras que se incorporan a la biblioteca
    deep_fulltext_max: int = 25                 # artículos leídos con su texto completo
    council_size: int = 5                       # especialistas que leen por separado en la investigación profunda
    deep_batches: int = 10                      # lecturas del modelo, cada una con su propio punto de recuperación
    deep_chunks_per_batch: int = 40
    deep_claims_per_batch: int = 20
    deep_investigations_per_day: int = 3        # por usuario (el propietario está exento; 0 = sin límite)

    # Opcional (aún no lo usan los agentes)
    anthropic_api_key: str = Field(default="", repr=False)

    # --- Fuentes externas (dimensiones 1 y 2) ---
    connectors_enabled: Annotated[list[str], NoDecode] = ["openalex", "crossref", "europepmc", "arxiv"]
    connector_timeout_s: float = 20.0
    # Bibliotecas que Puente añade a las anteriores cuando la búsqueda externa está activa
    bridge_libraries: Annotated[list[str], NoDecode] = ["doaj", "hal", "datacite", "wikisource"]
    biography_lookup: bool = True               # fichas de Wikidata de las personas nombradas
    debate_budget_usd: float = 0.25             # tope de gasto de cada debate de ChatDe
    free_images: bool = True                    # fotografías libres de Wikimedia Commons
    openalex_api_key: str = Field(default="", repr=False)   # gratuita: https://openalex.org (Authorization: Bearer)
    contact_email: str = ""                                  # tu correo para el «polite pool» de Crossref/OpenAlex (opcional)
    contact_agent: str = "CienciaYDios/0.2 (research platform)"
    published_wide_works: int = 30                          # ídem, si la pregunta pide un recorrido
    published_max_works: int = 10                           # dimensión 1: obras publicadas a incorporar
    experts_max_authors: int = 5                            # dimensión 2: expertos a consultar
    experts_min_h_index: int = 15                           # umbral de experto (índice h en OpenAlex)
    experts_works_per_author: int = 3
    fulltext_max_works: int = 3                             # artículos de acceso abierto con texto completo por investigación

    # Protección contra abusos (0 = desactivado)
    rate_limit_per_minute: int = 300          # peticiones por IP y minuto a la API (sin contar OPTIONS de CORS)
    # Cabecera con la IP real que pone el proxy de confianza (Render/Cloudflare: cf-connecting-ip). Vacía = IP de la conexión.
    client_ip_header: str = ""
    investigations_per_hour: int = 10         # investigaciones por usuario y hora (el propietario está exento)

    default_run_budget_usd: float = 1.0
    worker_poll_interval_s: float = 0.5
    run_worker_in_api: bool = True

    @model_validator(mode="after")
    def _default_jwks(self) -> Settings:
        # Supabase publica sus claves públicas en una ruta fija: con CDD_SUPABASE_URL basta
        if not self.supabase_jwks_url and self.supabase_url.startswith("https://"):
            self.supabase_jwks_url = self.supabase_url.rstrip("/") + "/auth/v1/.well-known/jwks.json"
        return self

    @field_validator("gemini_api_key", "openalex_api_key", "anthropic_api_key", "supabase_jwt_secret", "gemini_model", "ollama_model",
                     "database_url", "supabase_url", "supabase_jwks_url", mode="before")
    @classmethod
    def _clean_secret(cls, value: object) -> object:
        # Quita espacios, saltos de línea y comillas que se cuelan al copiar y pegar
        if isinstance(value, str):
            return value.strip().strip('"').strip("'").strip()
        return value

    @property
    def libraries(self) -> list[str]:
        """Todas las bibliotecas en uso. Con la búsqueda externa apagada, ninguna."""
        return list(dict.fromkeys([*self.connectors_enabled, *self.bridge_libraries])) if self.connectors_enabled else []

    @field_validator("cors_origins", "connectors_enabled", "bridge_libraries", mode="before")
    @classmethod
    def _split_lists(cls, value: object) -> object:
        return _as_list(value)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def mask_secret(value: str) -> str:
    """Devuelve una pista no reversible de un secreto (nunca el valor completo)."""
    if not value:
        return ""
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:4]}…{value[-2:]}"
