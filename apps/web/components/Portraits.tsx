"use client";
// Fotos: las de los agentes están en public/agentes; la de quien modera se queda en su navegador y no se envía a ningún sitio.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

const PHOTO_KEY = "cdd-foto";
const SIDE = 320;
const Photos = createContext<{ codes: ReadonlySet<string>; own: string | null; setOwn: (file: File | null) => Promise<void> }>({ codes: new Set(), own: null, setOwn: async () => undefined });

export const useOwnPhoto = () => useContext(Photos);
/** Dirección de la foto de un agente o de quien modera («user»), si la hay. */
export function usePhoto(code: string): string | null {
  const { codes, own } = useContext(Photos);
  return code === "user" ? own : codes.has(code) ? `/agentes/${code}.webp` : null;
}

/** Recorta un cuadrado: centrado a lo ancho y pegado arriba, donde suele estar la cara. */
async function square(file: File): Promise<string> {
  const picture = await createImageBitmap(file).catch(() => { throw new Error("No se pudo leer esa imagen. Usa una foto JPG o PNG."); });
  const side = Math.min(picture.width, picture.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIDE;
  const pen = canvas.getContext("2d");
  if (!pen) throw new Error("Este navegador no puede preparar la foto.");
  pen.fillStyle = "#fff"; pen.fillRect(0, 0, SIDE, SIDE);
  pen.drawImage(picture, (picture.width - side) / 2, 0, side, side, 0, 0, SIDE, SIDE);
  picture.close();
  return canvas.toDataURL("image/jpeg", 0.88);
}

export function PortraitsProvider({ codes, children }: { codes: string[]; children: React.ReactNode }) {
  const [own, setPhoto] = useState<string | null>(null);
  useEffect(() => { setPhoto(window.localStorage.getItem(PHOTO_KEY)); }, []);
  const setOwn = useCallback(async (file: File | null) => {
    if (!file) { window.localStorage.removeItem(PHOTO_KEY); setPhoto(null); return; }
    const photo = await square(file);
    window.localStorage.setItem(PHOTO_KEY, photo); setPhoto(photo);
  }, []);
  const key = codes.join();
  const value = useMemo(() => ({ codes: new Set(key.split(",")), own, setOwn }), [key, own, setOwn]);
  return <Photos.Provider value={value}>{children}</Photos.Provider>;
}
