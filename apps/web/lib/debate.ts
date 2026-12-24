export interface Debater { code: string; id: number; tag: string; name: string; role: string; about: string; field: string }
export interface Member { code: string; id: number; tag: string; name: string; role: string; stance: string; turns: number; hand: { kind: "first" | "cited"; by: string[] } | null }
export interface DebateMessage { id: number; tag: string; author: string; name: string; role: string; kind: "user" | "turn" | "closing"; body: string; model: string | null; created_at: string; words: number;
  reply_to: { code: string; name: string }[]; facts: { statement: string; quote: string | null; source: string | null }[] }
export interface Debate { id: string; topic: string; status: "open" | "closed"; engine: string | null; moderator: string; spent_usd: string; created_at: string; facts: number; turns_left: number;
  run: { id: string; prompt: string } | null; members: Member[]; messages: DebateMessage[] }
export const agentId = (n: number) => String(n).padStart(3, "0");
export const NAME_KEY = "cdd-moderador";
export const STUDENT = "Estudiante curioso";       // cómo se presenta a quien modera

/** Escribir o hablar. Se recuerda en este navegador. */
export type Mode = "text" | "voice";
export const MODE_KEY = "cdd-modo";
export const savedMode = (): Mode => (window.localStorage.getItem(MODE_KEY) === "voice" ? "voice" : "text");
export const WORDS = [100, 200, 300, 400, 500];
export const MINUTES = [0.5, 1, 2, 3, 4, 5, 7];
export const minutesLabel = (m: number) => (m < 1 ? "30 segundos" : m === 1 ? "1 minuto" : `${m} minutos`);
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
