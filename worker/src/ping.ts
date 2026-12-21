// GET /ping: 204 with the network group of the ASN that carried the request and
// the Cloudflare site that answered. The app times request to response.
import { asnGroup } from "./asn-groups";
import { empty, methodNotAllowed } from "./responses";

const COLO_PATTERN = /^[A-Z]{3}$/;

export function handlePing(request: Request): Response {
  if (request.method !== "GET") return methodNotAllowed("GET");
  const cf = (request as { cf?: { asn?: unknown; colo?: unknown } }).cf;
  const colo = typeof cf?.colo === "string" && COLO_PATTERN.test(cf.colo) ? cf.colo : "unknown";
  return empty(204, { "X-Asn-Group": asnGroup(cf?.asn), "X-Colo": colo });
}
