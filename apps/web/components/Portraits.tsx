"use client";
// Qué agentes tienen foto en public/agentes. Los demás conservan su dibujo.
import { createContext, useContext } from "react";

const Available = createContext<ReadonlySet<string>>(new Set());
export const useHasPhoto = (code: string) => useContext(Available).has(code);
export function PortraitsProvider({ codes, children }: { codes: string[]; children: React.ReactNode }) {
  return <Available.Provider value={new Set(codes)}>{children}</Available.Provider>;
}
