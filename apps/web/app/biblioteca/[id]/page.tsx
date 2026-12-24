"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, formatDate } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { STANCE_LABEL } from "@/lib/types";

interface DocView {
  document: { title: string; authors: string[]; institution: string | null; published_date: string | null; doc_kind: string; license_code: string; rights_statement: string;
    provenance: Record<string, string>; consulted_at: string | null; content_sha256: string; review_status: string; visibility: string; language: string };
  chunks: { id: string; ordinal: number; locator: string; content: string; injection_risk: boolean; injection_signals: string[] }[];
  references: { id: string; authors: string[]; title: string; container_title: string | null; publisher: string | null; year: number | null; identifiers: Record<string, string>; identifier_check: string }[];
  license: { name: string; allows_full_text: boolean };
  facts: { claim_id: string; statement: string; asserted_by: string; date_label: string | null; fragment: string; locator: string; stance: keyof typeof STANCE_LABEL }[];
  investigations: { run_id: string; prompt: string; created_at: string }[];
}

const KIND: Record<string, string> = { connector_record: "Obra académica", editorial_note: "Nota del proyecto", user_upload: "Documento aportado" };
const SOURCE: Record<string, string> = { openalex: "OpenAlex", crossref: "Crossref", europepmc: "Europe PMC", arxiv: "arXiv" };
const LANG: Record<string, string> = { es: "español", en: "inglés", de: "alemán", fr: "francés", pt: "portugués", it: "italiano" };

export default function DocPage() {
  const { id } = useParams<{ id: string }>();
  const { session, ready } = useAuth();
  const [d, setD] = useState<DocView | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (ready) api<DocView>(`/v1/library/documents/${id}`, { token: session?.token }).then(setD).catch((e) => setErr(e.message)); }, [id, ready, session]);
  if (err) return <p role="alert">{err}</p>;
  if (!d) return <p className="ui muted">Cargando…</p>;
  const doc = d.document, prov = doc.provenance ?? {};
  const url = prov.url?.startsWith("http") ? prov.url : prov.doi ? `https://doi.org/${prov.doi}` : null;
  const by = [doc.authors.join(", "), doc.institution, doc.published_date?.slice(0, 4)].filter(Boolean).join(" · ");
  return (
    <article>
      <h1 className="text-3xl font-bold">{doc.title}</h1>
      <p className="ui muted mt-2">{by}</p>
      <p className="ui muted mt-1 text-sm">{KIND[doc.doc_kind] ?? "Documento"}{LANG[doc.language] ? ` en ${LANG[doc.language]}` : ""}{prov.connector ? ` · encontrada en ${SOURCE[prov.connector] ?? prov.connector}` : ""} · consultada el {formatDate(doc.consulted_at)}</p>
      {url && <p className="mt-4"><a className="btn btn-primary ui" href={url} target="_blank" rel="noopener noreferrer">Ver la obra original ↗</a></p>}

      {d.investigations.length > 0 && (
        <section className="ui card prose-left mt-6 p-4 text-left text-sm" data-testid="doc-investigations">
          <h2 className="text-lg font-semibold">Investigaciones en las que aparece</h2>
          <ul className="mt-2 space-y-1">{d.investigations.map((i) => (
            <li key={i.run_id}><Link className="underline" href={`/ejecuciones/${i.run_id}`}>← {i.prompt.length > 140 ? `${i.prompt.slice(0, 140)}…` : i.prompt}</Link> <span className="muted">({formatDate(i.created_at)})</span></li>))}</ul>
        </section>)}

      <section className="mt-8" data-testid="doc-facts">
        <h2 className="text-2xl font-semibold">Qué aportó esta obra</h2>
        {d.facts.length === 0 && <p className="ui muted mt-2 text-sm">Se encontró y se guardó, pero ningún hecho de tus investigaciones se apoya en ella todavía.</p>}
        {d.facts.map((f) => (
          <div key={`${f.claim_id}-${f.fragment}`} className="card prose-left mt-3 p-4 text-left">
            <p>{f.date_label && <strong>{f.date_label}: </strong>}{f.statement}</p>
            <blockquote className="mt-2 border-l-2 pl-3 text-sm italic" style={{ borderColor: "var(--line)" }}>«{f.fragment}»</blockquote>
            <p className="ui muted mt-1 text-xs">{STANCE_LABEL[f.stance]} · {f.locator}{f.asserted_by ? ` · lo afirma: ${f.asserted_by}` : ""}</p>
          </div>))}
      </section>

      <section className="mt-8">
        <h2 className="text-2xl font-semibold">{d.license.allows_full_text ? "Texto" : "Extracto"}</h2>
        {!d.license.allows_full_text && <p className="ui muted mt-1 text-sm">Es una obra protegida: aquí solo se puede mostrar el principio de cada parte. El programa leyó lo que publica el catálogo, normalmente el resumen.</p>}
        <div className="mt-4 space-y-5">
          {d.chunks.map((c) => (
            <section key={c.id} id={c.id}>
              <h3 className="text-xl font-semibold">{c.locator}</h3>
              {c.injection_risk && <p className="ui chip mt-1 bg-rose-100 text-rose-900">Riesgo de inyección detectado: {c.injection_signals.join(", ")} — excluido como evidencia</p>}
              <p className="prose-left mx-auto mt-2 max-w-3xl whitespace-pre-line">{c.content}</p>
            </section>))}
        </div>
      </section>
      {d.references.length > 0 && (
        <section className="mt-8"><h2 className="mb-2 text-xl font-semibold">{doc.doc_kind === "editorial_note" ? "Fuentes que resume esta nota" : "Referencia"}</h2>
          <ul className="list-disc pl-6 text-sm">{d.references.map((r) => (
            <li key={r.id}>{r.authors.join(", ")}, <em>{r.title}</em>{r.container_title ? `, ${r.container_title}` : ""}{r.publisher ? `, ${r.publisher}` : ""}{r.year ? ` (${r.year})` : ""}
              {r.identifiers?.url && <> · <a className="underline" href={r.identifiers.url} target="_blank" rel="noopener noreferrer">{r.identifiers.url}</a></>}</li>))}</ul></section>
      )}
      <details className="ui card prose-left mt-8 p-4 text-left text-sm">
        <summary className="cursor-pointer">Datos técnicos y licencia</summary>
        <dl className="mt-3 space-y-1 break-words">
          <div><dt className="muted inline">Licencia: </dt><dd className="inline">{d.license.name}</dd></div>
          <div><dt className="muted inline">Derechos: </dt><dd className="inline">{doc.rights_statement}</dd></div>
          <div><dt className="muted inline">Revisión: </dt><dd className="inline">{doc.review_status} · {doc.visibility}</dd></div>
          <div><dt className="muted inline">Procedencia: </dt><dd className="inline break-all">{Object.entries(prov).map(([k, v]) => `${k}: ${v}`).join(" · ")}</dd></div>
          <div><dt className="muted inline">SHA-256: </dt><dd className="inline break-all font-mono text-xs">{doc.content_sha256}</dd></div>
        </dl>
      </details>
    </article>
  );
}
