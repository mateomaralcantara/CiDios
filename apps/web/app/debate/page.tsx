"use client";
// ChatDe: elegir tema y participantes. El debate empieza en su propia sala.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, formatDate } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Debate, Debater } from "@/lib/debate";

interface Row { id: string; topic: string; status: string; created_at: string; messages: number }
interface Engine { enabled: boolean; model: string | null; reason: string | null }
const EXAMPLES = ["¿Hay conflicto entre el Big Bang y la creación?", "¿Existe el libre albedrío?", "¿Puede haber moral sin religión?"];
const MAX = 6;

export default function ChatDe() {
  const { session, ready } = useAuth();
  const router = useRouter();
  const [topic, setTopic] = useState("");
  const [runId, setRunId] = useState<string | null>(null);
  const [seats, setSeats] = useState<string[]>([]);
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
  }, []);
  useEffect(() => {
    if (!token) return;
    const fail = (e: Error) => setErr(e.message);
    api<Debater[]>("/v1/debates/participants", { token }).then(setPeople).catch(fail);
    api<Row[]>("/v1/debates", { token }).then(setRows).catch(fail);
    api<Record<"ollama" | "gemini", Engine>>("/v1/engines", { token }).then(setEngines).catch(fail);
  }, [token]);
  const engine = chosen ?? (["ollama", "gemini"] as const).find((e) => engines?.[e].model) ?? null;
  if (ready && !session) return <p className="ui">Necesitas <Link className="underline" href="/entrar">entrar</Link> para abrir un debate.</p>;
  const toggle = (c: string) => setSeats((s) => (s.includes(c) ? s.filter((x) => x !== c) : s.length < MAX ? [...s, c] : s));
  const start = async () => {
    setErr(null); setBusy(true);
    try {
      const d = await api<Debate>("/v1/debates", { token, body: { topic, seats: seats.length ? seats : null, engine, run_id: runId } });
      router.push(`/debate/${d.id}?empezar=1`);
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  const remove = async (id: string) => {
    if (!window.confirm("¿Borrar este debate? No se puede recuperar.")) return;
    try { await api(`/v1/debates/${id}`, { token, method: "DELETE" }); setRows((r) => r.filter((x) => x.id !== id)); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div>
      <h1 className="text-3xl font-bold">ChatDe</h1>
      <p className="muted mx-auto mt-2 max-w-3xl">Pon un tema y los agentes lo debaten entre ellos. Puedes intervenir cuando quieras.</p>
      <form className="ui card mt-6 space-y-4 p-5 text-left" onSubmit={(e) => { e.preventDefault(); void start(); }}>
        <div>
          <label className="block font-semibold" htmlFor="topic">Tema del debate</label>
          <textarea id="topic" data-testid="debate-topic" className="input mt-1 min-h-24" value={topic} onChange={(e) => setTopic(e.target.value)} minLength={5} maxLength={1000} required />
          <div className="mt-2 flex flex-wrap gap-2 text-xs">{EXAMPLES.map((x) => <button key={x} type="button" className="chip cursor-pointer bg-stone-100 text-left dark:bg-stone-800" onClick={() => setTopic(x)}>{x}</button>)}</div>
          {runId && <p className="muted mt-2 text-sm">Usarán los hechos comprobados de tu investigación. <button type="button" className="underline" onClick={() => setRunId(null)}>No usarla</button></p>}
        </div>
        <fieldset>
          <legend className="font-semibold">Quién debate</legend>
          <p className="muted text-sm" data-testid="seats-note">{seats.length === 0 ? "Si no eliges a nadie, entran los cuatro más adecuados al tema." : seats.length === 1 ? "Elige al menos a uno más." : `${seats.length} elegidos (máximo ${MAX}).`}</p>
          <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{people.map((p) => (
            <label key={p.code} title={p.about} className={`card cursor-pointer p-2 text-sm ${seats.includes(p.code) ? "ring-2 ring-amber-500" : ""}`}>
              <input type="checkbox" className="mr-2" checked={seats.includes(p.code)} disabled={!seats.includes(p.code) && seats.length >= MAX} onChange={() => toggle(p.code)} data-testid={`seat-${p.code}`} />
              <strong>{p.name}</strong> <span className="muted">· {p.role}</span></label>))}</div>
        </fieldset>
        {engines && <fieldset className="text-sm"><legend className="font-semibold">Motor de IA</legend>
          <div className="mt-1 flex flex-wrap gap-4">{(["ollama", "gemini"] as const).filter((e) => engines[e].enabled).map((e) => (
            <label key={e} className={engines[e].model ? "" : "opacity-60"}><input type="radio" name="engine" className="mr-2" checked={engine === e} disabled={!engines[e].model} onChange={() => setChosen(e)} />
              {e === "ollama" ? "Ollama (en tu PC, sin coste, más lento)" : "Gemini (tiene coste)"}{!engines[e].model && engines[e].reason && <span className="muted"> · {engines[e].reason}</span>}</label>))}</div></fieldset>}
        <button className="btn btn-primary" data-testid="debate-start" disabled={busy || seats.length === 1}>{busy ? "Abriendo la sala…" : "Empezar el debate"}</button>
        {err && <p role="alert" className="text-sm text-rose-700 dark:text-rose-400">{err}</p>}
      </form>
      {rows.length > 0 && <section className="ui mt-10 text-left"><h2 className="mb-3 text-2xl font-semibold">Tus debates</h2>
        <ul className="space-y-2">{rows.map((r) => <li key={r.id} className="card flex items-center justify-between gap-3 p-3">
          <span><Link className="font-semibold underline" href={`/debate/${r.id}`}>{r.topic}</Link>
            <span className="muted block text-xs">{formatDate(r.created_at)} · {r.messages} intervenciones{r.status === "closed" ? " · cerrado" : ""}</span></span>
          <button className="btn text-xs" aria-label={`Borrar el debate: ${r.topic}`} onClick={() => remove(r.id)}>Borrar</button></li>)}</ul></section>}
    </div>);
}
