import assert from "node:assert/strict";
import test from "node:test";
import { api, currentToken, onExpired } from "./api.ts";

const reply = (status, body) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const server = (valid) => async (_url, { headers }) =>
  headers.Authorization === `Bearer ${valid}` ? reply(200, { ok: true }) : reply(401, { detail: "Tu sesión ha caducado. Vuelve a entrar." });

test("una sesión caducada se renueva una sola vez aunque haya varias peticiones a la vez", async () => {
  globalThis.fetch = server("nuevo");
  let renewals = 0;
  onExpired(async () => { renewals++; await new Promise((r) => setTimeout(r, 5)); return "nuevo"; });
  const all = await Promise.all([1, 2, 3].map(() => api("/x", { token: "viejo" })));
  assert.deepEqual(all, Array(3).fill({ ok: true }));
  assert.deepEqual(await api("/x", { token: "viejo" }), { ok: true });
  assert.equal(renewals, 1);
  assert.equal(currentToken("viejo"), "nuevo");
});

test("si no se puede renovar, se muestra el motivo y no se reintenta sin fin", async () => {
  globalThis.fetch = server("nadie");
  let renewals = 0;
  onExpired(async () => { renewals++; return null; });
  await assert.rejects(api("/x", { token: "otro" }), /ha caducado/);
  assert.equal(renewals, 1);
});
