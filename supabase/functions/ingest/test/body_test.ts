import { assert, assertEquals } from "jsr:@std/assert@1";
import { parseObject, readBody } from "../body.ts";

const enc = new TextEncoder();

function stream(bytes: Uint8Array, piece = 1000): ReadableStream<Uint8Array> {
  let o = 0;
  return new ReadableStream({
    pull(c) {
      if (o >= bytes.byteLength) return c.close();
      c.enqueue(bytes.slice(o, o + piece));
      o += piece;
    },
  });
}

async function gz(bytes: Uint8Array): Promise<Uint8Array> {
  const out = new Response(new Blob([bytes as Uint8Array<ArrayBuffer>]).stream().pipeThrough(new CompressionStream("gzip")));
  return new Uint8Array(await out.arrayBuffer());
}

Deno.test("plain and gzip bodies give the same text and both sizes", async () => {
  const raw = enc.encode(JSON.stringify({ a: "x".repeat(5000) }));
  const z = await gz(raw);
  const p = await readBody(stream(raw), 1e6, 1e6);
  const g = await readBody(stream(z), 1e6, 1e6);
  assertEquals(p.text, g.text);
  assertEquals([p.wireBytes, p.jsonBytes, p.gzip], [raw.byteLength, raw.byteLength, false]);
  assertEquals([g.wireBytes, g.jsonBytes, g.gzip], [z.byteLength, raw.byteLength, true]);
});

Deno.test("wire ceiling stops reading and keeps nothing", async () => {
  let pulled = 0;
  const big = new ReadableStream<Uint8Array>({
    pull(c) {
      pulled++;
      c.enqueue(new Uint8Array(65536));
    },
  });
  const r = await readBody(big, 100000, 1e6);
  assert(r.overCeiling);
  assertEquals(r.text, null);
  assert(pulled < 10, "the stream was cancelled early");
});

Deno.test("a gzip bomb stops near the JSON ceiling", async () => {
  const z = await gz(new Uint8Array(50 * 1024 * 1024));
  const r = await readBody(stream(z, 65536), 1e6, 600000);
  assert(r.overCeiling);
  assert(r.jsonBytes > 600000 && r.jsonBytes < 600000 + 8 * 1024 * 1024, String(r.jsonBytes));
  assertEquals(r.text, null);
});

Deno.test("bad gzip and bad UTF-8 are malformed", async () => {
  const z = await gz(enc.encode('{"a":1}'));
  const cut = z.slice(0, z.byteLength - 6);
  assert((await readBody(stream(cut), 1e6, 1e6)).malformed);
  assert((await readBody(stream(new Uint8Array([0x7b, 0xff, 0xfe, 0x7d])), 1e6, 1e6)).malformed);
  const corrupt = z.slice();
  corrupt[12] ^= 0xff;
  const c = await readBody(stream(corrupt), 1e6, 1e6);
  assert(c.malformed || c.text !== '{"a":1}');
});

Deno.test("parseObject accepts only clean JSON objects", () => {
  assertEquals(parseObject('{"a":[1,2,{"b":"c"}]}')?.value, { a: [1, 2, { b: "c" }] });
  for (const bad of ["[1]", "1", "null", '"s"', "{", '{"a":"\\u0000"}', '{"\\u0000":1}', '{"a":"\\ud800"}',
    '{"a":"\\udc00x"}', '{"a":1e400}', "[".repeat(5000) + "]".repeat(5000),
    '{"a":' + "[".repeat(20) + "]".repeat(20) + "}"]) {
    assertEquals(parseObject(bad), null, bad.slice(0, 30));
  }
  assertEquals(parseObject('{"a":"\\ud83d\\ude00"}')?.value, { a: "\u{1F600}" });
  const p = parseObject('{"i":146,"f":146.0,"e":1.46e2,"n":-0,"arr":[1,2.0]}')!;
  assertEquals([p.notIntegerLiteral(p.value, "i"), p.notIntegerLiteral(p.value, "f"), p.notIntegerLiteral(p.value, "e"),
    p.notIntegerLiteral(p.value, "n")], [false, true, true, false]);
  const arr = p.value.arr as number[];
  assertEquals([p.notIntegerLiteral(arr, 0), p.notIntegerLiteral(arr, 1)], [false, true]);
});
