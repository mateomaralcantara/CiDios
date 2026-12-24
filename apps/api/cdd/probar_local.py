"""Prueba la aplicación completa en tu PC con una base propia y desechable: nada toca la base pública de Supabase.

Uso:  python -m cdd.probar_local [--reiniciar] [--sin-navegador]
Arranca un PostgreSQL portátil (paquete pixeltable-pgserver, sin Docker), la API con su worker y la web, todo en una ventana.
Las claves de Gemini y OpenAlex se leen de apps/api/.env; el resto de ese archivo se ignora. Ctrl+C lo cierra todo.
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from .memoria import Memory
from .paths import repo_root

API_PORT, WEB_PORT, DB_NAME = 8000, 3000, "cdd_local"
DATA = Path.home() / ".cienciaydios"
WEB_URL = f"http://localhost:{WEB_PORT}"


def busy(port: int) -> bool:
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            continue
    return False


def isolate(database_url: str) -> None:
    """Las variables de entorno mandan sobre .env: se apuntan a la base local y se apaga Supabase."""
    os.environ.update({"CDD_DATABASE_URL": database_url, "CDD_ENV": "development", "CDD_DEV_AUTH": "true",
                       "CDD_RUN_WORKER_IN_API": "true", "CDD_CORS_ORIGINS": WEB_URL, "CDD_SUPABASE_URL": "",
                       "CDD_SUPABASE_JWKS_URL": "", "CDD_SUPABASE_JWT_SECRET": "", "CDD_CLIENT_IP_HEADER": ""})
    from .config import Settings
    if not Settings().ollama_model:      # en el PC, Ollama se usa si está instalado; CDD_OLLAMA_MODEL en .env elige el modelo
        os.environ["CDD_OLLAMA_MODEL"] = "auto"


def quick_engine() -> str:
    """Qué modelo atenderá las investigaciones rápidas, comprobándolo de verdad."""
    from .config import get_settings
    from .providers import ollama
    s = get_settings()
    backup = "Gemini" if s.gemini_api_key and s.ollama_fallback_gemini else "ningún modelo"
    name, reason = ollama.status()
    if name is None:
        return f"{backup}. {reason}"
    return f"Ollama, {name} (en tu PC, sin coste)"


def prepare_database(server_uri: str, restart: bool, folder: Path) -> Memory:
    import psycopg

    from .db import close_pool
    from .dbreset import reset, update_local
    with psycopg.connect(server_uri) as conn:
        exists = conn.execute("select 1 from pg_database where datname=%s", (DB_NAME,)).fetchone()
    memory = Memory(folder)
    if memory.damaged:
        print(f"AVISO: archivos de memoria ilegibles (no se tocan): {', '.join(memory.damaged)}")
    if exists:
        try:
            memory.save_new()        # antes de borrar nada, lo que hubiera queda a salvo
        except Exception as e:  # noqa: BLE001
            if restart:
                raise SystemExit(f"No se reinicia la base: antes hay que guardar tus investigaciones y no se pudo ({e}).") from None
            print(f"AVISO: no se pudo guardar la copia de las investigaciones: {e}")
        finally:
            close_pool()
    if exists and not restart:
        update_local(os.environ["CDD_DATABASE_URL"])
        from .db import service_tx
        from .seed import seed_agents
        with service_tx() as conn:
            seed_agents(conn)            # agentes nuevos de esta versión
        close_pool()
        print("Base local: se conserva la de la última vez (usa --reiniciar para empezar de cero).")
        return memory
    print("Preparando la base local…")
    reset(os.environ["CDD_DATABASE_URL"])
    from . import seed
    seed.run(dev_users=True)
    done, failed = memory.restore_all()
    if done:
        print(f"Memoria: {done} investigaciones recuperadas.")
    for f in failed:
        print(f"AVISO: no se pudo recuperar {f}")
    close_pool()
    return memory


def start_web(log_path: Path) -> subprocess.Popen:
    web = repo_root() / "apps" / "web"
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("No se encuentra npm. Instala Node.js desde https://nodejs.org y vuelve a intentarlo.")
    if not (web / "node_modules").exists():
        print("Instalando la web (solo la primera vez)…")
        subprocess.run([npm, "ci"], cwd=web, check=True)
    env = {**os.environ, "NEXT_PUBLIC_LOCAL_TEST": "true", "NEXT_PUBLIC_API_URL": f"http://localhost:{API_PORT}"}
    return subprocess.Popen([npm, "run", "dev"], cwd=web, env=env, stdout=log_path.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)


def stop_tree(proc: subprocess.Popen) -> None:
    import psutil
    try:
        parent = psutil.Process(proc.pid)
        family = [*parent.children(recursive=True), parent]
    except psutil.NoSuchProcess:
        return
    for p in family:
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            continue
    psutil.wait_procs(family, timeout=5)


def announce(open_browser: bool, log_path: Path) -> None:
    """Avisa cuando la web responde de verdad."""
    for _ in range(120):
        try:
            with urllib.request.urlopen(WEB_URL, timeout=30):
                print(f"\n  LISTO → {WEB_URL}\n  Entrar como propietario → Investigar → Profunda\n  Para cerrar todo: Ctrl+C\n", flush=True)
                if open_browser:
                    webbrowser.open(f"{WEB_URL}/entrar")
                return
        except OSError:
            time.sleep(1)
    print(f"La web no arrancó. Mira {log_path}", flush=True)


def main(argv: list[str]) -> None:
    taken = [p for p in (API_PORT, WEB_PORT) if busy(p)]
    if taken:
        raise SystemExit(f"Ya hay algo funcionando en el puerto {' y '.join(map(str, taken))}. Cierra las ventanas donde tengas "
                         "la API y la web (Ctrl+C en cada una) y vuelve a intentarlo.")
    try:
        import pixeltable_pgserver as pg
    except ImportError:
        raise SystemExit("Falta el PostgreSQL portátil:  python -m pip install pixeltable-pgserver==0.7.2") from None
    DATA.mkdir(exist_ok=True)
    server = pg.get_server(DATA / "db", cleanup_mode="stop")
    isolate(server.get_uri(database=DB_NAME))
    from .config import get_settings
    get_settings.cache_clear()
    memory = prepare_database(server.get_uri(), "--reiniciar" in argv, DATA / "memoria")
    s = get_settings()
    print(f"Investigación rápida:   {quick_engine()}")
    print(f"Investigación profunda: {'Gemini, ' + s.gemini_model if s.gemini_api_key else 'SIN CLAVE de Gemini: no se extraerán hechos nuevos'}")
    print(f"Memoria: {len(memory.saved)} investigaciones guardadas en {memory.folder}")
    print("Esta prueba usa una base local. Solo el gasto de Gemini cuesta dinero (tope: 1 USD por investigación).")
    log_path = DATA / "web.log"
    web = start_web(log_path)
    threading.Thread(target=announce, args=("--sin-navegador" not in argv, log_path), daemon=True).start()
    stop = threading.Event()
    threading.Thread(target=memory.watch, args=(stop,), daemon=True).start()
    try:
        import uvicorn
        uvicorn.run("cdd.main:app", host="127.0.0.1", port=API_PORT, log_level="warning")
    finally:
        stop.set()
        stop_tree(web)
        try:
            memory.save_new()
        except Exception as e:  # noqa: BLE001 — se reintenta al volver a arrancar
            print(f"AVISO: la última copia de las investigaciones queda pendiente: {e}")
        print("Todo cerrado.")


if __name__ == "__main__":
    main(sys.argv[1:])
