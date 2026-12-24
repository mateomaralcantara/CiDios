"use client";
import { useEffect, useMemo, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { api } from "@/lib/api";

interface Skill { code: string; name: string; kind: string; rules: string[] }
interface Agent { code: string; number: number; tag: string; name: string; role: string; family: string; mission: string; working: boolean; uses_ai: boolean; specialist: boolean; rules: string[]; skills: Skill[] }

const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function Card({ a }: { a: Agent }) {
  return (
    <li className={`card p-5 text-left ${a.working ? "" : "opacity-70"}`} data-testid={`agent-${a.code}`}>
      <div className="flex items-center gap-3"><Avatar code={a.code} size={64} title={a.name} />
        <div><p className="text-2xl font-bold">{a.name}</p><p className="ui accent text-sm font-semibold">{a.role}</p>
          <p className="ui muted text-xs">ID {String(a.number).padStart(3, "0")} · Código {a.tag}</p></div></div>
      <p className="mt-2">{a.mission}</p>
      <details className="ui mt-3 text-sm">
        <summary className="cursor-pointer">{a.skills.length ? `Skills: ${a.skills.map((s) => s.name).join(", ")}` : "Reglas de trabajo"}</summary>
        {a.skills.map((s) => (
          <div key={s.code} className="mt-3"><p className="font-semibold">{s.name} <span className="muted font-normal">· {s.kind}</span></p>
            <ul className="mt-1 list-disc space-y-1 pl-5">{s.rules.map((r) => <li key={r}>{r}</li>)}</ul></div>))}
        {a.rules.length > 0 && <div className="mt-3"><p className="font-semibold">Obligaciones</p>
          <ul className="mt-1 list-disc space-y-1 pl-5">{a.rules.map((r) => <li key={r}>{r}</li>)}</ul></div>}
      </details>
    </li>);
}

export default function Agents() {
  const [agents, setAgents] = useState<Agent[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  useEffect(() => { api<{ agents: Agent[] }>("/v1/agents").then((d) => setAgents(d.agents)).catch((e) => setErr((e as Error).message)); }, []);
  const shown = useMemo(() => (agents ?? []).filter((a) => fold(`${a.tag} ${a.name} ${a.role} ${a.mission} ${a.skills.map((s) => s.name).join(" ")}`).includes(fold(q.trim()))), [agents, q]);
  const groups: [string, string, Agent[]][] = [
    ["Especialistas", "Leen las obras. Cada uno busca y juzga con el criterio de su disciplina.", shown.filter((a) => a.working && a.specialist)],
    ["Quienes contrastan", "Comprueban las citas, objetan, buscan contradicciones y reúnen las voces.", shown.filter((a) => a.working && a.family.startsWith("Contraste"))],
    ["Quienes hacen posible la investigación", "Entienden la pregunta, buscan las obras, cuidan el gasto y dan forma al resultado.", shown.filter((a) => a.working && !a.specialist && !a.family.startsWith("Contraste"))],
    ["Todavía no trabajan", "Están diseñados pero sin construir. Ninguna investigación los usa.", shown.filter((a) => !a.working)]];
  if (err) return <p role="alert" className="ui">{err}</p>;
  if (!agents) return <p className="ui muted">Cargando…</p>;
  return (
    <div>
      <h1 className="text-4xl font-bold">Los agentes</h1>
      <p className="muted mx-auto mt-2 max-w-2xl" data-testid="agents-summary">{agents.filter((a) => a.working).length} agentes trabajan ya, {agents.filter((a) => a.working && a.specialist).length} de ellos especialistas.
        En la investigación Profunda se reúnen 5 según tu pregunta; en la Rápida trabaja el que más sabe del tema. Son programas de IA, no personas: lo que afirman sale siempre de una obra citada.</p>
      <label className="ui mx-auto mt-5 block max-w-md text-sm">Buscar un agente
        <input className="input mt-1 w-full" value={q} onChange={(e) => setQ(e.target.value)} placeholder="psiquiatría, historia, Petra…" data-testid="agent-search" /></label>
      {groups.map(([title, intro, list]) => list.length > 0 && (
        <section key={title} className="mt-10"><h2 className="text-2xl font-semibold">{title} <span className="ui muted text-base">({list.length})</span></h2><p className="muted">{intro}</p>
          <ul className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-3">{list.map((a) => <Card key={a.code} a={a} />)}</ul></section>))}
      {!shown.length && <p className="muted mt-8">Ningún agente coincide con «{q}».</p>}
    </div>);
}
