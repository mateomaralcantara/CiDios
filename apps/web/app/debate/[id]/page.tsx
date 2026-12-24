"use client";
// Sala de debate. La persona modera: invita, pregunta y da la palabra. Cada turno es una llamada y nadie habla sin él.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Avatar, colorOf } from "@/components/Avatar";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { chime } from "@/lib/chime";
import { type Debate, type DebateMessage, type Debater, type Member, MINUTES, MODE_KEY, type Mode, STUDENT, WORDS, agentId, clock, minutesLabel, savedMode } from "@/lib/debate";
import { commandFor, useDictation, useVoice } from "@/lib/voice";

const SOUND_KEY = "cdd-campanita";
const ORDINAL = ["Primera", "Segunda", "Tercera", "Cuarta", "Quinta", "Sexta", "Séptima", "Octava"];
const hands = (d: Debate) => d.members.flatMap((m) => (m.hand?.kind === "cited" ? [`${m.code}:${m.hand.by.join(",")}`] : []));

export default function Room() {
  const { id } = useParams<{ id: string }>();
  const { session, ready } = useAuth();
  const token = session?.token;
  const [d, setD] = useState<Debate | null>(null);
  const [text, setText] = useState("");
  const [to, setTo] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [talking, setTalking] = useState<string | null>(null);      // a quién se le ha dado la palabra
  const [sound, setSound] = useState(true);
  const dictation = useDictation((said) => setText((t) => `${t}${t && !t.endsWith(" ") ? " " : ""}${said}`.slice(0, 2000)));
  const voice = useVoice();
  const [mode, setMode] = useState<Mode>("text");
  const [words, setWords] = useState(0);                              // 0: 500 la primera vez y 300 en las réplicas
  const [minutes, setMinutes] = useState(2);
  const [own, setOwn] = useState<Record<string, number>>({});           // minutos propios de quien los tenga distintos
  const auto = useRef(false);                                       // al callar tú, lo dicho se envía solo
  const submit = useRef<() => void>(() => undefined);
  useEffect(() => { setMode(savedMode()); }, []);
  useEffect(() => { if (!dictation.on && auto.current) { auto.current = false; submit.current(); } }, [dictation.on]);
  const [people, setPeople] = useState<Debater[] | null>(null);       // la lista para invitar, si está abierta
  const heard = useRef<Set<string> | null>(null);
  const soundOn = useRef(true);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { const on = window.localStorage.getItem(SOUND_KEY) !== "no"; setSound(on); soundOn.current = on; }, []);

  /** Toda novedad pasa por aquí: si alguien levanta la mano porque le han citado, suena la campanita. */
  const update = useCallback((next: Debate) => {
    const now = hands(next);
    if (heard.current && soundOn.current && now.some((h) => !heard.current!.has(h))) chime();
    heard.current = new Set(now);
    setD(next);
  }, []);
  useEffect(() => { if (token) api<Debate>(`/v1/debates/${id}`, { token }).then(update).catch((e) => setErr(e.message)); }, [id, token, update]);
  // La cabecera del sitio es fija y cambia de alto: la mesa se queda justo debajo
  const [top, setTop] = useState(12);
  useEffect(() => {
    const header = document.querySelector("header");
    if (!header) return;
    const watch = new ResizeObserver(() => setTop(header.offsetHeight + 12));
    watch.observe(header);
    return () => watch.disconnect();
  }, []);
  const count = d?.messages.length ?? 0;
  useEffect(() => { if (count > 0 || talking) end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [count, talking]);

  if (ready && !session) return <p className="ui">Necesitas <Link className="underline" href="/entrar">entrar</Link>.</p>;
  if (!d) return <p className="ui muted">{err ?? "Cargando…"}</p>;

  const act = async (who: string, job: () => Promise<Debate>, then?: (next: Debate) => void) => {
    setErr(null); setTalking(who); voice.stop();
    try { const next = await job(); update(next); then?.(next); } catch (e) { setErr(e instanceof ApiError ? e.message : "No se pudo completar."); } finally { setTalking(null); }
  };
  const minutesOf = (code: string) => own[code] ?? minutes;
  const give = (code: string) => {
    const limit = mode === "voice" ? { minutes: minutesOf(code) } : words ? { words } : {};
    return act(code, () => api<Debate>(`/v1/debates/${id}/turn`, { token, body: { speaker: code, ...limit } }), (next) => {
      const last = next.messages.at(-1);
      if (limit.minutes && last?.kind === "turn") voice.play(last.id, last.author, last.body, limit.minutes * 60);
    });
  };
  const close = () => act("council_chair", () => api<Debate>(`/v1/debates/${id}/close`, { token, method: "POST" }));
  const send = async () => {
    const body = text.trim();
    if (!body) return;
    auto.current = false; dictation.stop();
    setErr(null); setText("");
    try { update(await api<Debate>(`/v1/debates/${id}/messages`, { token, body: { text: body, to } })); setTo([]); } catch (e) { setText(body); setErr((e as Error).message); }
  };
  const reseat = async (seats: string[]) => {
    setErr(null);
    try { update(await api<Debate>(`/v1/debates/${id}/seats`, { token, method: "PUT", body: { seats } })); setPeople(null); } catch (e) { setErr((e as Error).message); }
  };
  const invite = () => (people ? setPeople(null) : void api<Debater[]>("/v1/debates/participants", { token }).then(setPeople).catch((e) => setErr(e.message)));
  const toggleSound = () => { const on = !sound; setSound(on); soundOn.current = on; window.localStorage.setItem(SOUND_KEY, on ? "si" : "no"); if (on) chime(); };

  const open = d.status === "open";
  const asked = open ? commandFor(text, d.members) : null;          // «palabra para Emaús», dicho o escrito
  submit.current = () => { if (asked && !talking) { setText(""); void give(asked.code); } else void send(); };
  const listen = (m: DebateMessage) => { auto.current = false; dictation.stop(); if (voice.playing === m.id) voice.stop(); else voice.play(m.id, m.author, m.body); };
  const choose = (next: Mode) => { auto.current = false; dictation.stop(); voice.stop(); setMode(next); window.localStorage.setItem(MODE_KEY, next); };
  const mic = () => { voice.stop(); auto.current = mode === "voice"; dictation.toggle(); };
  const heardNow = d.messages.find((m) => m.id === voice.playing);
  const spoken = d.messages.filter((m) => m.kind === "turn").length;
  const seated = d.members.map((m) => m.code);
  const nth = new Map<number, number>();
  const seen: Record<string, number> = {};
  d.messages.forEach((m) => { if (m.kind === "turn") { const n = (seen[m.author] ?? 0) + 1; seen[m.author] = n; nth.set(m.id, n); } });

  return (
    <div className="ui text-left">
      <p className="text-sm"><Link className="underline" href="/debate">← ChatDe</Link></p>
      <header className="card mt-2 overflow-hidden p-5" style={{ background: "linear-gradient(120deg, var(--card), var(--accent-soft))" }}>
        <h1 className="text-3xl font-bold" style={{ fontFamily: "var(--font-serif)" }}>{d.topic}</h1>
        <div className="mt-3 flex flex-wrap items-center gap-3" style={{ justifyContent: "flex-start" }}>
          <Avatar code="user" size={44} title={d.moderator} /><p className="text-sm"><strong>{d.moderator}</strong> <span className="muted">· {STUDENT}</span> · modera</p>
          <span className="flex -space-x-2" aria-hidden>{d.members.map((m) => <Avatar key={m.code} code={m.code} size={36} badge={false} />)}</span>
        </div>
        <p className="muted mt-2 text-sm">{d.facts ? `Disponen de ${d.facts} hechos comprobados` : "No hay hechos comprobados sobre este tema: es un debate de ideas"}
          {d.run && <> de <Link className="underline" href={`/ejecuciones/${d.run.id}`}>tu investigación</Link></>}. Lo que no lleva fuente es opinión del agente.</p>
      </header>

      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[19rem_1fr]">
        <aside className="card p-3 lg:sticky lg:overflow-y-auto" style={{ top, maxHeight: `calc(100vh - ${top + 12}px)` }} aria-label="La mesa">
          <div className="flex items-center justify-between gap-2"><h2 className="text-lg font-semibold">La mesa</h2>
            <button type="button" className="chip cursor-pointer bg-stone-100 dark:bg-stone-800" aria-pressed={sound} onClick={toggleSound}>{sound ? "🔔 Con sonido" : "🔕 En silencio"}</button></div>
          <ul className="mt-2 space-y-2" data-testid="members">{d.members.map((m: Member) => (
            <li key={m.code} data-testid={`member-${m.code}`} className={`rounded-xl border p-2.5 transition ${talking === m.code ? "ring-2 ring-amber-500" : ""}`} style={{ borderColor: "var(--line)" }}>
              <div className="flex items-center gap-2.5">
                <span className="relative"><Avatar code={m.code} size={52} title={m.name} className={talking === m.code ? "animate-pulse" : ""} />
                  {m.hand && open && <span className={`absolute -right-1 -top-1 text-lg ${m.hand.kind === "cited" ? "animate-bounce" : ""}`} aria-hidden>{m.hand.kind === "cited" ? "🔔" : "✋"}</span>}</span>
                <span className="min-w-0 flex-1 text-sm"><strong className="block">{m.name}</strong><span className="muted block leading-snug">{m.role}</span><span className="muted block text-xs" data-testid={`tag-${m.code}`}>ID {agentId(m.id)} · {m.tag}</span></span>
                {d.members.length > 2 && <button type="button" className="muted cursor-pointer px-1 text-lg" aria-label={`Sacar de la mesa a ${m.name}`} title="Sacar de la mesa" onClick={() => reseat(seated.filter((c) => c !== m.code))}>×</button>}
              </div>
              {m.stance && <p className="mt-1.5 text-sm italic">«{m.stance}»</p>}
              {open && m.hand && <p className="accent mt-1 text-xs font-semibold" data-testid={`hand-${m.code}`}>{m.hand.kind === "cited" ? `Pide la palabra: le ha citado ${m.hand.by.join(" y ")}` : "Aún no ha intervenido"}</p>}
              {open && mode === "voice" && <label className="mt-2 flex items-center justify-between gap-2 text-xs"><span className="muted">Su tiempo</span>
                <select className="rounded-lg border bg-transparent px-2 py-1" style={{ borderColor: "var(--line)" }} data-testid={`minutes-${m.code}`} value={minutesOf(m.code)} onChange={(e) => setOwn({ ...own, [m.code]: +e.target.value })}>
                  {MINUTES.map((x) => <option key={x} value={x}>{minutesLabel(x)}</option>)}</select></label>}
              {open && <button type="button" className={`btn mt-2 w-full text-sm ${m.hand?.kind === "cited" ? "btn-primary" : ""}`} data-testid={`give-${m.code}`} disabled={!!talking || !d.turns_left} onClick={() => give(m.code)}>
                {talking === m.code ? "Está hablando…" : "Dar la palabra"}</button>}
            </li>))}</ul>
          {open && <><button type="button" className="btn mt-3 w-full text-sm" data-testid="invite" onClick={invite}>{people ? "Cerrar la lista" : "Invitar a otro"}</button>
            {people && <ul className="mt-2 max-h-72 space-y-1 overflow-y-auto">{people.filter((p) => !seated.includes(p.code)).map((p) => (
              <li key={p.code}><button type="button" className="flex w-full cursor-pointer items-center gap-2 rounded-lg p-1.5 text-left text-sm hover:bg-stone-100 dark:hover:bg-stone-800" data-testid={`invite-${p.code}`} disabled={seated.length >= 12} onClick={() => reseat([...seated, p.code])}>
                <Avatar code={p.code} size={34} /><span><strong>{p.name}</strong> <span className="muted">· {p.role}</span></span></button></li>))}</ul>}</>}
        </aside>

        <section className="min-w-0">
          {!count && <p className="card muted p-6 text-center">La sala está lista. Haz una pregunta o da la palabra a alguien de la mesa.</p>}
          <ol className="space-y-4" aria-live="polite" data-testid="debate-log">{d.messages.map((m) => <Message key={m.id} m={m} nth={nth.get(m.id)} speaking={voice.playing === m.id} onListen={voice.supported ? () => listen(m) : undefined} />)}</ol>
          {talking && <div className="card mt-4 flex items-center gap-3 p-4" role="status" data-testid="typing">
            <Avatar code={talking} size={52} className="animate-pulse" />
            <p className="text-sm"><strong>{d.members.find((m) => m.code === talking)?.name ?? "Nous"}</strong> {talking === "council_chair" ? "prepara las conclusiones" : "está preparando su intervención"}
              <span className="ml-1 inline-flex gap-1">{[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-current" style={{ animationDelay: `${i * 150}ms` }} />)}</span></p></div>}
          {err && <p role="alert" className="mt-4 text-sm text-rose-700 dark:text-rose-400">{err}</p>}
          <div ref={end} className="scroll-mb-64" />
          <form className="card bottom-3 mt-4 space-y-2 p-3 md:sticky" style={{ boxShadow: "var(--shadow-lg)" }} onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <div className="flex flex-wrap items-center gap-2 text-sm" style={{ justifyContent: "space-between" }}>
              <div className="flex rounded-full border p-0.5" style={{ borderColor: "var(--line)" }} role="group" aria-label="Cómo intervenir">{([["text", "✍️ Escribir"], ["voice", "🎙️ Chat de voz"]] as const).map(([v, label]) => (
                <button key={v} type="button" aria-pressed={mode === v} data-testid={`mode-${v}`} onClick={() => choose(v)} className="cursor-pointer rounded-full px-3 py-1 font-semibold"
                  style={mode === v ? { background: "var(--accent)", color: "var(--card)" } : undefined}>{label}</button>))}</div>
              {mode === "voice"
                ? <label className="flex items-center gap-2"><span>⏱ Cada uno habla</span><select className="rounded-lg border bg-transparent px-2 py-1" style={{ borderColor: "var(--line)" }} data-testid="minutes" value={minutes} onChange={(e) => { setMinutes(+e.target.value); setOwn({}); }}>
                  {MINUTES.map((x) => <option key={x} value={x}>{minutesLabel(x)}</option>)}</select></label>
                : <label className="flex items-center gap-2"><span>⏱ Máximo</span><select className="rounded-lg border bg-transparent px-2 py-1" style={{ borderColor: "var(--line)" }} data-testid="words-limit" value={words} onChange={(e) => setWords(+e.target.value)}>
                  <option value={0}>500 la primera, 300 las réplicas</option>{WORDS.map((x) => <option key={x} value={x}>{x} palabras</option>)}</select></label>}
            </div>
            {mode === "voice" && <div className="flex items-center gap-4 rounded-2xl p-3" style={{ background: "var(--accent-soft)" }} data-testid="voice-panel">
              <button type="button" data-testid="voice-mic" disabled={!dictation.supported || !!talking} aria-pressed={dictation.on} aria-label={dictation.on ? "Terminar y enviar" : "Hablar"} onClick={mic}
                className={`grid h-16 w-16 shrink-0 cursor-pointer place-items-center rounded-full text-white disabled:opacity-40 ${dictation.on ? "animate-pulse" : ""}`} style={{ background: dictation.on ? "#be123c" : "var(--accent-strong)", color: "var(--card)" }}><Mic size={30} /></button>
              <div className="min-w-0 flex-1 text-sm" role="status">
                {heardNow ? <div className="flex items-center gap-3"><Avatar code={heardNow.author} size={44} className="animate-pulse" />
                    <p className="flex-1"><strong>Habla {heardNow.name}</strong>{voice.left !== null && <span className="block text-2xl font-bold tabular-nums" data-testid="countdown">{voice.left ? clock(voice.left) : "Tiempo"}</span>}</p>
                    <button type="button" className="btn text-sm" data-testid="voice-stop" onClick={voice.stop}>Parar</button></div>
                  : dictation.on ? <p><strong>Te escucho.</strong> Pulsa otra vez para enviarlo.<span className="muted block italic">{text} {dictation.partial}</span></p>
                  : talking ? <p><strong>Preparando la intervención…</strong></p>
                  : dictation.supported ? <p><strong>Pulsa el micrófono y habla.</strong> Haz tu pregunta, o di «Palabra para {d.members[0]?.name}» para darle el turno.</p>
                  : <p><strong>Este navegador no permite hablar.</strong> Abre esta página en Chrome o Edge. Mientras tanto puedes escribir, y los agentes te contestarán en voz alta.</p>}
                {!voice.supported && <p className="muted">Este navegador no puede leer en voz alta.</p>}
              </div></div>}
            <div className="flex flex-wrap items-center gap-1.5 text-xs" role="group" aria-label="Preguntar a" style={{ justifyContent: "flex-start" }}>
              <span className="muted">Preguntar a:</span>
              {d.members.map((m) => <button key={m.code} type="button" aria-pressed={to.includes(m.code)} data-testid={`to-${m.code}`} onClick={() => setTo((t) => (t.includes(m.code) ? t.filter((x) => x !== m.code) : [...t, m.code]))}
                className={`flex cursor-pointer items-center gap-1 rounded-full border py-0.5 pl-0.5 pr-2 ${to.includes(m.code) ? "ring-2 ring-amber-500" : ""}`} style={{ borderColor: "var(--line)" }}>
                <Avatar code={m.code} size={24} badge={false} />{m.name}</button>)}
              {!to.length && <span className="muted">toda la mesa</span>}
            </div>
            <label className="sr-only" htmlFor="say">Tu intervención</label>
            <div className="flex items-end gap-2">
              <textarea id="say" data-testid="debate-say" rows={1} className="input min-h-12 flex-1 [field-sizing:content] max-h-40" maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} placeholder={`${d.moderator}, pregunta o comenta…`} />
              {mode === "text" && dictation.supported && <button type="button" data-testid="debate-mic" aria-pressed={dictation.on} aria-label={dictation.on ? "Dejar de dictar" : "Dictar"} title={dictation.on ? "Dejar de dictar" : "Dictar"}
                className={`btn shrink-0 px-3 ${dictation.on ? "animate-pulse ring-2 ring-rose-500" : ""}`} onClick={mic}><Mic size={22} /></button>}
              <button className="btn btn-primary" data-testid="debate-send" disabled={!text.trim() || !!talking}>Intervenir</button>
            </div>
            {mode === "text" && dictation.on && <p className="text-sm" role="status" data-testid="listening">Escuchando… <span className="muted italic">{dictation.partial}</span></p>}
            {dictation.error && <p role="alert" className="text-sm text-rose-700 dark:text-rose-400">{dictation.error}</p>}
            {dictation.on && <p className="muted text-xs">El navegador convierte tu voz en texto con su propio servicio (en Chrome y Edge, por internet).</p>}
            {asked && <button type="button" className="btn btn-primary w-full text-sm" data-testid="voice-give" disabled={!!talking || !d.turns_left} onClick={() => { auto.current = false; dictation.stop(); setText(""); void give(asked.code); }}>Dar la palabra a {asked.name}</button>}
            {open && spoken >= 2 && <button type="button" className="muted cursor-pointer text-sm underline" data-testid="debate-close" disabled={!!talking} onClick={close}>Cerrar el debate con conclusiones</button>}
          </form>
        </section>
      </div>
    </div>);
}

function Mic({ size }: { size: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg>;
}

function Message({ m, nth, speaking, onListen }: { m: DebateMessage; nth?: number; speaking: boolean; onListen?: () => void }) {
  const mine = m.kind === "user";
  const color = mine ? "var(--accent)" : colorOf(m.author);
  return (
    <li data-testid={`msg-${m.kind}`} className={`flex gap-3 ${mine ? "flex-row-reverse" : ""}`}>
      <Avatar code={m.author} size={56} title={m.name} className="mt-1 max-sm:h-10 max-sm:w-10" />
      <article className={`card min-w-0 p-4 sm:p-5 ${mine ? "max-w-[85%]" : "flex-1"}`} style={mine ? { background: "var(--accent-soft)" } : { borderTop: `3px solid ${color}` }}>
        <header className="flex flex-wrap items-baseline gap-x-2" style={{ justifyContent: "flex-start" }}>
          <strong className="text-base" style={{ color }}>{m.name}</strong><span className="muted text-xs">{m.role}{m.tag && ` · ${m.tag}`}</span>
          {nth && <span className="chip bg-stone-100 text-xs dark:bg-stone-800">{ORDINAL[nth - 1] ?? `${nth}.ª`} intervención</span>}
          {!mine && onListen && <button type="button" className="chip cursor-pointer bg-stone-100 text-xs dark:bg-stone-800" data-testid="listen" aria-pressed={speaking} onClick={onListen}>{speaking ? "■ Parar" : "▶ Escuchar"}</button>}
        </header>
        {m.reply_to.length > 0 && <p className="muted mt-1 flex flex-wrap items-center gap-1 text-xs" style={{ justifyContent: "flex-start" }}>{mine ? "Pregunta a" : "Responde a"}
          {m.reply_to.map((r) => <span key={r.code} className="inline-flex items-center gap-1"><Avatar code={r.code} size={20} badge={false} />{r.name}</span>)}</p>}
        <div className="mt-2 space-y-3 text-base leading-relaxed" style={{ fontFamily: "var(--font-serif)" }}>
          {m.kind === "closing" ? <p className="whitespace-pre-line">{m.body}</p> : m.body.split(/\n\n+/).map((p, i) => <p key={i}>{p}</p>)}</div>
        {m.kind === "turn" && <p className="muted mt-3 text-xs" data-testid="words">{m.words.toLocaleString("es")} palabras · {Math.max(1, Math.round(m.words / 200))} min de lectura</p>}
        {m.facts.length > 0 ? <details className="mt-1 text-sm"><summary className="muted cursor-pointer">En qué se apoya ({m.facts.length})</summary>
          <ul className="mt-1 space-y-2">{m.facts.map((f, i) => <li key={i}>{f.statement}{f.quote && <span className="muted"> «{f.quote}»{f.source ? `, ${f.source}` : ""}</span>}</li>)}</ul></details>
          : m.kind === "turn" && <p className="muted text-xs">Opinión, sin fuente</p>}
      </article>
    </li>);
}
