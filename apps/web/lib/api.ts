export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

// Sesiones caducadas: AuthProvider registra cómo renovarlas y aquí se recuerda qué token sustituye a cuál,
// para que las páginas abiertas sigan funcionando sin enterarse.
let renew: ((token: string) => Promise<string | null>) | null = null;
const replaced = new Map<string, string>();
const renewing = new Map<string, Promise<string | null>>();

export function onExpired(handler: typeof renew) { renew = handler; }

export function currentToken(token: string): string {
  let t = token;
  while (replaced.has(t)) t = replaced.get(t)!;
  return t;
}

function renewOnce(token: string): Promise<string | null> {
  let p = renewing.get(token);
  if (!p) {
    p = (renew ? renew(token) : Promise.resolve(null)).catch(() => null)
      .then((t) => { if (t && t !== token) { replaced.set(token, t); return t; } return null; })
      .finally(() => renewing.delete(token));
    renewing.set(token, p);
  }
  return p;
}

type Options = { token?: string | null; method?: string; body?: unknown };

export async function api<T>(path: string, opts: Options = {}): Promise<T> {
  if (!opts.token) return request<T>(path, opts);
  const token = currentToken(opts.token);
  try {
    return await request<T>(path, { ...opts, token });
  } catch (e) {
    if (!(e instanceof ApiError) || e.status !== 401) throw e;
    const now = currentToken(token);  // otra petición pudo renovarlo mientras tanto
    const next = now !== token ? now : await renewOnce(token);
    if (!next) throw e;
    return request<T>(path, { ...opts, token: next });
  }
}

/** Para lo que no pasa por api() (registro en vivo, descargas): comprueba la sesión y devuelve un token vigente. */
export async function freshToken(token: string): Promise<string> {
  await api("/v1/me", { token }).catch(() => null);
  return currentToken(token);
}

async function request<T>(path: string, opts: Options): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
    method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"),
    headers: {
      ...(opts.body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}),
    },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    cache: "no-store",
    });
  } catch {
    // El navegador no da detalles: o la API no responde, o la bloquea CORS (origen no permitido)
    const origin = typeof window !== "undefined" ? window.location.origin : "";
    throw new ApiError(0, `No se puede conectar con la API (${API_URL}). Si la web está publicada, en Render → Environment ` +
      `CDD_CORS_ORIGINS debe incluir ${origin || "la dirección de esta web"}. Si la API estaba dormida, espera 1 minuto y recarga.`);
  }
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* */ }
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

export function formatUsd(v: string | number | null | undefined): string {
  const n = Number(v ?? 0);
  return n.toLocaleString("es", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 4 });
}

export function formatDate(s: string | null | undefined): string {
  return s ? new Date(s).toLocaleString("es", { dateStyle: "medium", timeStyle: "short" }) : "—";
}
