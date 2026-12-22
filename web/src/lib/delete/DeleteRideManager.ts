// Deletion form logic (plan section 4): checks the ride ID and deletion code, then posts
// them straight to the ingest delete call, POST <ingest base>/ingest/v1/delete
// (schema/v1/delete.schema.json). Nothing goes through Netlify; the code is never
// stored, logged or put in a URL.
import { isRideId } from '../data/ride.ts';
import { resolveSiteEnv } from '../site/buildEnv.mjs';

/** schema/v1/common.schema.json ride_secret: 32 bytes, base64url, no padding. */
const SECRET = /^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$/;

export type DeleteInputError = 'bad_id' | 'bad_code';

export type DeleteResult =
  | { kind: 'deleted' }
  | { kind: 'wrong_code' }
  | { kind: 'busy'; retryAfterS: number | null }
  | { kind: 'upgrade' }
  | { kind: 'not_found' }
  | { kind: 'rejected'; status: number }
  | { kind: 'failed'; status: number | null };

export type PostFn = (url: string, init: { method: 'POST'; headers: Record<string, string>; body: BodyInit }) => Promise<{
  status: number;
  json(): Promise<unknown>;
}>;

/** Spaces, line breaks and quotes are dropped: people paste these from notes and chats. */
export function cleanInput(raw: string): string {
  return raw.replace(/[\s"'`]/g, '');
}

export function checkInput(rideId: string, code: string): DeleteInputError[] {
  const errors: DeleteInputError[] = [];
  if (!isRideId(rideId)) errors.push('bad_id');
  if (!SECRET.test(code)) errors.push('bad_code');
  return errors;
}

export function deleteUrl(ingestBase: string): string {
  return `${ingestBase.replace(/\/+$/, '')}/ingest/v1/delete`;
}

/** Gzip as the ingest calls expect (plan section 2), when the browser can. */
export async function encodeBody(json: string): Promise<{ body: BodyInit; gzip: boolean }> {
  if (typeof CompressionStream === 'undefined') return { body: json, gzip: false };
  const stream = new Blob([json]).stream().pipeThrough(new CompressionStream('gzip'));
  return { body: await new Response(stream).arrayBuffer(), gzip: true };
}

/** Maps the response codes of schema/v1/response.schema.json to what the form says. */
export async function readResult(res: { status: number; json(): Promise<unknown> }): Promise<DeleteResult> {
  const body = (await res.json().catch(() => null)) as { status?: string; retry_after_s?: number } | null;
  if (res.status === 200 && body?.status === 'deleted') return { kind: 'deleted' };
  // 410: the ride was already deleted. The call itself answers 200 then, but treat both alike.
  if (res.status === 410) return { kind: 'deleted' };
  if (res.status === 403) return { kind: 'wrong_code' };
  if (res.status === 429 || res.status === 503) {
    const s = typeof body?.retry_after_s === 'number' ? body.retry_after_s : null;
    return { kind: 'busy', retryAfterS: s };
  }
  if (res.status === 426) return { kind: 'upgrade' };
  if (res.status === 404) return { kind: 'not_found' };
  // Other client errors (such as 422): the service answered, so the connection is fine.
  if (res.status >= 400 && res.status < 500) return { kind: 'rejected', status: res.status };
  return { kind: 'failed', status: res.status };
}

export class DeleteRideManager {
  constructor(private readonly ingestBase: string, private readonly post: PostFn = (u, i) => fetch(u, { ...i, credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store' })) {}

  async delete(rideId: string, code: string): Promise<DeleteResult> {
    const json = JSON.stringify({ ride_id: rideId, ride_secret: code });
    const { body, gzip } = await encodeBody(json);
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (gzip) headers['Content-Encoding'] = 'gzip';
    try {
      const res = await this.post(deleteUrl(this.ingestBase), { method: 'POST', headers, body });
      return await readResult(res);
    } catch {
      return { kind: 'failed', status: null };
    }
  }
}

/** PUBLIC_INGEST_BASE. Only a PUBLIC_FAKE_DATA=1 build falls back to the local Supabase stack. */
export function ingestBase(): string {
  const env = (import.meta.env ?? {}) as unknown as Record<string, string | undefined>;
  return resolveSiteEnv(env).ingestBase;
}
