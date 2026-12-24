"use client";
// ChatDe: el tema, quién modera y quién se sienta a la mesa. El debate empieza en su propia sala.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { useOwnPhoto } from "@/components/Portraits";
import { api, formatDate } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Debate, type Debater, MODE_KEY, type Mode, NAME_KEY, STUDENT, agentId, savedMode } from "@/lib/debate";

interface Row { id: string; topic: string; status: string; created_at: string; messages: number }
interface Engine { enabled: boolean; model: string | null; reason: string | null }
const EXAMPLES = ["La historia de la Biblia", "¿Hay conflicto entre el Big Bang y la creación?", "¿Puede haber moral sin religión?"];
const MAX = 12;
const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

export default function ChatDe() {
  const { session, ready } = useAuth();
  const router = useRouter();
  const [topic, setTopic] = useState("");
  const [name, setName] = useState("");
  const { own, setOwn } = useOwnPhoto();
  const [mode, setMode] = useState<Mode>("text");
  const [runId, setRunId] = useState<string | null>(null);
  const [seats, setSeats] = useState<string[]>([]);
  const [touched, setTouched] = useState(false);          // ya elegiste tú: la propuesta no lo pisa
  const [suggested, setSuggested] = useState<string[]>([]);
  const [find, setFind] = useState("");
  const [people, setPeople] = useState<Debater[]>([]);
  const [rows, setRows] = useState<Row[]>([]);
  const [engines, setEngines] = useState<Record<"ollama" | "gemini", Engine> | null>(null);
  const [chosen, setChosen] = useState<"ollama" | "gemini" | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const token = session?.token;
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    setTopic((t) => t || (q.get("tema") ?? "")); setRunId(q.get("investigacion"));
    setMode(savedMode());
    setName((n) => n || (window.localStorage.getItem(NAME_KEY) ?? ""));
  }, []);
  useEffect(() => {
    if (!token) return;
    const fail = (e: Error) => setErr(e.message);
    api<Debater[]>("/v1/debates/participants", { token }).then(setPeople).catch(fail);
    api<Row[]>("/v1/debates", { token }).then(setRows).catch(fail);
    api<Record<"ollama" | "gemini", Engine>>("/v1/engines", { token }).then(setEngines).catch(fail);
  }, [token]);
  // La propuesta sigue al tema mientras no hayas elegido tú
  useEffect(() => {
    if (!token || topic.trim().length < 5) return;
    let current = true;
    const t = setTimeout(() => api<{ seats: string[] }>("/v1/debates/suggest", { token, body: { topic } }).then((r) => { if (current) setSuggested(r.seats); }).catch(() => null), 500);
    return () => { current = false; clearTimeout(t); };
  }, [topic, token]);
  const table = touched ? seats : suggested;
  const engine = chosen ?? (["ollama", "gemini"] as const).find((e) => engines?.[e].model) ?? null;
  if (ready && !session) return <p className="ui">Necesitas <Link className="underline" href="/entrar">entrar</Link> para abrir un debate.</p>;
  const toggle = (c: string) => { setTouched(true); setSeats(table.includes(c) ? table.filter((x) => x !== c) : table.length < MAX ? [...table, c] : table); };
  const start = async () => {
    setErr(null); setBusy(true);
    try {
      window.localStorage.setItem(NAME_KEY, name.trim());
      window.localStorage.setItem(MODE_KEY, mode);
      const d = await api<Debate>("/v1/debates", { token, body: { topic, seats: table.length ? table : null, engine, run_id: runId, moderator: name.trim() || null } });
      router.push(`/debate/${d.id}`);
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  const remove = async (id: string) => {
    if (!window.confirm("¿Borrar este debate? No se puede recuperar.")) return;
    try { await api(`/v1/debates/${id}`, { token, method: "DELETE" }); setRows((r) => r.filter((x) => x.id !== id)); } catch (e) { setErr((e as Error).message); }
  };
  const shown = people.filter((p) => fold(`${p.tag} ${p.name} ${p.role} ${p.field}`).includes(fold(find.trim())))
    .sort((a, b) => Number(table.includes(b.code)) - Number(table.includes(a.code)));
  return (
    <div className="ui">
      <h1 className="text-4xl font-bold">ChatDe</h1>
      <p className="muted mx-auto mt-2 max-w-3xl">Tú moderas: eliges quién se sienta a la mesa, preguntas y das la palabra. Nadie habla sin tu turno.</p>
      <form className="mt-6 space-y-5 text-left" onSubmit={(e) => { e.preventDefault(); void start(); }}>
        <div className="card grid gap-4 p-5 md:grid-cols-[1fr_16rem]">
          <div>
            <label className="block font-semibold" htmlFor="topic">Tema del debate</label>
            <textarea id="topic" data-testid="debate-topic" className="input mt-1 min-h-24" value={topic} onChange={(e) => setTopic(e.target.value)} minLength={5} maxLength={1000} required />
            <div className="mt-2 flex flex-wrap gap-2 text-xs">{EXAMPLES.map((x) => <button key={x} type="button" className="chip cursor-pointer bg-stone-100 text-left dark:bg-stone-800" onClick={() => setTopic(x)}>{x}</button>)}</div>
            {runId && <p className="muted mt-2 text-sm">Usarán los hechos comprobados de tu investigación. <button type="button" className="underline" onClick={() => setRunId(null)}>No usarla</button></p>}
          </div>
          <div className="flex flex-col items-center gap-2 text-center">
            <Avatar code="user" size={104} title="Quien modera" />
            <div className="flex gap-3 text-sm"><label className="cursor-pointer underline focus-within:ring-2">{own ? "Cambiar foto" : "Poner mi foto"}
              <input type="file" accept="image/*" className="sr-only" data-testid="own-photo" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) { setErr(null); setOwn(f).catch((x: Error) => setErr(x.message)); } }} /></label>
              {own && <button type="button" className="cursor-pointer underline" onClick={() => void setOwn(null)}>Quitar</button>}</div>
            <label className="block w-full font-semibold" htmlFor="moderator">Tu nombre
              <input id="moderator" data-testid="moderator-name" className="input mt-1" maxLength={40} value={name} onChange={(e) => setName(e.target.value)} placeholder="Cómo te llamarán" /></label>
            <span className="muted text-xs"><strong>{STUDENT}</strong> y moderas tú. Tu foto se queda en este navegador.</span>
          </div>
        </div>
        <fieldset className="card p-5" data-testid="mode">
          <legend className="sr-only">Cómo quieres debatir</legend><p className="text-xl font-semibold">Cómo quieres debatir</p>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">{([["text", "✍️", "Por escrito", "Escribes y lees. Tú marcas las palabras de cada intervención, hasta 500."],
            ["voice", "🎙️", "Chat de voz", "Hablas con el micrófono y los agentes te contestan en voz alta. Tú marcas los minutos de cada uno."]] as const).map(([v, icon, title, about]) => (
            <label key={v} className={`card flex cursor-pointer items-center gap-3 p-4 ${mode === v ? "ring-2 ring-amber-500" : ""}`}>
              <input type="radio" name="mode" className="h-5 w-5" checked={mode === v} onChange={() => setMode(v)} data-testid={`mode-${v}`} />
              <span className="text-3xl" aria-hidden>{icon}</span><span><strong className="block">{title}</strong><span className="muted text-sm">{about}</span></span></label>))}</div>
        </fieldset>
        <fieldset className="card p-5">
          <legend className="sr-only">La mesa</legend>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div><p className="text-xl font-semibold">La mesa</p>
              <p className="muted text-sm" data-testid="seats-note">{table.length === 0 ? "Escribe el tema y te propondré a los más adecuados." : table.length === 1 ? "Elige al menos a uno más." : `${table.length} en la mesa${touched ? "" : ", propuestos para este tema: revisa sus oficios y cambia a quien quieras"} (máximo ${MAX}).`}</p></div>
            <input className="input max-w-xs" aria-label="Buscar participante" placeholder="Buscar: historia, teología…" value={find} onChange={(e) => setFind(e.target.value)} />
          </div>
          <div className="mt-3 grid max-h-[30rem] gap-2 overflow-y-auto p-1 sm:grid-cols-2 lg:grid-cols-3">{shown.map((p) => {
            const on = table.includes(p.code);
            return (
              <label key={p.code} title={p.about} className={`card flex cursor-pointer items-center gap-3 p-2.5 text-sm transition ${on ? "ring-2 ring-amber-500" : "opacity-85"}`}>
                <Avatar code={p.code} size={52} title={p.name} />
                <span className="min-w-0 flex-1"><strong className="block">{p.name}</strong><span className="muted block leading-snug">{p.role}</span><span className="muted block text-xs">ID {agentId(p.id)} · {p.tag}</span>
                  {suggested.includes(p.code) && <span className="accent text-xs font-semibold">Propuesto para este tema</span>}</span>
                <input type="checkbox" className="h-5 w-5" checked={on} disabled={!on && table.length >= MAX} onChange={() => toggle(p.code)} data-testid={`seat-${p.code}`} />
              </label>);
          })}</div>
        </fieldset>
        {engines && <fieldset className="card p-4 text-sm"><legend className="sr-only">Motor de IA</legend><p className="font-semibold">Motor de IA</p>
          <div className="mt-1 flex flex-wrap gap-4">{(["ollama", "gemini"] as const).filter((e) => engines[e].enabled).map((e) => (
            <label key={e} className={engines[e].model ? "" : "opacity-60"}><input type="radio" name="engine" className="mr-2" checked={engine === e} disabled={!engines[e].model} onChange={() => setChosen(e)} />
              {e === "ollama" ? "Ollama (en tu PC, sin coste; una intervención larga puede tardar minutos)" : "Gemini (tiene coste)"}{!engines[e].model && engines[e].reason && <span className="muted"> · {engines[e].reason}</span>}</label>))}</div></fieldset>}
        <div className="text-center"><button className="btn btn-primary" data-testid="debate-start" disabled={busy || table.length === 1}>{busy ? "Abriendo la sala…" : "Abrir la sala"}</button></div>
        {err && <p role="alert" className="text-sm text-rose-700 dark:text-rose-400">{err}</p>}
      </form>
      {rows.length > 0 && <section className="mt-10 text-left"><h2 className="mb-3 text-2xl font-semibold">Tus debates</h2>
        <ul className="space-y-2">{rows.map((r) => <li key={r.id} className="card flex items-center justify-between gap-3 p-3">
          <span><Link className="font-semibold underline" href={`/debate/${r.id}`}>{r.topic}</Link>
            <span className="muted block text-xs">{formatDate(r.created_at)} · {r.messages} intervenciones{r.status === "closed" ? " · cerrado" : ""}</span></span>
          <button className="btn text-xs" aria-label={`Borrar el debate: ${r.topic}`} onClick={() => remove(r.id)}>Borrar</button></li>)}</ul></section>}
    </div>);
}
