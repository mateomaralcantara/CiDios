"""Punto de entrada FastAPI de Ciencia y Dios."""
from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.debates import router as debates
from .api.harvest import router as harvest
from .api.v1 import admin, review, router
from .config import get_settings
from .db import DatabaseMisconfigured, DatabaseUnavailable, check_connection, close_pool, get_pool
from .harness.engine import Worker
from .harvest.service import Harvester

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
STARTED_AT = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    logging.getLogger("cdd").info("CORS permitido para: %s", ", ".join(s.cors_origins) or "(ninguno)")
    try:
        check_connection()
    except DatabaseUnavailable as e:
        # Mal configurada, o en desarrollo: no arranca y explica por qué. En producción una caída temporal de la base no
        # debe tumbar la API: arranca en modo degradado, responde 503 y se recupera sola cuando la base vuelve.
        if isinstance(e, DatabaseMisconfigured) or s.env in ("development", "test"):
            raise
        logging.getLogger("cdd").error("Arranque en modo degradado, sin base de datos: %s", e)
    get_pool()
    worker = None
    stop_harvest = threading.Event()
    if s.run_worker_in_api:
        worker = Worker(s.worker_poll_interval_s)
        worker.start()
        for _ in range(3):
            Harvester(stop_harvest).start()
    yield
    stop_harvest.set()
    if worker:
        worker.stop()
        worker.join(timeout=5)
    close_pool()


app = FastAPI(title="Ciencia y Dios API", version="0.1.0", lifespan=lifespan,
              description="HARNESS SUPRA · Evidence Engine · Experience OS — la evidencia antes que la conclusión.")
log = logging.getLogger("cdd")


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(_request, exc):
    log.error("Base de datos no disponible: %s", str(exc)[:300])
    return JSONResponse({"detail": "La base de datos no está disponible en este momento. Inténtalo de nuevo en unos minutos."},
                        status_code=503, headers={"Retry-After": "30"})


@app.exception_handler(psycopg.errors.InvalidTextRepresentation)
async def invalid_identifier(_request, _exc):
    return JSONResponse({"detail": "No encontrado: el identificador no es válido"}, status_code=404)


@app.exception_handler(psycopg.DataError)
async def invalid_data(_request, _exc):
    return JSONResponse({"detail": "La petición contiene datos no válidos"}, status_code=422)


_hits: dict[str, deque] = defaultdict(deque)
MAX_TRACKED_IPS = 50_000


def _client_ip(request) -> str:
    """IP para limitar peticiones. X-Forwarded-For lo puede falsificar el cliente; la cabecera del proxy de confianza, no."""
    header = get_settings().client_ip_header
    return (header and request.headers.get(header, "").strip()) or (request.client.host if request.client else "?")


@app.middleware("http")
async def rate_limit(request, call_next):
    """Límite simple por IP (ventana deslizante de 60 s)."""
    limit = get_settings().rate_limit_per_minute
    if (limit > 0 and request.method != "OPTIONS" and request.url.path.startswith("/v1/")
            and request.url.path != "/v1/health"):
        now = time.monotonic()
        if len(_hits) > MAX_TRACKED_IPS:      # olvida solo las IP inactivas, no los contadores vigentes
            for ip in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
                del _hits[ip]
        q = _hits[_client_ip(request)]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return JSONResponse({"detail": "Demasiadas peticiones. Espera un minuto e inténtalo de nuevo."}, status_code=429,
                                headers={"Retry-After": "60"})
        q.append(now)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request, call_next):
    try:
        resp = await call_next(request)
    except Exception:  # noqa: BLE001 — se registra completo; al cliente no se le filtran detalles internos
        log.exception("Error no controlado en %s %s", request.method, request.url.path)
        resp = JSONResponse({"detail": "Error interno. Ya ha quedado registrado."}, status_code=500)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


# CORS va el último para ser la capa exterior: así también lo llevan los 429 y los 500, y la web puede leer el motivo
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])

app.include_router(router)
app.include_router(debates)
app.include_router(harvest)
app.include_router(admin)
app.include_router(review)
