export interface Debater { code: string; id: number; tag: string; name: string; role: string; about: string; field: string }
export interface Member { code: string; id: number; tag: string; name: string; role: string; stance: string; turns: number; hand: { kind: "first" | "cited"; by: string[] } | null }
export interface DebateMessage { id: number; tag: string; author: string; name: string; role: string; kind: "user" | "turn" | "closing"; body: string; model: string | null; created_at: string; words: number;
  reply_to: { code: string; name: string }[]; facts: { statement: string; quote: string | null; source: string | null }[] }
export interface Debate { id: string; topic: string; status: "open" | "closed"; engine: string | null; moderator: string; spent_usd: string; created_at: string; facts: number; turns_left: number;
  first_words: number; run: { id: string; prompt: string } | null; members: Member[]; messages: DebateMessage[] }
export const agentId = (n: number) => String(n).padStart(3, "0");
export const NAME_KEY = "cdd-moderador";
