// Integration test against a real `wrangler dev` (local workerd with the asset
// layer in front of the Worker, as in production). Covers what the Workers
// Vitest plugin does not: the static download files and their headers.
// Run with: npm run test:dev
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { after, before, test } from "node:test";

const PORT = 8790 + Math.floor(Math.random() * 100);
const BASE = `http://127.0.0.1:${PORT}`;
const MIB = 1024 * 1024;
let dev;

before(async () => {
  dev = spawn("npx", ["wrangler", "dev", "--port", String(PORT), "--ip", "127.0.0.1"], {
    stdio: ["ignore", "pipe", "pipe"],
    env: { ...process.env, WRANGLER_SEND_METRICS: "false", CI: "1" },
    detached: true,
  });
  for (let i = 0; i < 120; i++) {
    try {
      await fetch(`${BASE}/ping`);
      return;
    } catch {
      await new Promise((r) => setTimeout(r, 500));
    }
  }
  throw new Error("wrangler dev did not start");
});

after(() => {
  if (dev) process.kill(-dev.pid, "SIGTERM");
});

for (const [path, size] of [["/down-1m.bin", 1 * MIB], ["/down-4m.bin", 4 * MIB]]) {
  test(`${path} is served whole, uncached and untransformed`, async () => {
    const res = await fetch(`${BASE}${path}`);
    assert.equal(res.status, 200);
    const bytes = new Uint8Array(await res.arrayBuffer());
    assert.equal(bytes.byteLength, size);
    assert.equal(new Set(bytes.subarray(0, 4096)).size > 200, true, "bytes look random");
    assert.equal(res.headers.get("cache-control"), "no-store, no-transform");
    assert.equal(res.headers.get("content-type"), "application/octet-stream");
  });
}

test("a download file ignores a cache-busting query string", async () => {
  const res = await fetch(`${BASE}/down-1m.bin?t=1`);
  assert.equal(res.status, 200);
  assert.equal((await res.arrayBuffer()).byteLength, MIB);
});

test("POST to a download file is never a 200", async () => {
  const res = await fetch(`${BASE}/down-1m.bin`, { method: "POST", body: "x" });
  await res.arrayBuffer();
  assert.notEqual(res.status, 200);
});

test("the _headers file is not served", async () => {
  const res = await fetch(`${BASE}/_headers`);
  assert.equal(res.status, 404);
});

test("ping and upload answer through the asset layer", async () => {
  const ping = await fetch(`${BASE}/ping`);
  assert.equal(ping.status, 204);
  assert.ok(ping.headers.get("x-asn-group"));
  const up = await fetch(`${BASE}/up`, { method: "POST", body: new Uint8Array(256 * 1024) });
  assert.equal(up.status, 204);
  assert.equal(up.headers.get("x-received-bytes"), String(256 * 1024));
  const big = await fetch(`${BASE}/up`, { method: "POST", body: new Uint8Array(MIB + 1) });
  assert.equal(big.status, 413);
});

test("unknown paths are an empty 404", async () => {
  for (const path of ["/", "/index.html", "/down-2m.bin", "/.env"]) {
    const res = await fetch(`${BASE}${path}`);
    assert.equal(res.status, 404, path);
    assert.equal(await res.text(), "", path);
  }
});
