"""Tareas de recogida: se prueban, se lanzan y avanzan página a página. La cola vive en la base, así que un reinicio no pierde nada."""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from typing import Any
from urllib.parse import unquote, urlsplit

from psycopg import Connection

from ..auth import Principal
from ..db import service_tx, user_tx
from ..library.embeddings import HashingEmbedder, _norm
from ..library.ingest import DocumentInput, DuplicateDocument, LicenseBlocked, chunk_text, ingest_document, normalize_text
from . import extract, robots
from .fetch import Later, Page, Refused, assert_public, canonical, get, host_of

log = logging.getLogger("cdd")
MAX_ATTEMPTS = 4
MIN_CHARS = 200
MAX_CHARS = 3_000_000
BUSY_S = 120            # tiempo que un sitio queda reservado mientras se le pide una página
# Páginas de gestión de wikis y foros: no son textos
_SKIP_QUERY = re.compile(r"(?:^|&)(action|oldid|diff|redlink|printable|veaction|replytocom|share|print)=", re.I)
_SKIP_FILE = re.compile(r"\.(jpe?g|png|gif|svg|webp|ico|css|js|zip|gz|rar|mp[34]|ogg|webm|avi|exe|epub|mobi|docx?|xlsx?|pptx?|xml|json|rss)$", re.I)

TEMPLATES: list[dict[str, Any]] = [{
    "id": "ciudad-de-dios", "name": "La ciudad de Dios, de Agustín de Hipona",
    "about": "La gran defensa del cristianismo de la Antigüedad, en español y completa: 22 libros en Wikisource, con licencia abierta.",
    "seeds": ["https://es.wikisource.org/wiki/La_ciudad_de_Dios"], "scope": "prefix", "max_pages": 30, "max_depth": 1, "delay_s": 5,
    "doc_kind": "primary_text", "authors": ["Agustín de Hipona"], "keywords": []}, {
    "id": "octavio", "name": "El Octavio, de Minucio Félix",
    "about": "Una de las primeras defensas del cristianismo en latín (hacia los siglos II o III): un diálogo entre un pagano y un cristiano. En español, en Wikisource.",
    "seeds": ["https://es.wikisource.org/wiki/El_Octavio"], "scope": "page", "max_pages": 1, "max_depth": 0, "delay_s": 5,
    "doc_kind": "primary_text", "authors": ["Marco Minucio Félix"], "keywords": []}, {
    "id": "apologistas-siglo-ii", "name": "Apologistas del siglo II (en inglés)",
    "about": "Justino Mártir, la Carta a Diogneto, Atenágoras, Taciano, Teófilo y el Apologético de Tertuliano, en la colección Ante-Nicene Fathers de Wikisource. "
             "Están en inglés: para hallarlos con preguntas en español hace falta un modelo de IA (Gemini u Ollama).",
    "seeds": [f"https://en.wikisource.org/wiki/Ante-Nicene_Fathers/{w}" for w in (
        "Volume_I/The_First_Apology", "Volume_I/The_Second_Apology", "Volume_I/Dialogue_with_Trypho", "Volume_I/Epistle_to_Diognetus",
        "Volume_II/A_Plea_for_the_Christians", "Volume_II/Address_to_the_Greeks", "Volume_II/Theophilus_to_Autolycus", "Volume_III/Apologetic/Apology")],
    "scope": "prefix", "max_pages": 200, "max_depth": 2, "delay_s": 6, "doc_kind": "primary_text", "authors": [], "keywords": []}]


class HarvestError(Exception):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------------ reglas de cada sitio
def _rules(host: str, scheme: str) -> robots.Rules:
    with service_tx() as conn:
        row = conn.execute("select robots, robots_status from public.harvest_hosts where host=%s and robots_at > now() - interval '1 day'", (host,)).fetchone()
    if not row:
        try:
            page = get(f"{scheme}://{host}/robots.txt", max_bytes=1_000_000)
            row = {"robots": page.text() if page.kind.startswith("text/") and page.kind != "text/html" else "", "robots_status": page.status}
        except Refused as e:
            if "interna" in str(e):
                raise
            row = {"robots": "", "robots_status": 404}         # sin robots.txt, el sitio no pone condiciones. Si falla (Later), se espera
        with service_tx() as conn:
            conn.execute("""insert into public.harvest_hosts (host, robots, robots_status, robots_at) values (%s,%s,%s,now())
                            on conflict (host) do update set robots=excluded.robots, robots_status=excluded.robots_status, robots_at=now()""",
                         (host, row["robots"].replace("\x00", ""), row["robots_status"]))
    return robots.parse(row["robots"] or "")


def in_scope(task: dict[str, Any], url: str) -> bool:
    if task["scope"] == "page":
        return url in task["seeds"]
    p = urlsplit(url)
    for seed in task["seeds"]:
        s = urlsplit(seed)
        if s.netloc != p.netloc:
            continue
        # «/libro» abarca «/libro/…»; «/libro/indice.html» abarca su carpeta
        root = s.path if s.path.endswith("/") else s.path.rsplit("/", 1)[0] + "/" if re.search(r"\.\w{2,5}$", s.path) else s.path + "/"
        if task["scope"] == "host" or p.path == s.path or p.path.startswith(root):
            return True
    return False


def _permit(task: dict[str, Any], url: str) -> None:
    if not in_scope(task, url):
        raise Refused("Lleva fuera de lo que abarca la tarea")
    p = urlsplit(url)
    if not _rules(p.netloc, p.scheme).allows(p.path + (f"?{p.query}" if p.query else "")):
        raise Refused("El sitio pide a los robots no leer esta página")


def _useful(task: dict[str, Any], links: list[str]) -> list[str]:
    out = []
    for u in links:
        p = urlsplit(u)
        if in_scope(task, u) and not _SKIP_QUERY.search(p.query) and not _SKIP_FILE.search(p.path):
            out.append(u)
    return out


def _sitemap(task: dict[str, Any], seed: str) -> list[str]:
    """Direcciones del mapa del sitio. Solo cuando la tarea abarca el sitio entero."""
    p = urlsplit(seed)
    queue = [u for u in (canonical(x, seed) for x in _rules(p.netloc, p.scheme).sitemaps) if u][:3]
    out: list[str] = []
    read = 0
    while queue and read < 6 and len(out) < task["max_pages"]:
        source, read = queue.pop(0), read + 1
        if host_of(source) != p.netloc:
            continue
        try:
            text = get(source, max_bytes=5_000_000).text()
        except (Refused, Later):
            continue
        found = [u for x in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text) if (u := canonical(x.replace("&amp;", "&")))]
        if "<sitemapindex" in text[:2000]:
            queue += found[:6]
        else:
            out += found[:task["max_pages"]]
    return _useful(task, out)


# ------------------------------------------------------------------ qué se guarda
def _license(task: dict[str, Any], text: extract.Text) -> tuple[str, str]:
    """Con qué derecho se guarda. Refused si no lo hay."""
    if task["license_code"]:
        return task["license_code"], task["rights_statement"]
    found = extract.license_of(text.license_url)
    if not found:
        raise Refused("No declara una licencia abierta")
    code, name = found
    kind = code.split("-")
    with service_tx() as conn:
        conn.execute("""insert into public.licenses (code, name, url, allows_display, allows_excerpt, allows_full_text, allows_derivatives, requires_attribution)
                        values (%s,%s,%s,true,true,true,%s,%s) on conflict (code) do nothing""", (code, name, text.license_url[:500], "ND" not in kind, code not in ("CC0-1.0", "PUBLIC-DOMAIN")))
    return code, f"{name}, declarada por la propia página"


def _judge(task: dict[str, Any], text: extract.Text) -> tuple[str, str]:
    if text.forbids_use:
        raise Refused("La página pide no ser usada por robots")
    if text.needs_browser:
        raise Refused("Se construye con programas en el navegador y no trae texto")
    if len(text.body) < MIN_CHARS:
        raise Refused("Es un índice o apenas tiene texto; se siguen sus enlaces")
    if task["keywords"]:
        words = {w[:6] for w in _norm(f"{text.title} {text.body}")}
        if not any(all(w[:6] in words for w in _norm(k)) for k in task["keywords"]):
            raise Refused("No trata de los temas pedidos")
    return _license(task, text)


def _save(task: dict[str, Any], page: Page, text: extract.Text, license_code: str, rights: str) -> str:
    author = task["authors"] or ([text.author] if text.author else [])
    body = normalize_text(text.body[:MAX_CHARS])
    chunks = chunk_text(body)
    # Índice local y gratuito: miles de páginas con el de pago serían un gasto que nadie aprobó (python -m cdd.reembed lo cambia después)
    emb = HashingEmbedder()
    vectors = [emb.embed(f"{loc}. {content}") for loc, content in chunks]
    with service_tx() as conn:
        if conn.execute("select 1 from public.documents where owner_id=%s and identifier=%s", (task["owner_id"], page.url)).fetchone():
            raise Refused("Ya estaba en tu biblioteca")
        try:
            return ingest_document(conn, DocumentInput(
                title=text.title, body=body, doc_kind=task["doc_kind"], license_code=license_code, authors=author, institution=host_of(page.url),
                language=text.language or "es", identifier=page.url, rights_statement=rights,
                provenance={"origin": "harvest", "url": page.url, "task_id": str(task["id"]), "task": task["name"]}), str(task["owner_id"]), (vectors, emb.name))["id"]
        except DuplicateDocument as e:
            raise Refused("El mismo texto ya está en la biblioteca") from e
        except LicenseBlocked as e:
            raise Refused(str(e)) from e


# ------------------------------------------------------------------ tareas
def create(p: Principal, data: dict[str, Any]) -> str:
    seeds = list(dict.fromkeys(u for x in data["seeds"] if x.strip() and (u := canonical(x))))
    if not seeds or len(seeds) < len({x.strip() for x in data["seeds"] if x.strip()}) - 5:
        raise HarvestError("Escribe al menos una dirección web completa, con https://")
    for u in seeds:
        try:
            assert_public(u)
        except Refused as e:
            raise HarvestError(f"{e}: {u}") from e
        except Later:
            pass        # el ensayo dirá que no responde
    if data.get("license_code") and len(data.get("rights_statement", "").strip()) < 10:
        raise HarvestError("Explica por qué puedes guardar estos textos (por ejemplo, el año de la edición).")
    with service_tx() as conn:
        return str(conn.execute("""insert into public.harvest_tasks (owner_id, name, seeds, scope, keywords, max_pages, max_depth, delay_s, doc_kind, authors, license_code, rights_statement)
                                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id""",
                                (p.user_id, data["name"], seeds, data["scope"], data["keywords"], data["max_pages"], data["max_depth"], data["delay_s"], data["doc_kind"],
                                 data["authors"], data.get("license_code"), data.get("rights_statement", "").strip())).fetchone()["id"])


def _mine(conn: Connection, p: Principal, task_id: str, lock: bool = False) -> dict[str, Any]:
    t = conn.execute(f"select * from public.harvest_tasks where id=%s and owner_id=%s{' for update' if lock else ''}", (task_id, p.user_id)).fetchone()
    if not t:
        raise HarvestError("Tarea no encontrada", 404)
    return t


def view(p: Principal, task_id: str) -> dict[str, Any]:
    with user_tx(p.claims) as conn:
        t = _mine(conn, p, task_id)
        t["counts"] = {r["status"]: r["n"] for r in conn.execute("select status, count(*) n from public.harvest_pages where task_id=%s group by status", (task_id,)).fetchall()}
        t["pages"] = conn.execute("""select id, url, status, note, title, license_code, chars, document_id, depth from public.harvest_pages where task_id=%s
                                     order by done_at desc nulls last, id limit 200""", (task_id,)).fetchall()
    for x in t["pages"]:
        x["shown_url"] = unquote(x["url"])
    return t


def preview(p: Principal, task_id: str) -> dict[str, Any]:
    """Ensayo con la primera dirección y uno de sus enlaces. No guarda nada."""
    with user_tx(p.claims) as conn:
        t = _mine(conn, p, task_id)
    seed = t["seeds"][0]
    out: dict[str, Any] = {"url": seed, "ok": False, "problem": "", "samples": [], "links": 0}
    try:
        page = _patiently(t, seed)
        text = extract.read(page)
        links = [u for u in _useful(t, text.links) if u != page.url] if t["max_depth"] else []
        out["links"] = len(links)
        out["examples"] = [unquote(u) for u in links[:8]]
        delay = max(float(t["delay_s"]), _rules(host_of(seed), urlsplit(seed).scheme).delay or 0)
        out["minutes"] = max(1, round(min(t["max_pages"], len(t["seeds"]) + len(links)) * (delay + 1) / 60))
        out["samples"].append(_sample(t, page, text))
        if links:
            time.sleep(1)
            other = _patiently(t, links[len(links) // 2])
            out["samples"].append(_sample(t, other, extract.read(other)))
        out["ok"] = any(s["saved"] for s in out["samples"])
        if not out["ok"]:
            out["problem"] = out["samples"][-1]["reason"]
    except (Refused, Later, ValueError) as e:
        out["problem"] = str(e)
    with service_tx() as conn:
        conn.execute("update public.harvest_tasks set preview=%s where id=%s", (json.dumps(out), task_id))
    return out


def _patiently(t: dict[str, Any], url: str) -> Page:
    """En el ensayo hay alguien esperando: si el sitio pide unos segundos, se le conceden una vez."""
    try:
        return get(url, lambda u: _permit(t, u))
    except Later as e:
        if (e.wait or 0) > 15:
            raise
        time.sleep(e.wait or 5)
        return get(url, lambda u: _permit(t, u))


def _sample(t: dict[str, Any], page: Page, text: extract.Text) -> dict[str, Any]:
    s = {"url": unquote(page.url), "title": text.title, "chars": len(text.body), "saved": True, "reason": "", "license": "",
         "text": " ".join(b for b in text.body.split("\n\n") if not b.startswith("## "))[:500]}
    try:
        s["license"] = _judge(t, text)[0]
    except Refused as e:
        s.update(saved=False, reason=str(e))
    return s


def start(p: Principal, task_id: str) -> None:
    with service_tx() as conn:
        t = _mine(conn, p, task_id, lock=True)
        if t["status"] == "running":
            return
        conn.execute("update public.harvest_tasks set status='running', note='', started_at=coalesce(started_at, now()), finished_at=null where id=%s", (task_id,))
        _enqueue(conn, t, t["seeds"], 0)
        conn.execute("update public.harvest_pages set status='queued', attempts=0, next_at=now() where task_id=%s and status='failed'", (task_id,))


def pause(p: Principal, task_id: str) -> None:
    with service_tx() as conn:
        _mine(conn, p, task_id, lock=True)
        conn.execute("update public.harvest_tasks set status='paused' where id=%s and status='running'", (task_id,))


def remove(p: Principal, task_id: str) -> None:
    """Borra la tarea. Los textos ya guardados se quedan en la biblioteca."""
    with service_tx() as conn:
        _mine(conn, p, task_id, lock=True)
        conn.execute("delete from public.harvest_tasks where id=%s", (task_id,))


def _enqueue(conn: Connection, task: dict[str, Any], urls: list[str], depth: int) -> int:
    conn.execute("select 1 from public.harvest_tasks where id=%s for update", (task["id"],))       # el tope de páginas se cuenta de uno en uno
    room = task["max_pages"] - conn.execute("select count(*) n from public.harvest_pages where task_id=%s", (task["id"],)).fetchone()["n"]
    known = {r["url"] for r in conn.execute("select url from public.harvest_pages where task_id=%s and url = any(%s)", (task["id"], urls)).fetchall()}
    fresh = [u for u in dict.fromkeys(urls) if u not in known][:max(0, room)]
    with conn.cursor() as cur:
        cur.executemany("insert into public.harvest_pages (task_id, url, host, depth) values (%s,%s,%s,%s) on conflict do nothing", [(task["id"], u, host_of(u), depth) for u in fresh])
    return len(fresh)


# ------------------------------------------------------------------ trabajo
def claim() -> tuple[dict[str, Any], dict[str, Any]] | None:
    """La siguiente página cuyo sitio ya se puede visitar. Reserva el sitio: nunca se le hacen dos peticiones a la vez."""
    with service_tx() as conn:
        page = conn.execute("""select p.* from public.harvest_pages p join public.harvest_tasks t on t.id = p.task_id
                               where t.status = 'running' and p.next_at <= now()
                                 and (p.status = 'queued' or (p.status = 'fetching' and p.claimed_at < now() - interval '10 minutes'))
                                 and not exists (select 1 from public.harvest_hosts h where h.host = p.host and h.next_at > now())
                               order by p.depth, p.id limit 1 for update of p skip locked""").fetchone()
        if not page:
            return None
        if not conn.execute("""insert into public.harvest_hosts (host, next_at) values (%s, now() + make_interval(secs => %s))
                               on conflict (host) do update set next_at = excluded.next_at where harvest_hosts.next_at <= now() returning host""",
                            (page["host"], BUSY_S)).fetchone():
            return None
        conn.execute("update public.harvest_pages set status='fetching', claimed_at=now(), attempts=attempts+1 where id=%s", (page["id"],))
        task = conn.execute("select * from public.harvest_tasks where id=%s", (page["task_id"],)).fetchone()
    return task, {**page, "attempts": page["attempts"] + 1}


def process(task: dict[str, Any], row: dict[str, Any]) -> str:
    """Lee una página, guarda su texto si procede y añade sus enlaces a la cola. Devuelve el estado en que queda."""
    status, note, title, code, chars, doc_id = "saved", "", "", None, 0, None
    wait = delay = float(task["delay_s"])
    links: list[str] = []
    retry_in: float | None = None
    try:
        page = get(row["url"], lambda u: _permit(task, u))
        delay = wait = max(delay, _rules(row["host"], urlsplit(row["url"]).scheme).delay or 0)
        text = extract.read(page)
        title, chars = text.title, len(text.body)
        if row["depth"] < task["max_depth"] and task["scope"] != "page":
            links = _useful(task, text.links)
            if task["scope"] == "host" and row["depth"] == 0:
                links = [*links, *_sitemap(task, row["url"])]
        code, rights = _judge(task, text)
        doc_id = _save(task, page, text, code, rights)
    except Refused as e:
        status, note = "skipped", str(e)
    except ValueError as e:
        status, note = "skipped", str(e)[:300]
    except Later as e:
        note = str(e)
        wait = min(3600.0, e.wait if e.wait is not None else 30.0 * 4 ** (row["attempts"] - 1))      # 30 s, 2 min, 8 min
        status, retry_in = ("queued", wait) if row["attempts"] < MAX_ATTEMPTS else ("failed", None)
    except Exception as e:  # noqa: BLE001 — una página rara no debe detener a las demás
        log.exception("Recolector: %s", row["url"])
        status, note = "failed", f"Error al procesarla ({type(e).__name__})"
    with service_tx() as conn:
        conn.execute("update public.harvest_hosts set next_at = now() + make_interval(secs => %s) where host=%s", (max(delay, wait), row["host"]))
        # Si la tarea se borró mientras tanto, no hay fila que actualizar
        conn.execute("""update public.harvest_pages set status=%s, note=%s, title=%s, license_code=%s, chars=%s, document_id=%s, next_at = now() + make_interval(secs => %s),
                          done_at = case when %s = 'queued' then null else now() end where id=%s""",
                     (status, note[:500], title[:300], code, chars, doc_id, retry_in or 0, status, row["id"]))
        if links and conn.execute("select 1 from public.harvest_tasks where id=%s", (task["id"],)).fetchone():
            _enqueue(conn, task, links, row["depth"] + 1)
        if status == "failed":        # si el sitio deja de atender, no se insiste con el resto
            last = conn.execute("select status from public.harvest_pages where task_id=%s and done_at is not null order by done_at desc, id desc limit 3", (task["id"],)).fetchall()
            if len(last) == 3 and all(x["status"] == "failed" for x in last):
                conn.execute("update public.harvest_tasks set status='paused', note=%s where id=%s and status='running'",
                             (f"En pausa: {row['host']} no atiende ({note}). Prueba más tarde.", task["id"]))
        conn.execute("""update public.harvest_tasks set status='done', finished_at=now() where id=%s and status='running'
                        and not exists (select 1 from public.harvest_pages where task_id=%s and status in ('queued','fetching'))""", (task["id"], task["id"]))
    return status


class Harvester(threading.Thread):
    """Varios a la vez avanzan en sitios distintos; al mismo sitio se le habla de uno en uno."""

    def __init__(self, stopping: threading.Event, poll_s: float = 2.0):
        super().__init__(daemon=True, name="harvester")
        self._halt, self.poll_s = stopping, poll_s

    def run(self) -> None:
        failures = 0
        while not self._halt.is_set():
            try:
                work = claim()
                if work:
                    process(*work)
                failures = 0
            except Exception as e:  # noqa: BLE001
                failures += 1
                if failures == 1 or failures % 20 == 0:
                    log.warning("Recolector: %s: %s", type(e).__name__, str(e)[:300])
                self._halt.wait(min(60.0, 2.0 ** min(failures, 6)))
                continue
            if not work:
                self._halt.wait(self.poll_s)
