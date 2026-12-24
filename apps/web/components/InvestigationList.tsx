"use client";
// Historial de investigaciones: se guarda en el servidor, así que sobrevive a cambiar de pantalla, cerrar o reiniciar.
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, formatDate } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const STATE_LABEL: Record<string, string> = {
  READY: "Lista", PUBLISHED: "Publicada", FAILED: "No completada", CANCELLED: "Cancelada", PARTIAL: "Sin evidencia",
  PAUSED: "En pausa", AWAITING_APPROVAL: "Esperando aprobación", BUDGET_EXHAUSTED: "Detenida",
};

interface Inv {
  id: string; prompt: string; created_at: string; run_id: string; state: string; search_mode?: string; result: { experience_id?: string } | null;
  claims: number | null; works: number | null; model: string | null; datum: string | null; measures: string | null; exact: boolean | null; match: string | null;
}

export function InvestigationList({ limit, query = "" }: { limit?: number; query?: string }) {
  const { session } = useAuth();
  const token = session?.token;
  const [list, setList] = useState<Inv[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const running = !!list?.some((i) => !STATE_LABEL[i.state]);
  useEffect(() => {
    if (!token) return;
    let stale = false;      // una respuesta lenta no puede pisar la de una búsqueda posterior
    const load = () => api<Inv[]>(`/v1/investigations?q=${encodeURIComponent(query)}`, { token })
      .then((l) => { if (!stale) { setList(l); setErr(null); } }).catch((e) => { if (!stale) setErr((e as Error).message); });
    void load();
    if (!running) return () => { stale = true; };
    const t = setInterval(load, 5000);
    return () => { stale = true; clearInterval(t); };
  }, [token, running, query]);
  if (err && !list) return <p role="alert" className="ui text-sm text-rose-700 dark:text-rose-400">{err}</p>;
  if (!list) return <p className="ui muted">Cargando…</p>;
  if (!list.length && query) return <p className="ui muted">Nada en tu memoria contiene «{query}».</p>;
  if (!list.length) return <p className="ui muted">Todavía no has hecho ninguna. <Link className="underline" href="/investigar">Empieza la primera</Link>.</p>;
  return (
    <div className="ui space-y-3 text-left">
      {!limit && <p className="muted text-sm" data-testid="memory-count">{list.length} {query ? (list.length === 1 ? "encontrada" : "encontradas") : (list.length === 1 ? "guardada" : "guardadas")}</p>}
      {list.slice(0, limit).map((i) => (
        <Link key={i.id} href={`/ejecuciones/${i.run_id}`} className="card block p-4 text-sm hover:ring-2 hover:ring-amber-500" data-testid="investigation">
          <span className="flex flex-wrap items-center gap-2 text-xs">
            <span className={`chip ${STATE_LABEL[i.state] ? "bg-stone-100 dark:bg-stone-800" : "bg-amber-100 dark:bg-amber-950"}`}>{STATE_LABEL[i.state] ?? "Investigando…"}</span>
            <span className="chip bg-stone-100 dark:bg-stone-800">{i.search_mode === "deep" ? "Profunda" : "Rápida"}</span>
            <span className="muted">{formatDate(i.created_at)}</span>
          </span>
          <span className="mt-2 line-clamp-3 block text-base font-semibold">{i.prompt}</span>
          {i.datum && <span className="mt-1 block">{i.exact === false ? "Lo más cercano que mide la ciencia" : "Dato"}: <strong>{i.datum}</strong>{i.measures ? ` · ${i.measures}` : ""}</span>}
          {i.match && <span className="mt-1 block border-l-2 pl-2 italic" data-testid="match">{i.match}</span>}
          {i.claims !== null && <span className="muted mt-1 block">{i.claims} hechos con cita{i.works !== null && ` · ${i.works} obras incorporadas`}{i.model && ` · leído por ${i.model}`}</span>}
        </Link>))}
      {limit && list.length > limit && <p className="text-center"><Link className="underline" href="/investigaciones">Ver las {list.length}</Link></p>}
    </div>
  );
}
