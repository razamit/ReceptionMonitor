// Reading a request body with a streamed size cap (threat T4, decompression bombs).
//
// The wire bytes are counted while they arrive and reading stops at the wire ceiling.
// A gzip body (detected by its magic bytes, whatever the headers say) is fed to the
// decompressor in small slices, and its output is counted the same way, so a bomb never
// expands far past the JSON ceiling in memory. The exact caps of app.config are applied
// later (gate.ts); the ceilings here only bound the work.

export interface BodyRead {
  /** Bytes on the wire, exact up to the wire ceiling. */
  wireBytes: number;
  /** Bytes after gunzip (or the wire bytes for a plain body), exact up to the JSON ceiling. */
  jsonBytes: number;
  /** A ceiling was passed; the sizes then are lower bounds. */
  overCeiling: boolean;
  /** The decoded text, when it was read completely and decoded cleanly. */
  text: string | null;
  /** The body was gzip but not valid gzip, or not valid UTF-8. */
  malformed: boolean;
  /** The body started with the gzip magic bytes. */
  gzip: boolean;
}

const SLICE = 4096;

async function readWire(stream: ReadableStream<Uint8Array> | null, ceiling: number) {
  const parts: Uint8Array[] = [];
  let n = 0;
  if (!stream) return { bytes: new Uint8Array(0), n, over: false };
  const reader = stream.getReader();
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      n += value.byteLength;
      if (n > ceiling) {
        await reader.cancel().catch(() => {});
        return { bytes: new Uint8Array(0), n, over: true };
      }
      parts.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(n);
  let o = 0;
  for (const p of parts) {
    bytes.set(p, o);
    o += p.byteLength;
  }
  return { bytes, n, over: false };
}

function slices(bytes: Uint8Array): ReadableStream<BufferSource> {
  let o = 0;
  return new ReadableStream<BufferSource>({
    pull(c) {
      if (o >= bytes.byteLength) {
        c.close();
        return;
      }
      c.enqueue(bytes.slice(o, o + SLICE));
      o += SLICE;
    },
  }, { highWaterMark: 1 });
}

async function gunzip(bytes: Uint8Array, ceiling: number) {
  const out: Uint8Array[] = [];
  let n = 0;
  const reader = slices(bytes).pipeThrough(new DecompressionStream("gzip")).getReader();
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      n += value.byteLength;
      if (n > ceiling) {
        await reader.cancel().catch(() => {});
        return { bytes: null, n, over: true, bad: false };
      }
      out.push(value);
    }
  } catch {
    return { bytes: null, n, over: false, bad: true };
  }
  const all = new Uint8Array(n);
  let o = 0;
  for (const p of out) {
    all.set(p, o);
    o += p.byteLength;
  }
  return { bytes: all, n, over: false, bad: false };
}

export function isGzip(bytes: Uint8Array): boolean {
  return bytes.byteLength >= 2 && bytes[0] === 0x1f && bytes[1] === 0x8b;
}

export async function readBody(
  stream: ReadableStream<Uint8Array> | null,
  wireCeiling: number,
  jsonCeiling: number,
): Promise<BodyRead> {
  const wire = await readWire(stream, wireCeiling);
  if (wire.over) {
    return { wireBytes: wire.n, jsonBytes: 0, overCeiling: true, text: null, malformed: false, gzip: false };
  }
  const gzip = isGzip(wire.bytes);
  let plain: Uint8Array | null = wire.bytes;
  let jsonBytes = wire.n;
  if (gzip) {
    const z = await gunzip(wire.bytes, jsonCeiling);
    jsonBytes = z.n;
    if (z.over) {
      return { wireBytes: wire.n, jsonBytes, overCeiling: true, text: null, malformed: false, gzip };
    }
    if (z.bad) return { wireBytes: wire.n, jsonBytes, overCeiling: false, text: null, malformed: true, gzip };
    plain = z.bytes;
  } else if (jsonBytes > jsonCeiling) {
    return { wireBytes: wire.n, jsonBytes, overCeiling: true, text: null, malformed: false, gzip };
  }
  try {
    const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: false }).decode(plain!);
    return { wireBytes: wire.n, jsonBytes, overCeiling: false, text, malformed: false, gzip };
  } catch {
    return { wireBytes: wire.n, jsonBytes, overCeiling: false, text: null, malformed: true, gzip };
  }
}

const MAX_DEPTH = 16;

/** A string the database's jsonb refuses (NUL, lone surrogates). Its error would quote
 * the payload into the Postgres log, so such bodies never reach an RPC. */
function badString(s: string): boolean {
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c === 0) return true;
    if (c >= 0xd800 && c <= 0xdbff) {
      const d = s.charCodeAt(i + 1);
      if (!(d >= 0xdc00 && d <= 0xdfff)) return true;
      i++;
    } else if (c >= 0xdc00 && c <= 0xdfff) return true;
  }
  return false;
}

function clean(v: unknown, depth: number): boolean {
  if (depth > MAX_DEPTH) return false;
  if (typeof v === "string") return !badString(v);
  if (typeof v === "number") return Number.isFinite(v);
  if (v === null || typeof v === "boolean") return true;
  if (Array.isArray(v)) return v.every((x) => clean(x, depth + 1));
  if (typeof v === "object") {
    for (const [k, x] of Object.entries(v as Record<string, unknown>)) {
      if (badString(k) || !clean(x, depth + 1)) return false;
    }
    return true;
  }
  return false;
}

/** A parsed body and the numbers in it that were written with a fraction or an exponent. */
export interface ParsedBody {
  value: Record<string, unknown>;
  /** True when holder[key] is a number whose literal is not a plain integer. */
  notIntegerLiteral(holder: object, key: string | number): boolean;
}

const INTEGER_LITERAL = /^-?(0|[1-9][0-9]*)$/;

/** JSON.parse hands the reviver the source text of each value (ES2025). Without it the
 * integer literal check cannot work; index.ts refuses to start then. */
export const SOURCE_TEXT_ACCESS = (() => {
  let ok = false;
  JSON.parse('{"a":1.0}', function (k, v, c?: { source?: string }) {
    if (k === "a") ok = c?.source === "1.0";
    return v;
  });
  return ok;
})();

/** Parses a body that must be a JSON object the database can store. Null otherwise. */
export function parseObject(text: string): ParsedBody | null {
  const marked = new WeakMap<object, Set<string>>();
  let v: unknown;
  try {
    v = JSON.parse(text, function (this: object, k: string, val: unknown, c?: { source?: string }) {
      if (typeof val === "number" && !(c?.source !== undefined && INTEGER_LITERAL.test(c.source))) {
        let set = marked.get(this);
        if (!set) marked.set(this, set = new Set());
        set.add(k);
      }
      return val;
    });
  } catch {
    return null;
  }
  if (v === null || typeof v !== "object" || Array.isArray(v)) return null;
  if (!clean(v, 0)) return null;
  return {
    value: v as Record<string, unknown>,
    notIntegerLiteral: (holder, key) => marked.get(holder)?.has(String(key)) ?? false,
  };
}
