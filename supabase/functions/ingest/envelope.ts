// The function's own contract check (contract.ts), run after the payload cap and before
// any RPC. A body that fails it gets 422 schema and writes nothing (no stub: its ride ID
// is not trusted).

import type { ParsedBody } from "./body.ts";
import { CLOSED_BODY, COUNTERS, INTEGER_FIELDS, RIDE_ID, RIDE_SECRET } from "./contract.ts";

type Route = "chunk" | "finish" | "delete";

function integerIn(p: ParsedBody, holder: Record<string, unknown>, key: string, lo: number, hi: number): boolean {
  const v = holder[key];
  return typeof v === "number" && Number.isInteger(v) && !p.notIntegerLiteral(holder, key) && v >= lo && v <= hi;
}

function integerFieldsOk(p: ParsedBody, holder: unknown, fields: string[]): boolean {
  if (holder === null || typeof holder !== "object" || Array.isArray(holder)) return true;
  const h = holder as Record<string, unknown>;
  for (const f of fields) {
    const v = h[f];
    if (typeof v === "number" && Number.isInteger(v) && p.notIntegerLiteral(h, f)) return false;
  }
  return true;
}

export function envelopeOk(route: Route, p: ParsedBody): boolean {
  const b = p.value;
  if (typeof b.ride_id !== "string" || !RIDE_ID.test(b.ride_id)) return false;
  if (typeof b.ride_secret !== "string" || !RIDE_SECRET.test(b.ride_secret)) return false;
  const counters = COUNTERS[route];
  for (const [k, [lo, hi]] of Object.entries(counters)) {
    if (!integerIn(p, b, k, lo, hi)) return false;
  }
  if (CLOSED_BODY[route]) {
    const allowed = new Set(["ride_id", "ride_secret", ...Object.keys(counters)]);
    if (Object.keys(b).some((k) => !allowed.has(k))) return false;
  }
  if (route !== "chunk") return true;
  if (!integerFieldsOk(p, b.ride, INTEGER_FIELDS.ride)) return false;
  if (Array.isArray(b.samples)) {
    for (const s of b.samples) {
      if (!integerFieldsOk(p, s, INTEGER_FIELDS.sample)) return false;
    }
  }
  return true;
}
