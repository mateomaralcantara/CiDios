"use client";
// Recolector web: preparar una tarea, ensayarla y seguirla. Solo para el propietario.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, formatDate } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Scope = "page" | "prefix" | "host";
interface Form { name: string; seeds: string[]; scope: Scope; keywords: string[]; max_pages: number; max_depth: number; delay_s: number; doc_kind: "primary_text" | "secondary_text";
  authors: string[]; license_code?: "PUBLIC-DOMAIN" | "USER-PRIVATE" | null; rights_statement?: string }
interface Template extends Form { id: string; about: string }
interface Row { id: string; name: string; status: string; created_at: string; pages: number; saved: number }
interface Sample { url: string; title: string; chars: number; saved: boolean; reason: string; license: string; text: string }
interface Task extends Form { id: string; status: "draft" | "running" | "paused" | "done"; note: string; counts: Record<string, number>;
  preview: { ok: boolean; problem: string; links: number; minutes?: number; examples?: string[]; samples: Sample[] } | null;
  pages: { id: number; url: string; shown_url: string; status: string; note: string; title: string; license_code: string | null; chars: number; document_id: string | null }[] }

const STATUS = { draft: "Preparada, sin lanzar", running: "Recogiendo", paused: "En pausa", done: "Terminada" } as Record<string, string>;
const PAGE = { queued: "En cola", fetching: "Leyendo", saved: "Guardada", skipped: "Descartada", failed: "Falló" } as Record<string, string>;
const EMPTY = { name: "", seeds: "", scope: "prefix" as Scope, keywords: "", max_pages: 100, max_depth: 2, delay_s: 3, doc_kind: "secondary_text" as Form["doc_kind"], authors: "", license: "" as "" | "PUBLIC-DOMAIN" | "USER-PRIVATE", rights: "" };
const list = (s: string, by: RegExp) => s.split(by).map((x) => x.trim()).filter(Boolean);
const num = (n: number) => n.toLocaleString("es");

export default function Recoleccion() {
  const { session, ready } = useAuth();
  const token = session?.token;
  const owner = session?.role === "owner";
  const [templates, setTemplates] = useState<Template[]>([]);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [task, setTask] = useState<Task | null>(null);
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const loadRows = useCallback(() => api<Row[]>("/v1/harvest/tasks", { token }).then(setRows).catch((e) => setErr(e.message)), [token]);
  useEffect(() => {
    if (!owner) return;
    void loadRows();
    api<Template[]>("/v1/harvest/templates", { token }).then(setTemplates).catch((e) => setErr(e.message));
  }, [owner, token, loadRows]);
  const id = task?.id, running = task?.status === "running";
  useEffect(() => {
    if (!running || !id) return;
    const t = setInterval(() => api<Task>(`/v1/harvest/tasks/${id}`, { token }).then((x) => { setTask((now) => (now?.id === id ? x : now)); if (x.status !== "running") void loadRows(); }).catch(() => null), 3000);
    return () => clearInterval(t);
  }, [running, id, token, loadRows]);
  if (ready && !owner) return <p className="ui">Esta pantalla es solo para el propietario. <Link className="underline" href="/entrar">Entrar</Link></p>;

  const run = async (what: string, job: () => Promise<void>) => { setErr(null); setBusy(what); try { await job(); } catch (e) { setErr((e as Error).message); } finally { setBusy(null); } };
  const open = (tid: string) => run("abrir", async () => setTask(await api<Task>(`/v1/harvest/tasks/${tid}`, { token })));
  const act = (action: "preview" | "start" | "pause") => run(action, async () => { setTask(await api<Task>(`/v1/harvest/tasks/${task!.id}/${action}`, { token, method: "POST" })); void loadRows(); });
  const prepare = (form: Form) => run("preparar", async () => {
    const t = await api<Task>("/v1/harvest/tasks", { token, body: form });
    setTask(t); setF(EMPTY); void loadRows();
    setTask(await api<Task>(`/v1/harvest/tasks/${t.id}/preview`, { token, method: "POST" }));
  });
  const remove = () => {
    if (!task || !window.confirm("¿Borrar esta tarea? Los textos ya guardados se quedan en tu biblioteca.")) return;
    void run("borrar", async () => { await api(`/v1/harvest/tasks/${task.id}`, { token, method: "DELETE" }); setTask(null); void loadRows(); });
  };
  const saved = task?.counts.saved ?? 0, waiting = (task?.counts.queued ?? 0) + (task?.counts.fetching ?? 0);
  const ready1 = templates.filter((t) => !rows?.some((r) => r.name === t.name));
  return (
    <div>
      <h1 className="text-3xl font-bold">Recolector</h1>
      <p className="muted mx-auto mt-2 max-w-3xl">Rut recorre los sitios que le indiques y lleva sus textos a tu biblioteca. Después, tus agentes los leen y los citan.</p>
      {err && <p role="alert" className="ui mt-4 text-sm text-rose-700 dark:text-rose-400">{err}</p>}

      {rows && ready1.map((t) => (
        <section key={t.id} className="card mx-auto mt-6 max-w-4xl p-5 text-left" data-testid="template">
          <p className="ui accent text-sm font-semibold uppercase tracking-[0.14em]">{rows.length ? "Tarea preparada" : "Tu primera tarea"}</p>
          <h2 className="mt-1 text-2xl font-semibold">{t.name}</h2>
          <p className="mt-1">{t.about}</p>
          <button className="btn btn-primary mt-3" data-testid="use-template" disabled={!!busy} onClick={() => prepare(t)}>{busy === "preparar" ? "Ensayando…" : "Ensayar"}</button>
          <span className="ui muted ml-3 text-sm">Lee dos páginas y te enseña el resultado, sin guardar nada.</span>
        </section>))}

      {task && (
        <section className="card ui mx-auto mt-6 max-w-4xl p-5 text-left" data-testid="harvest-task">
          <div className="flex flex-wrap items-baseline justify-between gap-2"><h2 className="text-2xl font-semibold">{task.name}</h2><strong className="text-sm" data-testid="harvest-status">{STATUS[task.status]}</strong></div>
          {task.note && <p className="mt-2 rounded-lg bg-amber-100 p-3 text-sm text-amber-950 dark:bg-amber-950 dark:text-amber-100">{task.note}</p>}
          {busy === "preparar" || busy === "preview" ? <p className="muted mt-3 animate-pulse text-sm" role="status">Ensayando: leo dos páginas del sitio…</p> : task.status === "draft" && task.preview && (
            <div className="mt-4 text-sm" data-testid="preview">
              {task.preview.ok ? <p className="font-semibold">El ensayo salió bien: {num(task.preview.links)} enlaces por seguir{task.preview.minutes ? `, unos ${task.preview.minutes} min` : ""}.</p>
                : <p className="font-semibold text-rose-700 dark:text-rose-400">El ensayo no encontró nada que guardar: {task.preview.problem.toLowerCase()}.</p>}
              <ul className="mt-3 space-y-3">{task.preview.samples.map((s) => <li key={s.url} className="border-l-2 pl-3" style={{ borderColor: "var(--accent)" }}>
                <p className="font-semibold">{s.title}</p><p className="muted break-all text-xs">{s.url}</p>
                <p>{s.saved ? `Se guardaría: ${num(s.chars)} caracteres, licencia ${s.license}.` : `No se guardaría. ${s.reason}.`}</p>
                {s.saved && <p className="muted mt-1">«{s.text.slice(0, 280)}…»</p>}</li>)}</ul>
            </div>)}
          {task.status !== "draft" && <p className="mt-3" data-testid="harvest-progress">{num(saved)} {saved === 1 ? "texto guardado" : "textos guardados"} · {num(waiting)} en cola{task.counts.skipped ? ` · ${num(task.counts.skipped)} descartadas` : ""}{task.counts.failed ? ` · ${num(task.counts.failed)} con fallo` : ""}</p>}
          <div className="mt-4 flex flex-wrap gap-2">
            {task.status !== "running" && (task.status !== "done" || !!task.counts.failed) && <button className="btn btn-primary" data-testid="harvest-start" disabled={!!busy} onClick={() => act("start")}>{task.status === "draft" ? "Empezar a recoger" : task.status === "done" ? "Reintentar los fallos" : "Continuar"}</button>}
            {running && <button className="btn" disabled={!!busy} onClick={() => act("pause")}>Pausar</button>}
            {task.status === "draft" && <button className="btn" disabled={!!busy} onClick={() => act("preview")}>Repetir el ensayo</button>}
            {saved > 0 && <Link className="btn" href="/biblioteca">Ver la biblioteca</Link>}
            <button className="btn" disabled={!!busy} onClick={remove}>Borrar la tarea</button>
          </div>
          {running && <p className="muted mt-3 text-sm">Va despacio a propósito, para no molestar al sitio. Puedes ir a otra pantalla: sigue sola mientras el programa esté abierto.</p>}
          {task.pages.length > 0 && <details className="mt-4 text-sm" open={running}><summary className="cursor-pointer font-semibold">Páginas</summary>
            <ul className="mt-2 max-h-96 space-y-1 overflow-y-auto">{task.pages.map((g) => <li key={g.id} className="break-words">
              <strong>{PAGE[g.status]}</strong> · {g.document_id ? <Link className="underline" href={`/biblioteca/${g.document_id}`}>{g.title}</Link> : <span className="break-all">{g.title || g.shown_url}</span>}
              {g.status === "saved" ? <span className="muted"> · {num(g.chars)} caracteres · {g.license_code}</span> : g.note && <span className="muted"> · {g.note}</span>}</li>)}</ul></details>}
        </section>)}

      {!!rows?.length && <section className="ui mx-auto mt-8 max-w-4xl text-left"><h2 className="mb-3 text-2xl font-semibold">Tus tareas</h2>
        <ul className="space-y-2">{rows.map((r) => <li key={r.id}><button className={`card w-full p-3 text-left ${r.id === id ? "ring-2 ring-amber-500" : ""}`} onClick={() => open(r.id)}>
          <span className="block font-semibold">{r.name}</span><span className="muted text-xs">{STATUS[r.status]} · {num(r.saved)} guardadas de {num(r.pages)} páginas · {formatDate(r.created_at)}</span></button></li>)}</ul></section>}

      <details className="card ui mx-auto mt-8 max-w-4xl p-5 text-left" data-testid="new-task"><summary className="cursor-pointer text-xl font-semibold">Preparar otra tarea</summary>
        <form className="mt-4 space-y-4 text-sm" onSubmit={(e) => { e.preventDefault(); void prepare({ name: f.name, seeds: list(f.seeds, /\s+/), scope: f.scope, keywords: list(f.keywords, /,/), max_pages: f.max_pages, max_depth: f.scope === "page" ? 0 : f.max_depth,
          delay_s: f.delay_s, doc_kind: f.doc_kind, authors: list(f.authors, /,/), license_code: f.license || null, rights_statement: f.rights }); }}>
          <label className="block font-semibold">Nombre<input className="input mt-1" required minLength={3} maxLength={200} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label className="block font-semibold">Direcciones web, una por línea<textarea className="input mt-1 min-h-20" required value={f.seeds} placeholder="https://" onChange={(e) => setF({ ...f, seeds: e.target.value })} /></label>
          <fieldset><legend className="font-semibold">Hasta dónde llegar</legend>{([["page", "Solo esas páginas"], ["prefix", "Esas páginas y las que cuelgan de ellas"], ["host", "Todo el sitio"]] as const).map(([v, t]) => (
            <label key={v} className="mr-4 mt-1 inline-block"><input type="radio" name="scope" className="mr-2" checked={f.scope === v} onChange={() => setF({ ...f, scope: v })} />{t}</label>))}</fieldset>
          <fieldset><legend className="font-semibold">Con qué derecho se guardan</legend>{([["", "Solo páginas que declaren una licencia abierta"], ["PUBLIC-DOMAIN", "Son textos de dominio público"], ["USER-PRIVATE", "Tengo permiso para usarlos en privado"]] as const).map(([v, t]) => (
            <label key={v} className="mt-1 block"><input type="radio" name="license" className="mr-2" checked={f.license === v} onChange={() => setF({ ...f, license: v })} />{t}</label>))}
            {f.license && <input className="input mt-2" required minLength={10} maxLength={500} aria-label="Por qué" placeholder="Por qué: año de la edición, permiso recibido…" value={f.rights} onChange={(e) => setF({ ...f, rights: e.target.value })} />}</fieldset>
          <label className="block font-semibold">Solo si tratan de (opcional, separado por comas)<input className="input mt-1" value={f.keywords} placeholder="resurrección, trinidad" onChange={(e) => setF({ ...f, keywords: e.target.value })} /></label>
          <label className="block font-semibold">Autor (opcional)<input className="input mt-1" value={f.authors} onChange={(e) => setF({ ...f, authors: e.target.value })} /></label>
          <div className="flex flex-wrap gap-4">
            <label>Máximo de páginas<input type="number" className="input mt-1" min={1} max={2000} value={f.max_pages} onChange={(e) => setF({ ...f, max_pages: +e.target.value })} /></label>
            <label>Saltos de enlace<input type="number" className="input mt-1" min={0} max={6} value={f.max_depth} onChange={(e) => setF({ ...f, max_depth: +e.target.value })} /></label>
            <label>Segundos entre páginas<input type="number" className="input mt-1" min={1} max={120} value={f.delay_s} onChange={(e) => setF({ ...f, delay_s: +e.target.value })} /></label>
            <label>Tipo de texto<select className="input mt-1" value={f.doc_kind} onChange={(e) => setF({ ...f, doc_kind: e.target.value as Form["doc_kind"] })}><option value="secondary_text">Estudio o artículo</option><option value="primary_text">Obra original</option></select></label></div>
          <button className="btn btn-primary" disabled={!!busy}>Preparar y ensayar</button>
          <p className="muted text-xs">Respeta las normas que cada sitio pone a los robots. No entra donde piden contraseña, pago o captcha, ni lee páginas que solo se forman con programas en el navegador.</p>
        </form></details>
    </div>);
}
