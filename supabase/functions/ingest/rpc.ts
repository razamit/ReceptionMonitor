// Every database call of the ingest function, in one place. The RPCs live in schema
// `rpc` (decision 22) and run as service_role through the Data API (PostgREST).
// W06 owns ingest_chunk, finish_ride and delete_ride; W07 adds gate_request.
//
// Each RPC answers {"http", "body"} and may add "files" (W06): which Storage objects
// the ride now has or lost. The function hands that to the caller unchanged.

import { hex } from "./address.ts";

export interface RpcAnswer {
  http: number;
  body: Record<string, unknown>;
  files?: { write?: string[]; remove?: string[] };
}

export interface PayloadCaps {
  max_chunk_gzip_bytes: number;
  max_chunk_json_bytes: number;
}

/** gate_request: either the request is admitted (with the payload caps of app.config)
 * or refused with its 429 answer. */
export type GateAnswer = { admitted: true; caps: PayloadCaps } | { admitted: false; answer: RpcAnswer };

export interface IngestRpc {
  gateRequest(addrKey: Uint8Array, attested: boolean): Promise<GateAnswer>;
  ingestChunk(body: unknown, addrKey: Uint8Array, attested: boolean, gzipBytes: number): Promise<RpcAnswer>;
  finishRide(body: unknown): Promise<RpcAnswer>;
  deleteRide(body: unknown): Promise<RpcAnswer>;
}

/** The database could not be reached or answered with an error. Carries no detail of
 * the request, so it can be logged. */
export class RpcUnavailable extends Error {
  constructor(public readonly fn: string, public readonly reason: string) {
    super(`rpc ${fn} unavailable: ${reason}`);
  }
}

const TIMEOUT_MS = 15000;

function bytea(b: Uint8Array): string {
  return "\\x" + hex(b);
}

function isAnswer(v: unknown): v is RpcAnswer {
  if (v === null || typeof v !== "object") return false;
  const a = v as Record<string, unknown>;
  return Number.isInteger(a.http) && a.body !== null && typeof a.body === "object";
}

export class PostgrestRpc implements IngestRpc {
  constructor(private readonly apiUrl: string, private readonly serviceKey: string,
    private readonly fetchFn: typeof fetch = fetch) {}

  private async call(fn: string, args: Record<string, unknown>): Promise<unknown> {
    let res: Response;
    try {
      res = await this.fetchFn(`${this.apiUrl}/rest/v1/rpc/${fn}`, {
        method: "POST",
        headers: {
          "apikey": this.serviceKey,
          "authorization": `Bearer ${this.serviceKey}`,
          "content-type": "application/json",
          "content-profile": "rpc",
          "accept": "application/json",
        },
        body: JSON.stringify(args),
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
    } catch (e) {
      throw new RpcUnavailable(fn, e instanceof Error ? e.name : "fetch");
    }
    const text = await res.text();
    if (!res.ok) throw new RpcUnavailable(fn, `http ${res.status}`);
    try {
      return JSON.parse(text);
    } catch {
      throw new RpcUnavailable(fn, "bad json");
    }
  }

  private async answer(fn: string, args: Record<string, unknown>): Promise<RpcAnswer> {
    const v = await this.call(fn, args);
    if (!isAnswer(v)) throw new RpcUnavailable(fn, "bad answer");
    return v;
  }

  async gateRequest(addrKey: Uint8Array, attested: boolean): Promise<GateAnswer> {
    const v = await this.call("gate_request", { p_addr_key: bytea(addrKey), p_attested: attested });
    if (isAnswer(v)) return { admitted: false, answer: v };
    const caps = (v as { payload?: PayloadCaps } | null)?.payload;
    if (!caps || !Number.isInteger(caps.max_chunk_gzip_bytes) || !Number.isInteger(caps.max_chunk_json_bytes)) {
      throw new RpcUnavailable("gate_request", "bad answer");
    }
    return { admitted: true, caps };
  }

  ingestChunk(body: unknown, addrKey: Uint8Array, attested: boolean, gzipBytes: number) {
    return this.answer("ingest_chunk", {
      body,
      p_addr_key: bytea(addrKey),
      p_attested: attested,
      p_gzip_bytes: gzipBytes,
    });
  }

  finishRide(body: unknown) {
    return this.answer("finish_ride", { body });
  }

  deleteRide(body: unknown) {
    return this.answer("delete_ride", { body });
  }
}
