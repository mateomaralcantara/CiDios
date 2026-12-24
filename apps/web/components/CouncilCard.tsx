// La mesa de especialistas: qué aporta cada disciplina, en qué coinciden, en qué chocan y qué se les objeta.
import Link from "next/link";
import type { CouncilPoint, KnowledgePacket } from "@/lib/types";

export function Sources({ point, packet }: { point: CouncilPoint; packet: KnowledgePacket }) {
  const cited = packet.claims.filter((c) => point.claim_ids.includes(c.id));
  if (!cited.length) return null;
  return (
    <details className="ui mt-1 text-xs">
      <summary className="muted cursor-pointer">En qué se apoya ({cited.length})</summary>
      <ul className="mt-1 space-y-1 pl-3">{cited.map((c) => {
        const e = c.evidence.find((x) => x.stance === "supports") ?? c.evidence[0];
        return <li key={c.id}>{c.statement}{e && <span className="muted"> — «{e.fragment.length > 200 ? `${e.fragment.slice(0, 200)}…` : e.fragment}»{e.citation_key ? ` [${e.citation_key}]` : ""}</span>}</li>;
      })}</ul>
    </details>);
}

function Points({ title, items, packet, id }: { title: string; items: CouncilPoint[]; packet: KnowledgePacket; id: string }) {
  if (!items.length) return null;
  return (
    <div className="mt-6" data-testid={id}>
      <h3 className="text-lg font-semibold">{title}</h3>
      <ul className="mt-2 space-y-3">{items.map((p, i) => (
        <li key={i}>{p.kind && <span className="chip ui mr-2 bg-stone-100 dark:bg-stone-800">{p.kind}</span>}{p.text}<Sources point={p} packet={packet} /></li>))}</ul>
    </div>);
}

export function CouncilCard({ packet }: { packet: KnowledgePacket }) {
  const c = packet.council;
  if (!c || (c.members.length < 2 && !c.balance.notes?.length)) return null;
  const spoke = c.views.length > 0 || !!c.conclusion;
  if (c.members.length < 2) {
    return (
      <details className="card ui mx-auto mt-6 max-w-4xl p-4 text-left text-sm" data-testid="council-balance">
        <summary className="cursor-pointer font-semibold">Revisión de equilibrio: {c.balance.notes!.length === 1 ? "1 aviso" : `${c.balance.notes!.length} avisos`}</summary>
        <ul className="mt-2 list-disc pl-5">{c.balance.notes!.map((n) => <li key={n}>{n}</li>)}</ul>
      </details>);
  }
  return (
    <section className="card mx-auto mt-8 max-w-4xl p-6 text-left" data-testid="council">
      <p className="ui accent text-center text-sm font-semibold uppercase tracking-[0.14em]">El Consejo</p>
      <p className="ui muted mt-1 text-center text-sm">{c.members.length} especialistas leyeron las fuentes por separado. <Link className="underline" href="/agentes">Conócelos</Link></p>
      {c.conclusion && <div className="mt-4 text-lg" data-testid="council-conclusion"><p>{c.conclusion.text}</p><Sources point={c.conclusion} packet={packet} /></div>}
      {!spoke && <p className="ui mt-3 text-center text-sm">Esta vez no hubo deliberación: falló el modelo o se agotó el presupuesto. Los hechos de cada especialista sí están abajo.</p>}
      <ul className="mt-6 grid gap-4 md:grid-cols-2">{c.members.map((m) => {
        const view = c.views.find((v) => v.author === m.code);
        return (
          <li key={m.code} className="border-l-2 pl-4" style={{ borderColor: "var(--accent)" }} data-testid="council-member">
            <p className="font-semibold">{m.name}</p>
            <p className="ui muted text-xs">{m.role} · {m.claims === 1 ? "1 hecho" : `${m.claims} hechos`}</p>
            {view ? <><p className="mt-1">{view.text}</p><Sources point={view} packet={packet} /></>
              : <p className="muted mt-1 text-sm">{m.claims ? "Sus hechos están en el resultado, sin comentario propio." : m.found ? "Lo que halló coincidía con lo de otro especialista." : "No encontró nada que pudiera citar."}</p>}
          </li>);
      })}</ul>
      <Points id="council-agreements" title="En qué coinciden" items={c.agreements} packet={packet} />
      <Points id="council-tensions" title="En qué chocan" items={c.tensions} packet={packet} />
      <Points id="council-objections" title="Qué se les puede objetar" items={c.objections} packet={packet} />
      <Points id="council-defenses" title="La postura menos atendida, bien defendida" items={c.defenses ?? []} packet={packet} />
      {!!c.balance.notes?.length && <div className="mt-6"><h3 className="text-lg font-semibold">Equilibrio de las fuentes</h3>
        <ul className="ui mt-2 list-disc pl-5 text-sm">{c.balance.notes.map((n) => <li key={n}>{n}</li>)}</ul></div>}
      {spoke && <p className="ui muted mt-6 text-xs">Análisis hecho por IA ({c.model ?? "modelo no indicado"}) solo sobre los hechos citados. Es una lectura de las fuentes, no una fuente.
        {c.members.some((m) => ["psychologist", "psychiatrist", "physician", "neuro_psychologist"].includes(m.code)) && " No es un diagnóstico ni un consejo clínico."}</p>}
    </section>);
}
