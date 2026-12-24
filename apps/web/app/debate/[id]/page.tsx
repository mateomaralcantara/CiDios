"use client";
// Sala de debate. Cada turno es una llamada: así se puede parar o intervenir entre uno y otro.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Debate } from "@/lib/debate";

const COLORS = ["#0ea5e9", "#f59e0b", "#10b981", "#d946ef", "#f43f5e", "#6366f1"];
const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function Room() {
  const { id } = useParams<{ id: string }>();
  const { session, ready } = useAuth();
  const token = session?.token;
  const [d, setD] = useState<Debate | null>(null);
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [left, setLeft] = useState(0);             // turnos que quedan de la ronda en curso
  const [closing, setClosing] = useState(false);
  const running = useRef(false);
  const stop = useRef(false);
  const end = useRef<HTMLDivElement>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; stop.current = true; }; }, []);

  /** La ronda: habla uno tras otro hasta agotar los turnos, o hasta que se pulse Parar. */
  const round = useCallback(async (turns: number) => {
    if (running.current || !token) return;
    running.current = true; stop.current = false; setErr(null);
    try {
      for (let i = turns; i > 0 && !stop.current; i--) {
        setLeft(i);
        const next = await api<Debate>(`/v1/debates/${id}/turn`, { token, method: "POST" });
        if (alive.current) setD(next);
        if (!next.turns_left) break;
      }
    } catch (e) { if (alive.current) setErr((e as Error).message); } finally { running.current = false; if (alive.current) setLeft(0); }
  }, [id, token]);

  useEffect(() => {
    if (!token) return;
    api<Debate>(`/v1/debates/${id}`, { token }).then((x) => {
      setD(x);
      // Solo se arranca solo al venir de crearlo; volver a abrirlo no gasta nada
      if (new URLSearchParams(window.location.search).has("empezar") && x.messages.length === 0) {
        window.history.replaceState(window.history.state, "", window.location.pathname);
        void round(x.members.length);
      }
    }).catch((e) => setErr(e.message));
  }, [id, token, round]);
  const count = d?.messages.length ?? 0;
  useEffect(() => { if (count > 1) end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [count]);

  if (ready && !session) return <p className="ui">Necesitas <Link className="underline" href="/entrar">entrar</Link>.</p>;
  if (!d) return <p className="ui muted">{err ?? "Cargando…"}</p>;
  const color = (code: string) => COLORS[d.members.findIndex((m) => m.code === code)] ?? "var(--accent)";
  const talking = left > 0 || closing;
  const spoken = d.messages.filter((m) => m.kind === "turn").length;
  const send = async () => {
    const body = text.trim();
    if (!body) return;
    setErr(null); setText("");
    try {
      setD(await api<Debate>(`/v1/debates/${id}/messages`, { token, body: { text: body } }));
      if (!running.current) void round(Math.min(2, d.members.length));
    } catch (e) { setText(body); setErr((e as Error).message); }
  };
  const close = async () => {
    setErr(null); stop.current = true; setClosing(true);
    try {
      while (running.current) await pause(300);      // quien está hablando termina su frase
      setD(await api<Debate>(`/v1/debates/${id}/close`, { token, method: "POST" }));
    } catch (e) { setErr(e instanceof ApiError ? e.message : "No se pudo cerrar el debate."); } finally { setClosing(false); }
  };
  return (
    <div className="ui mx-auto max-w-4xl text-left">
      <p className="text-sm"><Link className="underline" href="/debate">← ChatDe</Link></p>
      <h1 className="mt-2 text-3xl font-bold" style={{ fontFamily: "var(--font-serif)" }}>{d.topic}</h1>
      <ul className="mt-4 grid gap-2 sm:grid-cols-2" data-testid="members">{d.members.map((m) => (
        <li key={m.code} className="border-l-4 pl-3 text-sm" style={{ borderColor: color(m.code) }}><strong>{m.name}</strong> <span className="muted">· {m.role}</span>
          {m.stance && <span className="block">{m.stance}</span>}</li>))}</ul>
      <p className="muted mt-3 text-sm">{d.facts ? `Disponen de ${d.facts} hechos comprobados` : "No hay hechos comprobados sobre este tema: es un debate de ideas"}
        {d.run && <> de <Link className="underline" href={`/ejecuciones/${d.run.id}`}>tu investigación</Link></>}. Lo que no lleva fuente es opinión del agente.</p>
      <ol className="mt-6 space-y-4" aria-live="polite" data-testid="debate-log">{d.messages.map((m) => (
        <li key={m.id} data-testid={`msg-${m.kind}`} className={`card p-4 ${m.kind === "user" ? "ml-8 sm:ml-24" : ""}`} style={m.kind === "user" ? { background: "var(--accent-soft)" } : { borderLeft: `4px solid ${color(m.author)}` }}>
          <p className="text-sm font-semibold">{m.name}{m.kind === "closing" && " cierra el debate"}</p>
          <p className="mt-1 whitespace-pre-line text-base">{m.body}</p>
          {m.facts.length > 0 ? <details className="mt-2 text-sm"><summary className="muted cursor-pointer">En qué se apoya ({m.facts.length})</summary>
            <ul className="mt-1 space-y-2">{m.facts.map((f, i) => <li key={i}>{f.statement}{f.quote && <span className="muted"> «{f.quote}»{f.source ? `, ${f.source}` : ""}</span>}</li>)}</ul></details>
            : m.kind === "turn" && <p className="muted mt-2 text-xs">Opinión, sin fuente</p>}
        </li>))}</ol>
      {talking && <p className="muted mt-4 animate-pulse text-sm" role="status">{closing ? "Preparando el cierre…" : "Pensando la respuesta…"}</p>}
      {err && <p role="alert" className="mt-4 text-sm text-rose-700 dark:text-rose-400">{err}</p>}
      <div ref={end} className="scroll-mb-56" />
      <form className="card sticky bottom-3 mt-6 space-y-3 p-3" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <label className="sr-only" htmlFor="say">Tu intervención</label>
        <textarea id="say" data-testid="debate-say" className="input min-h-16" maxLength={2000} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={`Interviene. Para preguntar a alguien, di su nombre: ${d.members[0]?.name ?? ""}…`} />
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-primary" data-testid="debate-send" disabled={!text.trim() || closing}>Intervenir</button>
          {left > 0 ? <button type="button" className="btn" onClick={() => { stop.current = true; setLeft(1); }}>Parar tras este turno</button>
            : d.status === "open" && d.turns_left > 0 && <button type="button" className="btn" data-testid="debate-more" disabled={closing} onClick={() => round(d.members.length)}>{spoken ? "Otra ronda" : "Que empiecen"}</button>}
          {d.status === "open" && spoken >= 2 && <button type="button" className="btn" data-testid="debate-close" disabled={closing} onClick={close}>Cerrar con conclusiones</button>}
        </div>
      </form>
    </div>);
}
