/** Pregunta a medio escribir. Se conserva en la pestaña y permite repetir una investigación anterior. */
const KEY = "cdd.borrador";
export interface Draft { prompt?: string; mode?: "quick" | "deep" | null; modality?: string; level?: string; chosen?: "ollama" | "gemini" | null;
  /** Pregunta que se quiere repetir: no vale devolver el resultado ya guardado. */
  again?: string }

export function readDraft(): Draft | null {
  try { return JSON.parse(sessionStorage.getItem(KEY) ?? "null"); } catch { return null; }
}
export function saveDraft(d: Draft) {
  try { sessionStorage.setItem(KEY, JSON.stringify(d)); } catch { /* sin espacio: se pierde el borrador, no la página */ }
}
export function clearDraft() { sessionStorage.removeItem(KEY); }
