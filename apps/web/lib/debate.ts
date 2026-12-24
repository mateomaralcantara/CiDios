export interface Debater { code: string; name: string; role: string; about: string; field: string }
export interface DebateMessage { id: number; author: string; name: string; kind: "user" | "turn" | "closing"; body: string; model: string | null; created_at: string;
  facts: { statement: string; quote: string | null; source: string | null }[] }
export interface Debate { id: string; topic: string; status: "open" | "closed"; engine: string | null; spent_usd: string; created_at: string; facts: number; turns_left: number;
  run: { id: string; prompt: string } | null; members: { code: string; name: string; role: string; stance: string }[]; messages: DebateMessage[] }
