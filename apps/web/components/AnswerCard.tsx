// Respuesta directa: el dato exacto según la ciencia, separado de lo que sostienen otras tradiciones.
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

export function AnswerCard({ packet }: { packet: KnowledgePacket }) {
  const a = packet.answer;
  if (!a) return null;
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
      <p className="mt-3 text-lg">{a.science.explanation}</p>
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
