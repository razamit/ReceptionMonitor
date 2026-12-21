// POST /up: reads up to UPLOAD_LIMIT_BYTES of the body and discards it. Nothing is
// stored. A body over the limit is refused with 413, by its declared length when
// there is one, otherwise as soon as the count passes the limit.
import { empty, methodNotAllowed } from "./responses";

export const UPLOAD_LIMIT_BYTES = 1024 * 1024;

export async function handleUpload(request: Request): Promise<Response> {
  if (request.method !== "POST") return methodNotAllowed("POST");

  const declared = request.headers.get("Content-Length");
  if (declared !== null) {
    const length = Number(declared);
    if (!Number.isSafeInteger(length) || length < 0) return empty(400);
    if (length > UPLOAD_LIMIT_BYTES) return empty(413);
  }

  let received = 0;
  if (request.body !== null) {
    const reader = request.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      received += value.byteLength;
      if (received > UPLOAD_LIMIT_BYTES) {
        await reader.cancel();
        return empty(413);
      }
    }
  }
  return empty(204, { "X-Received-Bytes": String(received) });
}
