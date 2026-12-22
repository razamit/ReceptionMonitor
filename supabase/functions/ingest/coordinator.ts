// The ingest function's request flow (plan section 5; tools/ingest_ref/ingest_ref/gate.py).
//
// Per request, in this order:
//   1. route and method; the website's CORS preflight on the delete route;
//   2. the address key: HMAC of the platform's client address (address.ts);
//   3. the body, read with streamed ceilings (body.ts), then parsed;
//   4. the attestation verdict (W28; false until then);
//   5. rpc.gate_request: the hourly request limit per address key, 429 to the next hour;
//   6. the payload cap of app.config: 413 on the wire size or the size after gunzip;
//   7. a body that is not a clean JSON object, or fails the function's own contract
//      check (envelope.ts: ride_id, ride_secret, counters, integer literals): 422
//      schema, no stub, no RPC call;
//   8. the W06 RPC for the route, as service_role. Admission of new rides (breaker, rides
//      per address, budgets) runs inside ingest_chunk, never here.
//
// Storage: the RPCs answer "files" (an archive after finish, removals after a delete).
// The function writes no Storage object. Plan section 13, item 13: archive files are
// written by the nightly batch job under random keys, so no object creation time sits
// beside a ride ID; the same job removes leftover files of deleted rides from the flags
// in app.deletions. The ride's rows stay in Postgres until then.
//
// Logging: nothing of a request (no address, ride ID or payload value) is logged. An
// unreachable database is logged with the RPC name and the error class only.

import { addressKey, addressKeyHash, clientAddress } from "./address.ts";
import type { AttestationVerifier } from "./attestation.ts";
import { parseObject, readBody } from "./body.ts";
import { envelopeOk } from "./envelope.ts";
import type { IngestConfig } from "./config.ts";
import { DB_UNAVAILABLE, INVALID_SCHEMA, TOO_LARGE, cors, plain, preflight, toResponse } from "./responses.ts";
import { type IngestRpc, type RpcAnswer, RpcUnavailable } from "./rpc.ts";
import { readHooks, type TestHooks } from "./testhooks.ts";

const ROUTE = /\/ingest\/v1\/(chunk|finish|delete)\/?$/;
/** Key text used when the platform header holds no address: such requests share one key. */
const NO_ADDRESS = "unknown";

export type Route = "chunk" | "finish" | "delete";

export class IngestCoordinator {
  constructor(
    private readonly cfg: IngestConfig,
    private readonly rpc: IngestRpc,
    private readonly verifier: AttestationVerifier,
    private readonly log: (line: string) => void = (l) => console.error(l),
  ) {}

  async handle(req: Request): Promise<Response> {
    const m = new URL(req.url).pathname.match(ROUTE);
    if (!m) return plain(404);
    const route = m[1] as Route;
    const origin = req.headers.get("origin");
    const corsHeaders = route === "delete" ? cors(origin, this.cfg.siteOrigins) : {};
    if (req.method === "OPTIONS" && route === "delete") return preflight(origin, this.cfg.siteOrigins);
    if (req.method !== "POST") return plain(405, { allow: "POST", ...corsHeaders });

    const hooks = readHooks(req.headers, this.cfg.testHookToken);
    try {
      const { answer, by } = await this.process(route, req, hooks);
      const extra: Record<string, string> = { ...corsHeaders };
      if (hooks) {
        extra["x-rm-test-by"] = by;
        if (answer.files) extra["x-rm-test-files"] = JSON.stringify(answer.files);
      }
      return toResponse({ http: answer.http, body: answer.body }, extra);
    } catch (e) {
      if (e instanceof RpcUnavailable) {
        this.log(`ingest: ${e.message}`);
        return toResponse(DB_UNAVAILABLE, corsHeaders);
      }
      this.log(`ingest: internal ${e instanceof Error ? e.name : "error"}`);
      return plain(500, corsHeaders);
    }
  }

  private async process(route: Route, req: Request, hooks: TestHooks | null): Promise<{ answer: RpcAnswer; by: string }> {
    const addr = hooks?.addr ?? clientAddress(req.headers, this.cfg.addrHeader, this.cfg.addrHopFromRight);
    const keyText = (addr && addressKey(addr)) ?? NO_ADDRESS;
    const now = hooks?.now ?? Math.floor(Date.now() / 1000);
    const addrKey = await addressKeyHash(this.cfg.limiterSecret, keyText, now);

    const read = await readBody(req.body, this.cfg.readCeilingWireBytes, this.cfg.readCeilingJsonBytes);
    const parsed = read.text !== null ? parseObject(read.text) : null;
    const body = parsed?.value ?? null;
    const attested = hooks?.attested ?? await this.verifier.verify(route, body);

    const gate = await this.rpc.gateRequest(addrKey, attested);
    if (!gate.admitted) return { answer: gate.answer, by: "function" };
    if (read.overCeiling || read.wireBytes > gate.caps.max_chunk_gzip_bytes ||
        read.jsonBytes > gate.caps.max_chunk_json_bytes) {
      return { answer: TOO_LARGE, by: "function" };
    }
    if (parsed === null || !envelopeOk(route, parsed)) return { answer: INVALID_SCHEMA, by: "function" };

    let answer: RpcAnswer;
    if (route === "chunk") {
      answer = await this.rpc.ingestChunk(parsed.value, addrKey, attested, hooks?.gzipBytes ?? read.wireBytes);
    } else if (route === "finish") {
      answer = await this.rpc.finishRide(parsed.value);
    } else {
      answer = await this.rpc.deleteRide(parsed.value);
    }
    return { answer, by: "rpc" };
  }
}
