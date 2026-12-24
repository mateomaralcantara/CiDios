"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { InvestigationList } from "@/components/InvestigationList";
import { useAuth } from "@/lib/auth";

export default function MisInvestigaciones() {
  const { session, ready } = useAuth();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setQuery(text.trim()), 300);
    return () => clearTimeout(t);
  }, [text]);
  if (ready && !session) return <p className="ui">Necesitas <Link className="underline" href="/entrar">entrar</Link> para ver tus investigaciones.</p>;
  return (
    <div className="mx-auto max-w-4xl">
      <h1 className="text-3xl font-bold">Mis investigaciones</h1>
      <p className="muted mb-6 mt-2">Tu memoria: aquí queda guardado todo lo que investigas. Cuando haces una pregunta nueva, el programa aprovecha los hechos que ya comprobó y tratan de lo mismo.</p>
      <input className="input ui mb-5" type="search" aria-label="Buscar en mi memoria" placeholder="Buscar en mi memoria: una palabra de la pregunta o de un hecho" data-testid="memory-search"
        value={text} onChange={(e) => setText(e.target.value)} />
      <InvestigationList query={query} />
    </div>
  );
}
