import { formatYear } from "@/components/Chronosphere";
// Respuesta directa: el dato exacto según la ciencia, separado de lo que sostienen otras tradiciones.
import { asksForJourney, tooSmall } from "@/lib/question";
import type { AnswerPoint, KnowledgePacket } from "@/lib/types";

const CERTAINTY: Record<AnswerPoint["certainty"], string | null> = {
  high: "Certeza alta", medium: "Certeza media", low: "Discutido o preliminar", none: null,
};

function Refs({ point, packet }: { point: AnswerPoint; packet: KnowledgePacket }) {
  const keys = new Set(packet.claims.filter((c) => point.claim_ids.includes(c.id))
    .flatMap((c) => c.evidence.map((e) => e.citation_key)).filter((k): k is number => !!k));
  if (!keys.size) return null;
  const quotes = packet.claims.filter((c) => point.claim_ids.includes(c.id)).flatMap((c) => c.evidence.filter((e) => e.stance === "supports").slice(0, 1));
  const entries = (packet.bibliography ?? []).filter((b) => keys.has(b.key));
  return (<>
    {point.datum && quotes[0] && <blockquote className="mt-3 border-l-2 pl-4 text-left text-base italic" style={{ borderColor: "var(--line)" }} data-testid="answer-quote">
      «{quotes[0].fragment}» <span className="ui muted text-xs not-italic">[{quotes[0].citation_key}] cita literal</span></blockquote>}
    <details className="ui mt-3 text-sm">
      <summary className="muted cursor-pointer">Fuentes ({entries.length})</summary>
      <ul className="prose-left mt-2 space-y-1">{entries.map((b) => <li key={b.key}>[{b.key}] {b.apa.replace(/\*/g, "")}</li>)}</ul>
    </details>
  </>);
}

const FEW = 6;
const SHOWN = 12;

/** Quien pide un recorrido no busca una cifra: se le responde con los hechos, en orden. */
function Journey({ packet }: { packet: KnowledgePacket }) {
  const dated = packet.claims.filter((c) => c.date?.start != null).sort((x, y) => x.date!.start! - y.date!.start!);
  const undated = packet.claims.filter((c) => c.date?.start == null);
  const all = [...dated, ...undated];
  return (
    <section className="card mx-auto mt-8 max-w-4xl p-6" data-testid="journey">
      <p className="ui accent text-sm font-semibold uppercase tracking-[0.14em]">Respuesta</p>
      <p className="mt-2 text-xl font-semibold">{all.length === 1 ? "Un solo hecho con cita comprobada" : `${all.length} hechos con cita comprobada${dated.length > 1 ? ", en orden" : ""}`}</p>
      {all.length > 1 && dated.length < 2 && <p className="ui muted mt-1 text-sm" data-testid="journey-unordered">Las fuentes no dan fechas, así que no están en orden cronológico.</p>}
      {all.length < FEW && <p className="ui mt-3 rounded-lg bg-amber-100 p-3 text-sm text-amber-950 dark:bg-amber-950 dark:text-amber-100" data-testid="journey-few">
        Es muy poco para lo que pides. {packet.dimensions?.published?.mode === "deep" ? "Las obras encontradas no daban para más: prueba con otras palabras." : "Un recorrido largo necesita la investigación Profunda, que lee cientos de obras: pulsa «Investigar de nuevo esta pregunta» y elígela."}</p>}
      <ol className="mt-4 space-y-4 text-left">{all.slice(0, SHOWN).map((c) => {
        const e = c.evidence.find((x) => x.stance === "supports") ?? c.evidence[0];
        return (
          <li key={c.id} className="border-l-2 pl-4" style={{ borderColor: "var(--accent)" }}>
            {c.date?.start != null && <span className="ui accent block text-sm font-semibold">{c.date.label || formatYear(c.date.start)}</span>}
            <span className="text-lg">{c.statement}</span>
            {e && <span className="ui muted mt-1 block text-xs">{c.category_label} · «{e.fragment.length > 220 ? `${e.fragment.slice(0, 220)}…` : e.fragment}»{e.citation_key ? ` [${e.citation_key}]` : ""}</span>}
          </li>);
      })}</ol>
      {all.length > SHOWN && <p className="ui muted mt-4 text-sm">Y {all.length - SHOWN} más en la línea de tiempo.</p>}
    </section>);
}

function Weak({ packet }: { packet: KnowledgePacket }) {
  const model = packet.dimensions?.llm?.model ?? packet.answer?.model;
  if (!tooSmall(model)) return null;
  return (
    <p role="note" className="ui mx-auto mt-6 max-w-4xl rounded-lg bg-amber-100 p-3 text-sm text-amber-950 dark:bg-amber-950 dark:text-amber-100" data-testid="weak-model">
      <strong>Léelo con cautela.</strong> Las obras las leyó un modelo muy pequeño ({model}). Las citas entre comillas son auténticas, pero puede haberlas traducido o interpretado mal, incluso al revés.</p>);
}

export function AnswerCard({ packet }: { packet: KnowledgePacket }) {
  if (packet.dimensions?.question?.wide ?? asksForJourney(packet.question)) {
    const a = packet.answer, useful = !!a && (!!a.science.datum || a.others.length > 0);
    return <><Weak packet={packet} /><Journey packet={packet} />{useful && <DatumCard packet={packet} />}</>;
  }
  return <><Weak packet={packet} /><DatumCard packet={packet} /></>;
}

function DatumCard({ packet }: { packet: KnowledgePacket }) {
  const a = packet.answer;
  if (!a) return null;
  // Resultados antiguos podían quedarse en «…que documentan:» sin decir qué
  const cut = a.science.explanation.trimEnd().endsWith(":");
  const quotes = cut ? packet.claims.filter((c) => a.science.claim_ids.includes(c.id)).flatMap((c) => c.evidence.slice(0, 1)) : [];
  return (
    <section className="card mx-auto mt-8 max-w-4xl p-6" data-testid="answer">
      <p className="ui accent text-sm font-semibold uppercase tracking-[0.14em]">Qué dice la ciencia</p>
      {a.science.datum
        ? <>
          {!a.science.exact && <p className="mt-2" data-testid="answer-nearby"><strong className="text-xl">No hay un dato científico de lo que preguntas.</strong><br />Lo más cercano que mide la ciencia:</p>}
          <p className={`mt-2 font-bold ${a.science.exact ? "text-3xl" : "text-2xl"}`} data-testid="answer-datum">{a.science.datum}</p>
          {a.science.measures && <p className="muted" data-testid="answer-measures">{a.science.measures}</p>}
        </>
        : <p className="mt-2 text-xl font-semibold" data-testid="answer-no-datum">Sin dato exacto</p>}
      {CERTAINTY[a.science.certainty] && <p className="ui mt-2"><span className="chip bg-stone-100 dark:bg-stone-800">{CERTAINTY[a.science.certainty]}</span></p>}
      <p className="mt-3 text-lg">{a.science.explanation}{quotes.map((q) => ` «${q.fragment}»`)}</p>
      <Refs point={a.science} packet={packet} />
      {a.others.length > 0 && (
        <div className="mt-6 border-t pt-4" style={{ borderColor: "var(--line)" }}>
          <p className="ui muted text-sm font-semibold">Otras respuestas, que no son un resultado científico</p>
          {a.others.map((o) => (
            <div key={o.label} className="mt-4">
              <p className="font-semibold">{o.label}{o.datum && <>: {o.datum}</>}</p>
              <p>{o.explanation}</p>
              <Refs point={o} packet={packet} />
            </div>))}
        </div>)}
      <p className="ui muted mt-4 text-xs">{a.model ? `Redactada por IA (${a.model}) solo con afirmaciones citadas; cada cifra se comprobó en ellas.` : "Elegida automáticamente entre las afirmaciones citadas."}</p>
    </section>);
}
