// HTTP answers of the ingest function (schema/v1/response.schema.json). Bodies never
// echo a payload value or the ride ID. 429 and 503 carry Retry-After, mirrored in
// retry_after_s. The delete route also answers browsers from the website (ticket 0016).

import type { RpcAnswer } from "./rpc.ts";

const CODES: Record<string, number> = {
  stored: 200, duplicate: 200, accepted: 200, quarantined: 200, deleted: 200,
  wrong_secret: 403, unknown_ride: 404, conflict: 409, gone: 410, too_large: 413,
  invalid: 422, upgrade_required: 426, rate_limited: 429, unavailable: 503,
};

export function answer(status: string, extra: Record<string, unknown> = {}): RpcAnswer {
  return { http: CODES[status], body: { status, ...extra } };
}

export const TOO_LARGE = answer("too_large");
export const INVALID_SCHEMA = answer("invalid", { check: "schema" });
/** The database is unreachable: retry later, like the breaker. */
export const DB_UNAVAILABLE = answer("unavailable", { retry_after_s: 300 });

export function cors(origin: string | null, allowed: string[]): Record<string, string> {
  if (!origin || !allowed.includes(origin)) return {};
  return { "access-control-allow-origin": origin, "vary": "Origin" };
}

export function preflight(origin: string | null, allowed: string[]): Response {
  const h = cors(origin, allowed);
  if (!h["access-control-allow-origin"]) return new Response(null, { status: 403, headers: { "vary": "Origin" } });
  return new Response(null, {
    status: 204,
    headers: {
      ...h,
      "access-control-allow-methods": "POST",
      "access-control-allow-headers": "content-type, content-encoding",
      "access-control-max-age": "86400",
    },
  });
}

export function toResponse(a: RpcAnswer, extraHeaders: Record<string, string> = {}): Response {
  const headers: Record<string, string> = {
    "content-type": "application/json",
    "cache-control": "no-store",
    ...extraHeaders,
  };
  const retry = a.body["retry_after_s"];
  if ((a.http === 429 || a.http === 503) && Number.isInteger(retry)) headers["retry-after"] = String(retry);
  return new Response(JSON.stringify(a.body), { status: a.http, headers });
}

export function plain(status: number, headers: Record<string, string> = {}): Response {
  return new Response(null, { status, headers: { "cache-control": "no-store", ...headers } });
}
