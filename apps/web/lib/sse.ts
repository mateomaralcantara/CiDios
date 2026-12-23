// Eventos en vivo (SSE) leídos con fetch en vez de EventSource: así el token viaja en la cabecera Authorization
// (nunca en la URL, donde quedaría en registros) y la conexión se recupera sola si se corta.

export interface SseMessage { id: number | null; event: string; data: string }

/** Separa los mensajes completos del texto recibido; `rest` es el trozo que aún no ha terminado de llegar. */
export function parseSse(buffer: string): { messages: SseMessage[]; rest: string } {
  const blocks = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const rest = blocks.pop() ?? "";
  const messages = blocks.filter((b) => b.trim()).map((block) => {
    const m: SseMessage = { id: null, event: "message", data: "" };
    const data: string[] = [];
    for (const line of block.split("\n")) {
      const i = line.indexOf(":");
      if (i <= 0) continue;
      const value = line.slice(i + 1).replace(/^ /, "");
      if (line.startsWith("id:")) m.id = Number(value);
      else if (line.startsWith("event:")) m.event = value;
      else if (line.startsWith("data:")) data.push(value);
    }
    return { ...m, data: data.join("\n") };
  });
  return { messages, rest };
}

interface Options {
  /** Una función permite renovar la sesión en cada conexión: una investigación puede durar más que el token */
  token: string | (() => Promise<string>);
  signal: AbortSignal;
  onMessage: (m: SseMessage) => void;
  /** true cuando ya no hay nada más que esperar (la investigación terminó) */
  finished: () => boolean;
  retryMs?: number;
}

/** Escucha hasta que `finished()` o se aborte. Al reconectar pide solo lo posterior al último evento recibido. */
export async function streamEvents(url: string, { token, signal, onMessage, finished, retryMs = 1000 }: Options): Promise<void> {
  let last = 0;
  let failures = 0;
  while (!signal.aborted) {
    try {
      const bearer = typeof token === "string" ? token : await token();
      const res = await fetch(`${url}?after=${last}`, { headers: { Authorization: `Bearer ${bearer}` }, signal, cache: "no-store" });
      if ([401, 403, 404].includes(res.status)) return;   // reintentar no lo arregla
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        const parsed = parseSse(buffer + decoder.decode(value, { stream: true }));
        buffer = parsed.rest;
        for (const m of parsed.messages) {
          failures = 0;
          if (m.id) last = m.id;
          onMessage(m);
        }
      }
    } catch {
      if (signal.aborted) return;
      failures += 1;
    }
    if (finished()) return;
    await new Promise((r) => setTimeout(r, Math.min(30_000, retryMs * 2 ** failures)));
  }
}
