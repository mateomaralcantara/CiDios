"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { InvestigationList } from "@/components/InvestigationList";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

// Solo rellenan el cuadro: nunca lanzan nada
const EXAMPLES = [
  "¿Cómo se ha respondido al problema del mal y del sufrimiento a lo largo de la historia?",
  "¿Qué relación han tenido la ciencia y la fe desde la Antigüedad hasta hoy?",
  "¿Cómo se transmitieron los textos bíblicos desde sus testimonios más antiguos?",
];

const DRAFT = "cdd.borrador";

interface Engine { enabled: boolean; model: string | null; reason: string | null }
type EngineId = "ollama" | "gemini";

export default function Investigar() {
  const { session, ready } = useAuth();
  const router = useRouter();
  const [prompt, setPrompt] = useState("");
  const [modality, setModality] = useState("");
  const [level, setLevel] = useState("general");
  const [mode, setMode] = useState<"quick" | "deep" | null>(null);
  const [engines, setEngines] = useState<Record<EngineId, Engine> | null>(null);
  const [chosen, setChosen] = useState<EngineId | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Lo escrito se conserva aunque se cambie de pantalla; se borra al lanzar la investigación
  const [restored, setRestored] = useState(false);
  useEffect(() => {
    try {
      const d = JSON.parse(sessionStorage.getItem(DRAFT) ?? "null");
      if (d) { setPrompt(d.prompt ?? ""); setMode(d.mode ?? null); setModality(d.modality ?? ""); setLevel(d.level ?? "general"); setChosen(d.chosen ?? null); }
    } catch { /* borrador ilegible: se ignora */ }
    setRestored(true);
  }, []);
  useEffect(() => {
    if (!restored || busy) return;
    try { sessionStorage.setItem(DRAFT, JSON.stringify({ prompt, mode, modality, level, chosen })); } catch { /* sin espacio */ }
  }, [restored, busy, prompt, mode, modality, level, chosen]);
  const loadEngines = useCallback(() => { if (session) api<Record<EngineId, Engine>>("/v1/engines", { token: session.token }).then(setEngines).catch(() => null); }, [session]);
  useEffect(() => { loadEngines(); }, [loadEngines]);
  const usable = (id: EngineId) => !!engines?.[id].model && !(id === "ollama" && mode === "deep");
  // La profunda solo funciona con Gemini; en la rápida se propone Ollama, que no cuesta
  const engine = chosen && usable(chosen) ? chosen : (["ollama", "gemini"] as const).find(usable) ?? null;
  if (ready && !session) return <p className="ui">Necesitas <Link className="underline" href="/entrar">entrar</Link> para investigar.</p>;
  return (
    <div>
      <h1 className="text-3xl font-bold">Nueva investigación</h1>
      <p className="muted mt-2 max-w-3xl">Haz una pregunta. Buscaremos en textos publicados y en la obra de los expertos del área, contrastaremos las posturas, comprobaremos cada cita palabra por palabra y lo convertiremos en una línea de tiempo que puedes explorar.</p>
      <form className="ui card mt-6 space-y-3 p-5" onSubmit={async (e) => {
        e.preventDefault(); setErr(null); setBusy(true);
        try {
          const prefs: Record<string, string> = { level };
          if (modality) prefs.modality = modality;
          if (engine && mode === "quick") prefs.engine = engine;
          if (mode === "deep") { prefs.search_mode = "deep"; if (!modality) prefs.modality = "timeline"; }
          const r = await api<{ run_id: string; reused: boolean }>("/v1/investigations", { token: session!.token, body: { prompt, preferences: prefs } });
          sessionStorage.removeItem(DRAFT);
          router.push(`/ejecuciones/${r.run_id}${r.reused ? "?reutilizada=1" : ""}`);
        } catch (er) { setErr((er as Error).message); setBusy(false); }
      }}>
        <label className="block text-sm font-semibold" htmlFor="prompt">Pregunta o encargo</label>
        <textarea id="prompt" data-testid="prompt" className="input min-h-40" value={prompt} onChange={(e) => setPrompt(e.target.value)} minLength={10} maxLength={4000} required
          placeholder="Escribe aquí lo que tú quieres investigar" />
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="muted">O parte de un ejemplo:</span>
          {EXAMPLES.map((x) => <button key={x} type="button" className="chip cursor-pointer bg-stone-100 text-left dark:bg-stone-800" onClick={() => setPrompt(x)}>{x}</button>)}
        </div>
        <fieldset className="grid gap-3 text-sm sm:grid-cols-2">
          <legend className="mb-2 font-semibold">Profundidad (elige una)</legend>
          {([["quick", "Rápida", "El dato exacto y unas pocas obras clave."],
            ["deep", "Profunda", "Divide la pregunta, busca en todo el catálogo, lee cientos de obras y compone una cronología extensa. Tarda varios minutos."]] as const).map(([v, t, desc]) => (
            <label key={v} className={`card cursor-pointer p-3 ${mode === v ? "ring-2 ring-amber-500" : ""}`}>
              <input type="radio" name="mode" value={v} required checked={mode === v} onChange={() => setMode(v)} data-testid={`mode-${v}`} className="mr-2" />
              <strong>{t}</strong><span className="muted mt-1 block text-xs">{desc}</span>
            </label>))}
        </fieldset>
        {engines && (
          <fieldset className="grid gap-3 text-sm sm:grid-cols-2" data-testid="engines">
            <legend className="mb-2 font-semibold">Motor de IA (quién lee las obras)</legend>
            {([["ollama", "Ollama", "En tu PC, sin coste. Si no lo consigue, no pasa a Gemini."],
              ["gemini", "Gemini", "En internet, más capaz. Tiene coste."]] as const).filter(([id]) => engines[id].enabled).map(([id, t, desc]) => (
              <label key={id} className={`card p-3 ${usable(id) ? "cursor-pointer" : "opacity-60"} ${engine === id ? "ring-2 ring-amber-500" : ""}`}>
                <input type="radio" name="engine" value={id} disabled={!usable(id)} checked={engine === id} onChange={() => setChosen(id)} data-testid={`engine-${id}`} className="mr-2" />
                <strong>{t}</strong>{engines[id].model && <span className="muted"> · {engines[id].model}</span>}
                <span className="muted mt-1 block text-xs">{engines[id].reason ?? (id === "ollama" && mode === "deep" ? "La investigación profunda solo funciona con Gemini." : desc)}</span>
              </label>))}
            {engines.ollama.enabled && !engines.ollama.model && <button type="button" className="text-left text-xs underline" onClick={loadEngines}>Volver a comprobar Ollama</button>}
          </fieldset>)}
        <div className="flex flex-wrap gap-3 text-sm">
          <label>Formato <select className="input mt-1 w-auto" value={modality} onChange={(e) => setModality(e.target.value)}>
            <option value="">{mode === "deep" ? "Línea de tiempo extensa" : "Detectar de la consulta"}</option><option value="article">Artículo enciclopédico</option>
            <option value="comparison_matrix">Matriz comparativa</option><option value="timeline">Línea de tiempo</option>
            <option value="gamified_timeline">Línea de tiempo gamificada</option></select></label>
          <label>Nivel <select className="input mt-1 w-auto" value={level} onChange={(e) => setLevel(e.target.value)}>
            <option value="general">General</option><option value="secundaria">Secundaria</option><option value="universitario">Universitario</option><option value="especialista">Especialista</option></select></label>
        </div>
        <p className="muted text-xs">Modalidades disponibles en esta versión: artículo, matriz comparativa, línea de tiempo y línea de tiempo gamificada. Las demás se planificarán cuando sus agentes estén operativos.</p>
        <button className="btn btn-primary" data-testid="launch" disabled={busy}>{busy ? "Lanzando…" : "Investigar"}</button>
        {err && <p role="alert" className="text-sm text-rose-700 dark:text-rose-400">{err}</p>}
      </form>
      <h2 className="mb-3 mt-10 text-2xl font-semibold">Mis investigaciones</h2>
      <InvestigationList limit={5} />
    </div>
  );
}
