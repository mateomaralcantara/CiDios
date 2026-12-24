"use client";
import Link from "next/link";
import { InvestigationList } from "@/components/InvestigationList";
import { useAuth } from "@/lib/auth";

export default function MisInvestigaciones() {
  const { session, ready } = useAuth();
  if (ready && !session) return <p className="ui">Necesitas <Link className="underline" href="/entrar">entrar</Link> para ver tus investigaciones.</p>;
  return (
    <div className="mx-auto max-w-4xl">
      <h1 className="text-3xl font-bold">Mis investigaciones</h1>
      <p className="muted mb-6 mt-2">Todas quedan guardadas aquí. Puedes cambiar de pantalla mientras una está en marcha: sigue sola.</p>
      <InvestigationList />
    </div>
  );
}
