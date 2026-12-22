import { assert, assertEquals, assertThrows } from "jsr:@std/assert@1";
import { NoAttestation } from "../attestation.ts";
import { ConfigError, type IngestConfig, loadConfig } from "../config.ts";
import { IngestCoordinator } from "../coordinator.ts";
import { answer } from "../responses.ts";
import { type GateAnswer, type IngestRpc, type RpcAnswer, RpcUnavailable } from "../rpc.ts";

const RIDE = "0d3f8a1c-5b2e-4c7d-9a10-3e4f5a6b7c8d";
const TOKEN = "t".repeat(30);

function cfg(over: Partial<IngestConfig> = {}): IngestConfig {
  return {
    apiUrl: "http://kong:8000", serviceKey: "k", limiterSecret: new TextEncoder().encode("s".repeat(40)),
    readCeilingWireBytes: 409600, readCeilingJsonBytes: 2457600, addrHeader: "x-forwarded-for",
    addrHopFromRight: 0, siteOrigins: ["https://site.example"], testHookToken: TOKEN, ...over,
  };
}

class FakeRpc implements IngestRpc {
  calls: { fn: string; args: unknown[] }[] = [];
  gate: GateAnswer = { admitted: true, caps: { max_chunk_gzip_bytes: 1000, max_chunk_json_bytes: 5000 } };
  reply: RpcAnswer = answer("stored");
  fail = false;
  gateRequest(k: Uint8Array, a: boolean) {
    this.calls.push({ fn: "gate", args: [k, a] });
    if (this.fail) return Promise.reject(new RpcUnavailable("gate_request", "http 500"));
    return Promise.resolve(this.gate);
  }
  ingestChunk(body: unknown, k: Uint8Array, a: boolean, gz: number) {
    this.calls.push({ fn: "chunk", args: [body, k, a, gz] });
    return Promise.resolve(this.reply);
  }
  finishRide(body: unknown) {
    this.calls.push({ fn: "finish", args: [body] });
    return Promise.resolve(answer("accepted", { release_not_before: "2027-04-05" }));
  }
  deleteRide(body: unknown) {
    this.calls.push({ fn: "delete", args: [body] });
    return Promise.resolve({ ...answer("deleted"), files: { remove: ["archive", "staged"] } });
  }
}

function setup(over: Partial<IngestConfig> = {}) {
  const rpc = new FakeRpc();
  const logs: string[] = [];
  const c = new IngestCoordinator(cfg(over), rpc, new NoAttestation(), (l) => logs.push(l));
  return { rpc, logs, c };
}

function post(route: string, body: BodyInit | null, headers: Record<string, string> = {}, method = "POST") {
  return new Request(`http://fn/ingest/v1/${route}`, { method, body, headers: { "x-forwarded-for": "203.0.113.5", ...headers } });
}

const chunk = JSON.stringify({ ride_id: RIDE, ride_secret: "A".repeat(43), seq: 0, samples: [] });

Deno.test("a chunk goes to ingest_chunk with the wire size, after the gate", async () => {
  const { rpc, c } = setup();
  const r = await c.handle(post("chunk", chunk));
  assertEquals(r.status, 200);
  assertEquals(await r.json(), { status: "stored" });
  assertEquals(rpc.calls.map((x) => x.fn), ["gate", "chunk"]);
  const [, key, att, gz] = rpc.calls[1].args as [unknown, Uint8Array, boolean, number];
  assertEquals([key.byteLength, att, gz], [32, false, chunk.length]);
  assertEquals(r.headers.get("x-rm-test-by"), null, "no hook headers without the token");
});

Deno.test("hour limit: 429 with Retry-After and no RPC call", async () => {
  const { rpc, c } = setup();
  rpc.gate = { admitted: false, answer: answer("rate_limited", { retry_after_s: 1234 }) };
  const r = await c.handle(post("chunk", chunk));
  assertEquals(r.status, 429);
  assertEquals(r.headers.get("retry-after"), "1234");
  assertEquals(await r.json(), { status: "rate_limited", retry_after_s: 1234 });
  assertEquals(rpc.calls.map((x) => x.fn), ["gate"]);
});

Deno.test("payload cap: 413 after the request was counted, from wire or JSON size", async () => {
  for (const body of ["x".repeat(1001), JSON.stringify({ pad: "y".repeat(995) })]) {
    const { rpc, c } = setup();
    const r = await c.handle(post("chunk", body));
    assertEquals(r.status, 413);
    assertEquals(await r.json(), { status: "too_large" });
    assertEquals(rpc.calls.map((x) => x.fn), ["gate"]);
  }
  const { rpc, c } = setup();
  const z = new Uint8Array(await new Response(new Blob([JSON.stringify({ pad: "z".repeat(6000) })]).stream()
    .pipeThrough(new CompressionStream("gzip"))).arrayBuffer());
  assert(z.byteLength < 1000);
  const r = await c.handle(post("chunk", z, { "content-encoding": "gzip" }));
  assertEquals(r.status, 413, "small on the wire, over the JSON cap after gunzip");
  assertEquals(rpc.calls.map((x) => x.fn), ["gate"]);
});

Deno.test("a body that is not a clean JSON object: 422 schema, counted, no RPC", async () => {
  for (const body of ["not json", "[1,2]", '{"a":"\\u0000"}', new Uint8Array([0x1f, 0x8b, 1, 2, 3])]) {
    const { rpc, c } = setup();
    const r = await c.handle(post("finish", body));
    assertEquals(r.status, 422);
    assertEquals(await r.json(), { status: "invalid", check: "schema" });
    assertEquals(rpc.calls.map((x) => x.fn), ["gate"]);
  }
});

Deno.test("routes, methods and unknown paths", async () => {
  const { rpc, c } = setup();
  assertEquals((await c.handle(post("finish", "{}"))).status, 200);
  assertEquals((await c.handle(post("delete", "{}"))).status, 200);
  assertEquals((await c.handle(post("chunk", null, {}, "GET"))).status, 405);
  assertEquals((await c.handle(post("upload", "{}"))).status, 404);
  assertEquals((await c.handle(new Request("http://fn/ingest/v1/chunk/../finish", { method: "POST", body: "{}" }))).status, 200);
  assertEquals(rpc.calls.map((x) => x.fn), ["gate", "finish", "gate", "delete", "gate", "finish"]);
});

Deno.test("delete route: CORS for the site origin only, preflight", async () => {
  const { c } = setup();
  const ok = await c.handle(post("delete", null, { origin: "https://site.example" }, "OPTIONS"));
  assertEquals(ok.status, 204);
  assertEquals(ok.headers.get("access-control-allow-origin"), "https://site.example");
  assert(ok.headers.get("access-control-allow-headers")!.includes("content-encoding"));
  const bad = await c.handle(post("delete", null, { origin: "https://evil.example" }, "OPTIONS"));
  assertEquals(bad.status, 403);
  assertEquals(bad.headers.get("access-control-allow-origin"), null);
  const r = await c.handle(post("delete", "{}", { origin: "https://site.example" }));
  assertEquals(r.headers.get("access-control-allow-origin"), "https://site.example");
  const chunkPreflight = await c.handle(post("chunk", null, { origin: "https://site.example" }, "OPTIONS"));
  assertEquals(chunkPreflight.status, 405);
  assertEquals(chunkPreflight.headers.get("access-control-allow-origin"), null);
});

Deno.test("database unreachable: 503 with Retry-After, log line holds no request value", async () => {
  const { rpc, logs, c } = setup();
  rpc.fail = true;
  const r = await c.handle(post("chunk", chunk));
  assertEquals(r.status, 503);
  assertEquals(r.headers.get("retry-after"), "300");
  assertEquals(logs.length, 1);
  assert(!logs[0].includes(RIDE) && !logs[0].includes("203.0.113.5"), logs[0]);
});

Deno.test("test hooks: only with the right token; files and by reported then", async () => {
  const { rpc, c } = setup();
  const h = { "x-rm-test-addr": "198.51.100.1", "x-rm-test-attested": "1", "x-rm-test-gzip-bytes": "77" };
  await c.handle(post("chunk", chunk, { ...h, "x-rm-test-token": "wrong".repeat(6) }));
  assertEquals((rpc.calls[1].args as unknown[]).slice(2), [false, chunk.length]);
  const r = await c.handle(post("delete", "{}", { ...h, "x-rm-test-token": TOKEN }));
  assertEquals(r.headers.get("x-rm-test-by"), "rpc");
  assertEquals(JSON.parse(r.headers.get("x-rm-test-files")!), { remove: ["archive", "staged"] });
  await c.handle(post("chunk", chunk, { ...h, "x-rm-test-token": TOKEN }));
  assertEquals((rpc.calls[5].args as unknown[]).slice(2), [true, 77]);
  // the hooked address gives another key than the header address
  const k1 = (rpc.calls[1].args[1] as Uint8Array).join();
  const k2 = (rpc.calls[5].args[1] as Uint8Array).join();
  assert(k1 !== k2);
});

Deno.test("no address header: one shared key, not an error", async () => {
  const { rpc, c } = setup();
  const r = await c.handle(new Request("http://fn/ingest/v1/finish", { method: "POST", body: "{}" }));
  assertEquals(r.status, 200);
  assertEquals((rpc.calls[0].args[0] as Uint8Array).byteLength, 32);
});

Deno.test("config: hook token refused against a hosted project, secret required", () => {
  const env = (m: Record<string, string>) => (k: string) => m[k];
  const base = { SUPABASE_URL: "http://kong:8000", SUPABASE_SERVICE_ROLE_KEY: "k", RM_LIMITER_SECRET: "s".repeat(40) };
  assertEquals(loadConfig(env({ ...base, RM_TEST_HOOK_TOKEN: TOKEN })).testHookToken, TOKEN);
  assertThrows(() => loadConfig(env({ ...base, SUPABASE_URL: "https://abc.supabase.co", RM_TEST_HOOK_TOKEN: TOKEN })), ConfigError);
  assertThrows(() => loadConfig(env({ ...base, RM_LIMITER_SECRET: "short" })), ConfigError);
  assertThrows(() => loadConfig(env({ SUPABASE_URL: "http://kong:8000", RM_LIMITER_SECRET: "s".repeat(40) })), ConfigError);
  assertEquals(loadConfig(env(base)).testHookToken, null);
});
