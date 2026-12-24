"use client";
// Voz en ChatDe con lo que ya trae el navegador: dictar en vez de escribir y escuchar las intervenciones. Sin claves ni coste.
import { useCallback, useEffect, useRef, useState } from "react";

interface Result { isFinal: boolean; 0: { transcript: string } }
interface Recognition {
  lang: string; continuous: boolean; interimResults: boolean;
  onresult: ((e: { resultIndex: number; results: ArrayLike<Result> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void; stop(): void; abort(): void;
}
type Maker = new () => Recognition;
const maker = (): Maker | undefined => {
  const w = window as unknown as { SpeechRecognition?: Maker; webkitSpeechRecognition?: Maker };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};
const language = () => (navigator.language?.startsWith("es") ? navigator.language : "es-ES");
const WHY: Record<string, string> = {
  "not-allowed": "El navegador no tiene permiso para usar el micrófono. Actívalo en el candado de la barra de direcciones.",
  "audio-capture": "No se encuentra ningún micrófono.",
  network: "El dictado del navegador necesita internet y no pudo conectar.",
};
const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** «Palabra para Emaús», «Clío, tienes la palabra», «turno de EMA-016». Solo propone: quien modera confirma. */
export function commandFor<T extends { name: string; tag: string }>(text: string, members: T[]): T | null {
  const said = fold(text).replace(/[.,;:!¡¿?]/g, " ").replace(/\s+/g, " ").trim();
  return members.find((m) => [fold(m.name), fold(m.tag)].some((who) =>
    new RegExp(`^(?:(?:dale |doy )?(?:la )?palabra (?:para|a) ${who}|turno (?:de|para) ${who}|${who} (?:tienes|tiene) (?:la palabra|el turno))$`).test(said))) ?? null;
}

export function useDictation(onText: (said: string) => void) {
  const [supported, setSupported] = useState(false);
  const [on, setOn] = useState(false);
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<string | null>(null);
  const current = useRef<Recognition | null>(null);
  const deliver = useRef(onText);
  deliver.current = onText;
  useEffect(() => { setSupported(!!maker()); return () => current.current?.abort(); }, []);

  /** Deja de escuchar ya: lo que aún no se había entendido del todo se descarta. */
  const stop = useCallback(() => {
    const r = current.current;
    current.current = null;
    if (r) { r.onresult = null; r.abort(); }
    setOn(false); setPartial("");
  }, []);
  const toggle = useCallback(() => {
    if (current.current) { current.current.stop(); return; }          // parar con el botón: se conserva lo último dicho
    const Make = maker();
    if (!Make) return;
    const r = new Make();
    r.lang = language(); r.continuous = true; r.interimResults = true;
    r.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const piece = e.results[i];
        if (!piece) continue;
        if (piece.isFinal) deliver.current(piece[0].transcript.trim()); else interim += piece[0].transcript;
      }
      setPartial(interim);
    };
    r.onerror = (e) => { if (e.error !== "aborted" && e.error !== "no-speech") setError(WHY[e.error] ?? "No se pudo usar el dictado."); };
    r.onend = () => { if (current.current === r) { current.current = null; setOn(false); setPartial(""); } };
    setError(null);
    try { r.start(); current.current = r; setOn(true); } catch { setError("No se pudo usar el dictado."); }
  }, []);
  return { supported, on, partial, error, toggle, stop };
}

/** Lee en voz alta. Cada agente conserva un tono propio. */
export function useVoice() {
  const [supported, setSupported] = useState(false);
  const [playing, setPlaying] = useState<number | null>(null);
  const turn = useRef(0);
  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    setSupported(true);
    window.speechSynthesis.getVoices();              // algunos navegadores cargan las voces al pedirlas
    return () => window.speechSynthesis.cancel();
  }, []);
  const stop = useCallback(() => { turn.current++; if ("speechSynthesis" in window) window.speechSynthesis.cancel(); setPlaying(null); }, []);
  const toggle = useCallback((id: number, who: string, body: string) => {
    if (playing === id) { stop(); return; }
    stop();
    const mine = turn.current;
    const seed = [...who].reduce((n, c) => n + c.charCodeAt(0), 0);
    const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith("es"));
    // Frase a frase: algunos navegadores cortan las lecturas largas
    const pieces = body.match(/[^.!?\n]+[.!?]*/g)?.map((p) => p.trim()).filter(Boolean) ?? [body];
    pieces.forEach((piece, i) => {
      const u = new SpeechSynthesisUtterance(piece);
      u.lang = language();
      if (voices.length) u.voice = voices[seed % voices.length]!;
      u.pitch = 0.85 + (seed % 7) * 0.05;
      u.rate = 0.95 + (seed % 3) * 0.05;
      if (i === pieces.length - 1) u.onend = u.onerror = () => { if (turn.current === mine) setPlaying(null); };
      window.speechSynthesis.speak(u);
    });
    setPlaying(id);
  }, [playing, stop]);
  return { supported, playing, toggle, stop };
}
