"use client";
// El taller: relato, mapa, relaciones, juegos, fotografías y presentación narrada, siempre sobre los hechos comprobados del paquete.
import { useEffect, useMemo, useState } from "react";
import { Sources } from "@/components/CouncilCard";
import { SchematicMap } from "@/components/SchematicMap";
import type { KnowledgePacket, Studio } from "@/lib/types";

const LINE = { borderColor: "var(--line)" };

export function ReviewNote({ packet }: { packet: KnowledgePacket }) {
  const r = packet.studio?.review, l = packet.studio?.language ?? {};
  const [shown, setShown] = useState<"easy" | "english" | null>(null);
  if (!r && !l.easy && !l.english) return null;
  return (
    <section className="card mx-auto mt-6 max-w-4xl p-5 text-left" data-testid="review">
      {r && <>
        <p className="ui text-sm font-semibold">Revisión final: {r.verdict.charAt(0).toLowerCase() + r.verdict.slice(1)}</p>
        {r.headline && <div className="mt-2 text-xl font-semibold"><p data-testid="review-headline">{r.headline.text}</p><Sources point={r.headline} packet={packet} /></div>}
        {r.missing.length > 0 && <div className="ui mt-3 text-sm"><p className="font-semibold">Lo que falta</p>
          <ul className="mt-1 list-disc pl-5">{r.missing.map((m) => <li key={m}>{m}</li>)}</ul></div>}
      </>}
      {(l.easy || l.english) && <div className="ui mt-3 flex flex-wrap gap-2">
        {l.easy && <button className="btn" aria-expanded={shown === "easy"} onClick={() => setShown(shown === "easy" ? null : "easy")}>Lectura fácil</button>}
        {l.english && <button className="btn" aria-expanded={shown === "english"} onClick={() => setShown(shown === "english" ? null : "english")}>En inglés</button>}</div>}
      {shown && <p className="mt-3" lang={shown === "english" ? "en" : "es"} data-testid="language-version">{l[shown]}</p>}
    </section>);
}

function Presentation({ studio }: { studio: Studio }) {
  const scenes = studio.narration;
  const [at, setAt] = useState(0);
  const [playing, setPlaying] = useState(false);
  const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;
  useEffect(() => {
    if (!playing) return;
    let live = true;
    const next = () => { if (!live) return; if (at + 1 < scenes.length) setAt(at + 1); else setPlaying(false); };
    const u = new SpeechSynthesisUtterance(scenes[at]?.text ?? "");
    u.lang = "es-ES"; u.onend = next;
    u.onerror = () => { if (live) setPlaying(false); };
    window.speechSynthesis.speak(u);
    return () => { live = false; window.speechSynthesis.cancel(); };
  }, [playing, at, scenes]);
  const scene = scenes[at];
  if (!scene) return null;
  // La foto acompaña solo a las escenas que hablan de ese lugar
  const image = studio.images.find((i) => i.claim_ids.some((c) => scene.claim_ids.includes(c)));
  return (
    <div className="mt-8" data-testid="presentation">
      <h3 className="text-xl font-semibold">Presentación narrada</h3>
      <div className="mt-3 rounded-lg border p-5 text-center" style={LINE}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {image && <img src={image.url} alt={`${image.subject}: ${image.title}`} className="mx-auto mb-4 max-h-64 rounded" />}
        <p className="text-lg" aria-live="polite">{scene.text}</p>
        <p className="ui muted mt-3 text-xs">Escena {at + 1} de {scenes.length}</p>
        <div className="ui mt-3 flex flex-wrap justify-center gap-2">
          <button className="btn" disabled={at === 0} onClick={() => setAt(at - 1)}>Anterior</button>
          {canSpeak && <button className="btn btn-primary" onClick={() => setPlaying(!playing)}>{playing ? "Detener" : "Escuchar"}</button>}
          <button className="btn" disabled={at + 1 >= scenes.length} onClick={() => setAt(at + 1)} data-testid="scene-next">Siguiente</button>
        </div>
      </div>
      <p className="ui muted mt-2 text-xs">La voz es la de tu navegador y no cuesta nada.</p>
    </div>);
}

function Relations({ studio, packet }: { studio: Studio; packet: KnowledgePacket }) {
  const { nodes, edges } = studio;
  const [on, setOn] = useState<string | null>(null);
  const W = 760, H = 460;
  const pos = useMemo(() => new Map(nodes.map((n, i) => {
    const a = (i / nodes.length) * 2 * Math.PI - Math.PI / 2;
    return [n.id, { x: W / 2 + 175 * Math.cos(a), y: H / 2 + 180 * Math.sin(a), right: Math.cos(a) >= -0.01 }];
  })), [nodes]);
  const near = new Set(on ? edges.filter((e) => e.a === on || e.b === on).flatMap((e) => [e.a, e.b]) : nodes.map((n) => n.id));
  const facts = on ? packet.claims.filter((c) => nodes.find((n) => n.id === on)?.claim_ids.includes(c.id)) : [];
  return (
    <div className="mt-8" data-testid="relations">
      <h3 className="text-xl font-semibold">Quién aparece con quién</h3>
      <p className="ui muted text-sm">Una línea une dos nombres citados en el mismo hecho. No significa que uno sea causa del otro.</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="ui mt-2 hidden w-full sm:block" aria-hidden="true">
        {edges.map((e) => { const a = pos.get(e.a)!, b = pos.get(e.b)!; return (
          <line key={`${e.a}|${e.b}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="var(--accent)" strokeWidth={Math.min(1 + e.claim_ids.length, 5)}
            opacity={!on ? 0.4 : e.a === on || e.b === on ? 0.9 : 0.08} />); })}
        {nodes.map((n) => { const p = pos.get(n.id)!; return (
          <g key={n.id} opacity={near.has(n.id) || n.id === on ? 1 : 0.3} style={{ cursor: "pointer" }} onClick={() => setOn(on === n.id ? null : n.id)}>
            <circle cx={p.x} cy={p.y} r={5 + Math.min(n.claim_ids.length, 6)} fill={n.kind === "lugar" ? "var(--card, #fff)" : "var(--accent)"} stroke="var(--accent)" strokeWidth="2" />
            <text x={p.x + (p.right ? 14 : -14)} y={p.y + 5} textAnchor={p.right ? "start" : "end"} fontSize="14" fill="var(--fg)">{n.id.length > 20 ? `${n.id.slice(0, 19)}…` : n.id}</text>
          </g>); })}
      </svg>
      <div className="ui mt-3 flex flex-wrap gap-2" role="group" aria-label="Nombres">{nodes.map((n) => (
        <button key={n.id} className={`btn text-sm ${on === n.id ? "btn-primary" : ""}`} aria-pressed={on === n.id} onClick={() => setOn(on === n.id ? null : n.id)}>{n.id}</button>))}</div>
      {on && <div className="mt-3" data-testid="relation-facts">
        <p className="ui text-sm">Aparece junto a: {[...near].filter((x) => x !== on).join(", ")}</p>
        <ul className="mt-2 list-disc space-y-1 pl-5">{facts.map((c) => <li key={c.id}>{c.statement}</li>)}</ul></div>}
    </div>);
}

function Game({ game, packet }: { game: Studio["games"][number]; packet: KnowledgePacket }) {
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [checked, setChecked] = useState(false);
  const right = game.items.filter((x, i) => answers[i] === x.answer).length;
  return (
    <details className="mt-3 rounded-lg border p-4" style={LINE} data-testid={`game-${game.id}`}>
      <summary className="cursor-pointer text-lg font-semibold">{game.title}</summary>
      <p className="ui muted mt-1 text-sm">{game.instructions}</p>
      <ol className="mt-3 space-y-4">{game.items.map((x, i) => {
        const claim = packet.claims.find((c) => c.id === x.claim_id), ok = answers[i] === x.answer;
        return (
          <li key={i}><label className="block">{x.text}
            <select className="input ui mt-1 block w-full max-w-full text-sm" value={answers[i] ?? ""} onChange={(e) => { setAnswers({ ...answers, [i]: e.target.value }); setChecked(false); }}>
              <option value="">Elige…</option>{game.options.map((o) => <option key={o}>{o}</option>)}</select></label>
            {checked && <p className={`ui mt-1 text-sm ${ok ? "text-emerald-700 dark:text-emerald-400" : "text-rose-700 dark:text-rose-400"}`}>
              {ok ? "Correcto." : `Era: ${x.answer}.`} {game.id === "orden" && claim?.date?.label ? `Fecha: ${claim.date.label}.` : game.id === "tipo" && claim ? `Está clasificado como «${claim.category_label}».` : game.id === "obra" && claim ? claim.statement : ""}</p>}
          </li>);
      })}</ol>
      <button className="btn btn-primary ui mt-4" disabled={game.items.some((_, i) => !answers[i])} onClick={() => setChecked(true)}>Comprobar</button>
      {checked && <p role="status" className="ui mt-2 font-semibold" data-testid="game-result">{right} de {game.items.length} aciertos</p>}
    </details>);
}

export function StudioCard({ packet }: { packet: KnowledgePacket }) {
  const s = packet.studio;
  const [place, setPlace] = useState<string | null>(null);
  if (!s || !(s.story || s.atlas.length || s.nodes.length || s.games.length || s.narration.length)) return null;
  const lats = s.atlas.map((p) => p.lat), lons = s.atlas.map((p) => p.lon);
  const here = s.atlas.find((p) => p.name === place);
  return (
    <section className="card mx-auto mt-8 max-w-4xl p-6 text-left" data-testid="studio">
      <p className="ui accent text-center text-sm font-semibold uppercase tracking-[0.14em]">El taller</p>
      <p className="ui muted mt-1 text-center text-sm">Los mismos hechos comprobados, para leer, escuchar, mirar y jugar.</p>
      {s.story && <div className="mt-6" data-testid="story"><h3 className="text-2xl font-semibold">{s.story.title}</h3>
        {s.story.paragraphs.map((p, i) => <div key={i} className="mt-3 text-lg"><p>{p.text}</p><Sources point={p} packet={packet} /></div>)}
        <p className="ui muted mt-3 text-xs">Relato escrito por IA solo con los hechos citados.</p></div>}
      {s.narration.length > 0 && <Presentation studio={s} />}
      {s.atlas.length > 0 && <div className="mt-8" data-testid="atlas"><h3 className="text-xl font-semibold">Los lugares</h3>
        <div className="mt-3"><SchematicMap active={place && here ? new Set(here.claim_ids) : undefined} onSelect={(n) => setPlace(n === place ? null : n)}
          map={{ kind: "schematic", points: s.atlas, notice: "Mapa esquemático. Señala lugares que los hechos nombran, no siempre donde ocurrieron.",
            bounds: { min_lat: Math.min(...lats) - 3, max_lat: Math.max(...lats) + 3, min_lon: Math.min(...lons) - 4, max_lon: Math.max(...lons) + 8 } }} /></div>
        <div className="ui mt-3 flex flex-wrap gap-2" role="group" aria-label="Lugares">{s.atlas.map((p) => (
          <button key={p.name} className={`btn text-sm ${p.name === place ? "btn-primary" : ""}`} aria-pressed={p.name === place} onClick={() => setPlace(p.name === place ? null : p.name)}>{p.name} ({p.claim_ids.length})</button>))}</div>
        {here && <ul className="mt-3 list-disc space-y-1 pl-5">{packet.claims.filter((c) => here.claim_ids.includes(c.id)).map((c) => <li key={c.id}>{c.statement}</li>)}</ul>}</div>}
      {s.images.length > 0 && <div className="mt-8" data-testid="images"><h3 className="text-xl font-semibold">Fotografías de esos lugares</h3>
        <ul className="mt-3 grid gap-4 sm:grid-cols-2">{s.images.map((i) => (
          // eslint-disable-next-line @next/next/no-img-element
          <li key={i.url}><img src={i.url} alt={`${i.subject}: ${i.title}`} loading="lazy" className="h-56 w-full rounded object-cover" />
            <p className="ui muted mt-1 text-xs">{i.subject}. «<a className="underline" href={i.page_url} target="_blank" rel="noreferrer">{i.title}</a>», {i.author},{" "}
              {i.license_url ? <a className="underline" href={i.license_url} target="_blank" rel="noreferrer">{i.license}</a> : i.license}, Wikimedia Commons</p></li>))}</ul>
        <p className="ui muted mt-2 text-xs">Ambientan; no son prueba de ningún hecho.</p></div>}
      {s.nodes.length > 0 && <Relations studio={s} packet={packet} />}
      {s.games.length > 0 && <div className="mt-8"><h3 className="text-xl font-semibold">Para jugar</h3>{s.games.map((g) => <Game key={g.id} game={g} packet={packet} />)}</div>}
    </section>);
}
