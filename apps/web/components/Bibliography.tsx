import { TIER_STYLE, type BibEntry, type KnowledgePacket } from "@/lib/types";


// Lo que hicieron los agentes que trabajan entre bastidores
function Behind({ packet }: { packet: KnowledgePacket }) {
  const o = packet.dimensions?.operations;
  if (!o) return null;
  const down = o.bridge?.checked?.filter((c) => !c.ok).map((c) => c.library) ?? [], up = o.bridge?.checked?.filter((c) => c.ok).map((c) => c.library) ?? [];
  const lines = [
    o.bridge?.checked && `Bibliotecas que respondieron: ${up.join(", ") || "ninguna"}.${down.length ? ` No respondieron: ${down.join(", ")}.` : ""}`,
    o.extract_recovery?.recovered?.length ? `Lecturas que fallaron y se repitieron con éxito: ${o.extract_recovery.recovered.length}.` : null,
    o.identifiers?.same_work?.length ? `Referencias que son la misma obra: ${o.identifiers.same_work.map((g) => g.map((k) => `[${k}]`).join(" y ")).join("; ")}. Cuentan como una sola fuente.` : null,
    o.licenses?.works_by_license && `Licencias: ${Object.entries(o.licenses.works_by_license).map(([k, n]) => `${k} (${n})`).join(", ")}.`,
  ].filter(Boolean);
  return lines.length ? <ul className="ui muted mt-3 list-disc pl-5 text-left text-xs" data-testid="behind">{lines.map((l) => <li key={l as string}>{l}</li>)}</ul> : null;
}

export function Bibliography({ packet }: { packet: KnowledgePacket }) {
  const bib = packet.bibliography ?? [];
  if (!bib.length) return null;
  const m = packet.bibliography_metrics ?? {};
  const d = packet.dimensions ?? {};
  return (
    <section className="card mx-auto mt-10 max-w-4xl p-5" data-testid="bibliography">
      <h2 className="text-2xl font-semibold">Bibliografía y sustento</h2>
      <p className="ui muted mt-1 text-xs">
        {m.references} referencias · {m.claims_with_peer_reviewed_support_pct ?? 0} % de afirmaciones con respaldo revisado por pares ·
        {" "}{m.claims_with_expert_support_pct ?? 0} % con respaldo de expertos{m.evidence_excluded_retracted ? ` · ${m.evidence_excluded_retracted} citas de obras retractadas excluidas` : ""}
      </p>
      <div className="ui mt-3 grid gap-2 text-xs md:grid-cols-3">
        <div className="card p-2"><strong>1 · Textos publicados</strong><br />{d.published ? `${d.published.documents} obras (${d.published.sources.join(", ")})` : "no consultado"}</div>
        <div className="card p-2"><strong>2 · Expertos del área</strong><br />{d.experts ? (d.experts.experts.length ? d.experts.experts.map((x) => `${x.name} (h=${x.h_index})`).join(", ") : (d.experts.note ?? "ninguno identificado")) : "no consultado"}</div>
        <div className="card p-2"><strong>3 · HARNESS de bibliografía</strong><br />{m.doi_resolved ?? 0} DOI resueltos · {Object.entries(m.by_tier ?? {}).map(([k, v]) => `${v} ${k}`).join(" · ")}</div>
      </div>
      <Behind packet={packet} />
      <ol className="prose-left mt-4 space-y-2 text-sm">
        {bib.map((b: BibEntry) => (
          <li key={b.key} id={`ref-${b.key}`} className="flex gap-2">
            <span className="ui font-semibold">[{b.key}]</span>
            <span>{b.apa.replace(/\*/g, "")}{" "}
              <span className={`ui chip ${TIER_STYLE[b.tier] ?? ""}`}>{b.tier_label}</span>
              {b.identifier_check === "resolved" && <span className="ui chip ml-1 bg-stone-100 dark:bg-stone-800">DOI verificado</span>}
              {b.cited_by ? <span className="ui muted ml-1 text-xs">· citada {b.cited_by} veces</span> : null}
            </span>
          </li>))}
      </ol>
      {d.llm && <p className="ui muted mt-3 text-xs">Análisis asistido por {d.llm.model}: {d.llm.accepted} de {d.llm.proposed} afirmaciones propuestas superaron la verificación literal de citas.{d.llm.unanswered ? ` Sin respuesta en las fuentes: ${d.llm.unanswered}` : ""}</p>}
    </section>
  );
}

