// Gateway probe for the local harness (W07 S1): what reaches the function of a body and
// of the address headers. Answers only a request with the test hook token, which exists
// on local stacks only (config.ts); otherwise returns null and the request goes on.

import { readBody, SOURCE_TEXT_ACCESS } from "./body.ts";
import type { IngestConfig } from "./config.ts";
import { readHooks } from "./testhooks.ts";

const SEEN = ["content-encoding", "content-length", "transfer-encoding", "x-forwarded-for", "x-real-ip",
  "cf-connecting-ip", "forwarded"];

export function probe(req: Request, cfg: IngestConfig): Promise<Response> | null {
  if (!new URL(req.url).pathname.endsWith("/ingest/v1/_probe")) return null;
  if (!readHooks(req.headers, cfg.testHookToken)) return null;
  return (async () => {
    const read = await readBody(req.body, cfg.readCeilingWireBytes, cfg.readCeilingJsonBytes);
    const headers: Record<string, string | null> = {};
    for (const h of SEEN) headers[h] = req.headers.get(h);
    return new Response(JSON.stringify({
      headers,
      first_bytes_gzip: read.gzip,
      wire_bytes: read.wireBytes,
      json_bytes: read.jsonBytes,
      over_ceiling: read.overCeiling,
      malformed: read.malformed,
      json_source_access: SOURCE_TEXT_ACCESS,
    }), { headers: { "content-type": "application/json" } });
  })();
}
