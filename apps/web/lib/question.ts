/** ¿Pide un recorrido (cronología, historia de…) y no un dato? Mismo criterio que «is_wide» en la API (governance.py). */
const JOURNEY = /cronolog|line?a (de tiempo|temporal|del tiempo)|a lo largo de|a traves de (la historia|los siglos)|\bhistoria de|\brecorrido\b|\bdesde\b.+\bhasta\b|timeline|history of/;

export function asksForJourney(prompt: string): boolean {
  return JOURNEY.test(prompt.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^\w-]+/g, " "));
}

/** Modelos locales de menos de 3.000 millones de parámetros («qwen3:1.7b»): en las pruebas tradujeron frases al revés. */
export function tooSmall(model?: string | null): boolean {
  const size = model?.match(/:(\d+(?:\.\d+)?)b\b/i);
  return !!size && Number(size[1]) < 3;
}
