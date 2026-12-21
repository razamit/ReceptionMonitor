// Small response builders. Every response is empty and uncacheable, and none of
// them echoes anything from the request.

const BASE_HEADERS: Record<string, string> = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
};

export function empty(status: number, extra: Record<string, string> = {}): Response {
  return new Response(null, { status, headers: { ...BASE_HEADERS, ...extra } });
}

export function methodNotAllowed(allow: string): Response {
  return empty(405, { Allow: allow });
}
