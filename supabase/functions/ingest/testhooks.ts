// Test hooks for the local harness (tools/ingest_ref INTERFACE.md section 4, W07). Only
// active when RM_TEST_HOOK_TOKEN is set, which config.ts allows for local stacks only,
// and only for a request that carries the same token. A request without the token is
// handled exactly as in production.

export interface TestHooks {
  /** Address to use instead of the platform header. */
  addr?: string;
  /** Attestation verdict instead of the verifier's. */
  attested?: boolean;
  /** Archive charge passed to ingest_chunk instead of the wire size. */
  gzipBytes?: number;
  /** Unix seconds for the daily limiter key (the database has its own test clock). */
  now?: number;
}

function constantTimeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

export function readHooks(headers: Headers, token: string | null): TestHooks | null {
  if (token === null) return null;
  const given = headers.get("x-rm-test-token");
  if (given === null || !constantTimeEqual(given, token)) return null;
  const h: TestHooks = {};
  const addr = headers.get("x-rm-test-addr");
  if (addr) h.addr = addr;
  const att = headers.get("x-rm-test-attested");
  if (att !== null) h.attested = att === "1";
  const gz = headers.get("x-rm-test-gzip-bytes");
  if (gz !== null && /^\d+$/.test(gz)) h.gzipBytes = Number(gz);
  const now = headers.get("x-rm-test-now");
  if (now !== null && /^\d+$/.test(now)) h.now = Number(now);
  return h;
}
