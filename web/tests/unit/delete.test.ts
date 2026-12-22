import { describe, expect, it } from 'vitest';
import { gunzipSync } from 'node:zlib';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { checkInput, cleanInput, DeleteRideManager, deleteUrl, readResult, type PostFn } from '../../src/lib/delete/DeleteRideManager.ts';
import { WEB } from './helpers.ts';

const ID = '3f2b6c1e-8a4d-4b7e-9c21-5d0e6f7a8b9c';
// Valid by schema/v1/common.schema.json: 42 chars then one of the allowed last chars.
const CODE = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJ-_0123w';
const res = (status: number, body: unknown) => ({ status, json: async () => body });

describe('deletion form input', () => {
  it('accepts a valid ID and code', () => {
    expect(checkInput(ID, CODE)).toEqual([]);
  });

  it('refuses a bad ID, an upper-case ID, and codes of the wrong length or last character', () => {
    expect(checkInput('nope', CODE)).toEqual(['bad_id']);
    expect(checkInput(ID.toUpperCase(), CODE)).toEqual(['bad_id']);
    expect(checkInput(ID, CODE.slice(1))).toEqual(['bad_code']);
    expect(checkInput(ID, `${CODE.slice(0, 42)}B`)).toEqual(['bad_code']);
    expect(checkInput(ID, `${CODE.slice(0, 42)}=`)).toEqual(['bad_code']);
  });

  it('matches the schema patterns in schema/v1/common.schema.json', () => {
    const common = JSON.parse(readFileSync(join(WEB, '..', 'schema', 'v1', 'common.schema.json'), 'utf8'));
    expect(new RegExp(common.$defs.ride_secret.pattern).test(CODE)).toBe(true);
    expect(new RegExp(common.$defs.ride_id.pattern).test(ID)).toBe(true);
  });

  it('drops spaces, line breaks and quotes from pasted values', () => {
    expect(cleanInput(` "${ID}"\n`)).toBe(ID);
  });

  it('builds the documented delete URL', () => {
    expect(deleteUrl('https://x.supabase.co/functions/v1/')).toBe('https://x.supabase.co/functions/v1/ingest/v1/delete');
  });
});

describe('deletion call', () => {
  it('posts gzip JSON with exactly ride_id and ride_secret, without credentials in the URL', async () => {
    const calls: { url: string; headers: Record<string, string>; body: BodyInit }[] = [];
    const post: PostFn = async (url, init) => {
      calls.push({ url, headers: init.headers, body: init.body });
      return res(200, { status: 'deleted' });
    };
    const out = await new DeleteRideManager('https://ingest.example', post).delete(ID, CODE);
    expect(out).toEqual({ kind: 'deleted' });
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe('https://ingest.example/ingest/v1/delete');
    expect(calls[0].url).not.toContain(ID);
    expect(calls[0].headers['Content-Encoding']).toBe('gzip');
    const json = JSON.parse(gunzipSync(Buffer.from(calls[0].body as ArrayBuffer)).toString('utf8'));
    expect(json).toEqual({ ride_id: ID, ride_secret: CODE });
  });

  it('maps every response of the response schema', async () => {
    expect(await readResult(res(200, { status: 'deleted' }))).toEqual({ kind: 'deleted' });
    expect(await readResult(res(410, { status: 'gone' }))).toEqual({ kind: 'deleted' });
    expect(await readResult(res(403, { status: 'wrong_secret' }))).toEqual({ kind: 'wrong_code' });
    expect(await readResult(res(429, { status: 'rate_limited', retry_after_s: 120 }))).toEqual({ kind: 'busy', retryAfterS: 120 });
    expect(await readResult(res(503, { status: 'unavailable', retry_after_s: 30 }))).toEqual({ kind: 'busy', retryAfterS: 30 });
    expect(await readResult(res(426, { status: 'upgrade_required' }))).toEqual({ kind: 'upgrade' });
    expect(await readResult(res(422, { status: 'invalid', check: 'schema' }))).toEqual({ kind: 'rejected', status: 422 });
    expect(await readResult(res(404, { status: 'not_found' }))).toEqual({ kind: 'not_found' });
    expect(await readResult(res(500, null))).toEqual({ kind: 'failed', status: 500 });
    // A 200 without the expected body is not taken as a deletion.
    expect(await readResult(res(200, { status: 'stored' }))).toEqual({ kind: 'failed', status: 200 });
  });

  it('reports a network error as failed', async () => {
    const post: PostFn = async () => { throw new TypeError('network'); };
    expect(await new DeleteRideManager('https://i', post).delete(ID, CODE)).toEqual({ kind: 'failed', status: null });
  });
});
