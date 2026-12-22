import assert from "node:assert/strict";
import http from "node:http";
import test from "node:test";
import { parseSse, streamEvents } from "./sse.ts";

test("parseSse conserva el mensaje incompleto", () => {
  const { messages, rest } = parseSse('id: 7\nevent: harness\ndata: {"a":1}\n\nevent: sta');
  assert.deepEqual(messages, [{ id: 7, event: "harness", data: '{"a":1}' }]);
  assert.equal(rest, "event: sta");
});

async function serve(handler, run) {
  const srv = http.createServer(handler);
  await new Promise((r) => srv.listen(0, r));
  try { await run(`http://localhost:${srv.address().port}/s`); } finally { srv.closeAllConnections(); srv.close(); }
}

test("tras un corte reconecta desde el último evento y nunca pone el token en la URL", async () => {
  const urls = [], auth = [], got = [];
  await serve((req, res) => {
    urls.push(req.url); auth.push(req.headers.authorization);
    res.writeHead(200, { "Content-Type": "text/event-stream" });
    if (urls.length === 1) { res.write("id: 1\nevent: harness\ndata: uno\n\n"); setTimeout(() => res.destroy(), 30); }
    else res.end("id: 2\nevent: harness\ndata: dos\n\n");
  }, (url) => streamEvents(url, { token: "secreto", signal: new AbortController().signal, retryMs: 5,
    onMessage: (m) => got.push(m.data), finished: () => got.includes("dos") }));
  assert.deepEqual(got, ["uno", "dos"]);
  assert.deepEqual(urls, ["/s?after=0", "/s?after=1"]);
  assert.deepEqual(auth, ["Bearer secreto", "Bearer secreto"]);
});

test("no insiste si la sesión no tiene permiso", async () => {
  let n = 0;
  await serve((_q, res) => { n += 1; res.writeHead(401).end(); }, (url) => streamEvents(url, {
    token: "x", signal: new AbortController().signal, retryMs: 5, onMessage: () => {}, finished: () => false }));
  assert.equal(n, 1);
});
