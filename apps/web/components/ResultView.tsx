"use client";
// Arquitectura de la respuesta: primero un texto normal que contesta; después, la persona elige cómo seguir mirando.
import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { DatumCard, Journey, Weak } from "@/components/AnswerCard";
import { Bibliography } from "@/components/Bibliography";
import { Chronosphere } from "@/components/Chronosphere";
import { CouncilCard } from "@/components/CouncilCard";
import { Atlas, Game, People, Presentation, Relations, ReviewNote, StoryView } from "@/components/StudioCard";
import { asksForJourney } from "@/lib/question";
import type { KnowledgePacket } from "@/lib/types";

export type ViewId = "perspectivas" | "linea" | "mapa" | "biografias" | "bibliografia" | "relato" | "relaciones" | "juegos" | "hechos";

/** La respuesta en prosa. Los resultados anteriores, o los de un modelo local, no la traen: se compone con lo que sí tienen. */
export function plainAnswer(packet: KnowledgePacket): { paragraphs: string[]; claimIds: string[] } {
  const a = packet.answer, c = packet.council?.conclusion ?? packet.studio?.review?.headline;
  if (a?.text) return { paragraphs: a.text.split(/\n\s*\n/), claimIds: a.text_claim_ids ?? [] };
  if (c) return { paragraphs: [c.text], claimIds: c.claim_ids };
  if (!a) return { paragraphs: [], claimIds: [] };
  const end = (t: string) => (/[.!?…]$/.test(t.trim()) ? t.trim() : `${t.trim()}.`);
  const science = [a.science.datum && a.science.exact ? end(a.science.datum) : "", a.science.explanation].filter(Boolean).join(" ");
  return { paragraphs: [science, ...a.others.map((o) => `${o.label}: ${[o.datum && end(o.datum), o.explanation].filter(Boolean).join(" ")}`)].filter(Boolean),
    claimIds: [a.science, ...a.others].flatMap((p) => p.claim_ids) };
}

function PlainAnswer({ packet }: { packet: KnowledgePacket }) {
  const { paragraphs, claimIds } = plainAnswer(packet);
  const cited = packet.claims.filter((c) => claimIds.includes(c.id));
  return (
    <section className="card mx-auto mt-8 max-w-4xl p-6 text-left" data-testid="answer">
      <p className="ui accent text-sm font-semibold uppercase tracking-[0.14em]">Respuesta</p>
      {paragraphs.length ? paragraphs.map((p, i) => <p key={i} className="mt-3 text-lg">{p}</p>)
        : <p className="mt-3 text-lg">Las obras encontradas no permiten redactar una respuesta. Abajo están los hechos que sí se comprobaron.</p>}
      {cited.length > 0 && (
        <details className="ui mt-4 text-sm"><summary className="muted cursor-pointer">En qué se apoya ({cited.length})</summary>
          <ul className="mt-2 space-y-2">{cited.map((c) => {
            const e = c.evidence.find((x) => x.stance === "supports") ?? c.evidence[0];
            return <li key={c.id}>{c.statement}{e && <span className="muted"> «{e.fragment.length > 220 ? `${e.fragment.slice(0, 220)}…` : e.fragment}»{e.citation_key ? ` [${e.citation_key}]` : ""}</span>}</li>;
          })}</ul></details>)}
      {packet.answer?.text && packet.answer.model && <p className="ui muted mt-3 text-xs">Redactada por IA ({packet.answer.model}) solo con hechos citados; cada cifra se comprobó en ellos.</p>}
    </section>);
}

export function ResultView({ packet, titles, runId, timeline, facts, children }: {
  packet: KnowledgePacket; titles: Map<string, string>; runId?: string;
  /** Sustituyen el contenido de esas vistas (la experiencia completa tiene las suyas). */ timeline?: ReactNode; facts?: ReactNode; children?: ReactNode;
}) {
  const s = packet.studio, dated = packet.claims.filter((c) => c.date?.start != null).length;
  const views = ([
    ["perspectivas", "Perspectivas", "Ciencia, fe, filosofía y el Consejo", !!packet.answer || !!packet.council],
    ["linea", "Línea de tiempo", `${dated} ${dated === 1 ? "hecho" : "hechos"} con fecha`, dated > 0],
    ["mapa", "Mapa", `${s?.atlas.length ?? 0} ${s?.atlas.length === 1 ? "lugar" : "lugares"}`, !!s?.atlas.length],
    ["biografias", "Biografías", `${s?.people?.length ?? 0} ${s?.people?.length === 1 ? "persona" : "personas"}`, !!s?.people?.length],
    ["bibliografia", "Bibliografía", `${packet.bibliography?.length ?? 0} ${packet.bibliography?.length === 1 ? "obra" : "obras"}`, !!packet.bibliography?.length],
    ["relato", "Relato y presentación", "Para leer o escuchar", !!s?.story || !!s?.narration.length],
    ["relaciones", "Relaciones", "Quién aparece con quién", !!s?.nodes.length],
    ["juegos", "Juegos", "Para aprender jugando", !!s?.games.length],
    ["hechos", "Todos los hechos", `${packet.claims.length} con cita`, packet.claims.length > 0],
  ] as [ViewId, string, string, boolean][]).filter(([, , , on]) => on);
  const [view, setView] = useState<ViewId | null>(null);
  const panel = useRef<HTMLDivElement>(null);
  // La vista queda en la dirección: se puede compartir y «atrás» no la pierde
  useEffect(() => { const v = window.location.hash.slice(1) as ViewId; if (views.some(([id]) => id === v)) setView(v); /* solo al abrir */ }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const choose = (id: ViewId) => {
    const next = view === id ? null : id;
    setView(next);
    window.history.replaceState(window.history.state, "", next ? `#${next}` : window.location.pathname + window.location.search);
    if (next) requestAnimationFrame(() => panel.current?.focus({ preventScroll: true }));
  };
  const wide = packet.dimensions?.question?.wide ?? asksForJourney(packet.question);
  const title = views.find(([id]) => id === view)?.[1];
  return (
    <div>
      <Weak packet={packet} />
      <PlainAnswer packet={packet} />
      <ReviewNote packet={packet} />
      <section className="ui mx-auto mt-8 max-w-5xl" aria-label="Elige cómo verlo">
        <h2 className="text-2xl font-semibold">¿Cómo quieres seguir?</h2>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {views.map(([id, label, hint]) => (
            <button key={id} type="button" data-testid={`view-${id}`} aria-pressed={view === id} onClick={() => choose(id)}
              className={`card p-3 text-center transition ${view === id ? "ring-2 ring-amber-500" : ""}`}>
              <span className="block font-semibold">{label}</span><span className="muted block text-xs">{hint}</span></button>))}
          <Link className="card p-3 text-center" data-testid="view-debate" href={`/debate?tema=${encodeURIComponent(packet.question.slice(0, 400))}${runId ? `&investigacion=${runId}` : ""}`}>
            <span className="accent block font-semibold">Debatirlo en ChatDe</span><span className="muted block text-xs">Los agentes discuten</span></Link>
        </div>
      </section>
      <div ref={panel} tabIndex={-1} className="outline-none" aria-label={title} data-testid="view-panel">
        {view === "perspectivas" && <><DatumCard packet={packet} /><CouncilCard packet={packet} /></>}
        {view === "linea" && (timeline ?? <div className="mt-8"><Chronosphere packet={packet} titles={titles} /></div>)}
        {view === "bibliografia" && <Bibliography packet={packet} />}
        {view === "hechos" && <div className="mt-8">{children}{facts ?? <Journey packet={packet} all={!wide} />}
          {packet.uncertainties.length > 0 && <div className="card prose-left mx-auto mt-8 max-w-3xl p-5"><h3 className="text-lg">Lo que todavía no sabemos</h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{packet.uncertainties.map((u) => <li key={u}>{u}</li>)}</ul></div>}</div>}
        {s && view && ["mapa", "biografias", "relato", "relaciones", "juegos"].includes(view) && (
          <section className="card mx-auto mt-8 max-w-4xl p-6 text-left">
            <h2 className="mb-4 text-2xl font-semibold">{title}</h2>
            {view === "mapa" && <Atlas studio={s} packet={packet} />}
            {view === "biografias" && <People people={s.people ?? []} packet={packet} />}
            {view === "relato" && <div className="space-y-8">{s.story && <StoryView story={s.story} packet={packet} />}{s.narration.length > 0 && <Presentation studio={s} />}</div>}
            {view === "relaciones" && <Relations studio={s} packet={packet} />}
            {view === "juegos" && s.games.map((g) => <Game key={g.id} game={g} packet={packet} />)}
          </section>)}
      </div>
    </div>);
}
