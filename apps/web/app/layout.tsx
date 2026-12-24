import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AuthProvider } from "@/lib/auth";
import { Nav } from "@/components/Nav";
import { PortraitsProvider } from "@/components/Portraits";

export const metadata: Metadata = {
  title: { default: "CIENCIA Y DIOS", template: "%s · CIENCIA Y DIOS" },
  description: "Enciclopedia universal inteligente: la evidencia antes que la conclusión.",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon.svg" },
};
export const viewport: Viewport = { themeColor: "#7c2d12", width: "device-width", initialScale: 1 };

const REGISTER_SW = `if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(()=>{})}`;
// En desarrollo los archivos cambian sin cambiar de nombre: la caché dejaría el navegador en una versión antigua.
// Se retira la que hubiera y se recarga una sola vez.
const CLEAR_SW = `if('serviceWorker' in navigator){(async()=>{
  const regs=await navigator.serviceWorker.getRegistrations();
  const old=(await caches.keys()).filter(k=>k.startsWith('cdd-shell-'));
  if(!regs.length&&!old.length)return;
  await Promise.all([...regs.map(r=>r.unregister()),...old.map(k=>caches.delete(k))]);
  if(navigator.serviceWorker.controller)location.reload();
})().catch(()=>{})}`;

// El traductor del navegador envuelve los textos en <font>; React ya no los encuentra al actualizar y la página se queda en blanco.
// Se tolera ese caso en vez de fallar (https://github.com/facebook/react/issues/11538).
const SURVIVE_TRANSLATION = `(()=>{const P=Node.prototype,rm=P.removeChild,ins=P.insertBefore;
const at=(p,c)=>{let n=c;while(n&&n.parentNode!==p)n=n.parentNode;return n};
P.removeChild=function(c){if(c&&c.parentNode!==this){const n=at(this,c);if(n)rm.call(this,n);return c}return rm.call(this,c)};
P.insertBefore=function(c,r){if(r&&r.parentNode!==this){return ins.call(this,c,at(this,r))}return ins.call(this,c,r)}})()`;

function photos(): string[] {
  const folder = join(process.cwd(), "public", "agentes");
  return existsSync(folder) ? readdirSync(folder).filter((f) => f.endsWith(".webp")).map((f) => f.slice(0, -5)) : [];
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body className="min-h-screen">
        <script dangerouslySetInnerHTML={{ __html: SURVIVE_TRANSLATION }} />
        <PortraitsProvider codes={photos()}><AuthProvider>
          <a href="#main" className="sr-only focus:not-sr-only ui p-2">Saltar al contenido</a>
          <Nav />
          <main id="main" className="mx-auto max-w-6xl px-4 pb-24 pt-10 sm:px-6">{children}</main>
          <footer className="ui muted mx-auto max-w-6xl border-t px-4 pb-12 pt-8 text-sm" style={{ borderColor: "var(--line)" }}>
            Ciencia y Dios · HARNESS SUPRA · Evidence Engine · Experience OS — Principio: la evidencia antes que la conclusión.
          </footer>
        </AuthProvider></PortraitsProvider>
        <script dangerouslySetInnerHTML={{ __html: process.env.NODE_ENV === "production" ? REGISTER_SW : CLEAR_SW }} />
      </body>
    </html>
  );
}
