// contract.ts must equal what schema/v1 says; this test fails when the schema changes.
import { assertEquals } from "jsr:@std/assert@1";
import { CLOSED_BODY, COUNTERS, INTEGER_FIELDS, RIDE_ID, RIDE_SECRET } from "../contract.ts";

const dir = new URL("../../../../schema/v1/", import.meta.url);
type S = Record<string, any>; // deno-lint-ignore no-explicit-any
const load = async (n: string): Promise<S> => JSON.parse(await Deno.readTextFile(new URL(`${n}.schema.json`, dir)));

const common = await load("common");
const schemas: Record<string, S> = {};
for (const n of ["chunk", "finish", "delete", "ride", "sample"]) schemas[n] = await load(n);

function integers(s: S): string[] {
  return Object.entries(s.properties as Record<string, S>)
    .filter(([, v]) => v.type === "integer" || Number.isInteger(v.const))
    .map(([k]) => k);
}

Deno.test("envelope patterns equal common.schema.json", () => {
  assertEquals(RIDE_ID.source, common.$defs.ride_id.pattern);
  assertEquals(RIDE_SECRET.source, common.$defs.ride_secret.pattern);
});

Deno.test("integer fields equal the schema", () => {
  for (const n of ["chunk", "finish", "delete", "ride", "sample"] as const) {
    assertEquals([...INTEGER_FIELDS[n]].sort(), integers(schemas[n]).sort(), n);
  }
});

Deno.test("counters and closed bodies equal the schema", () => {
  for (const n of ["chunk", "finish", "delete"] as const) {
    const s = schemas[n];
    const req = (s.required as string[]).filter((k) => k !== "ride_id" && k !== "ride_secret" && k !== "samples");
    assertEquals(Object.keys(COUNTERS[n]).sort(), req.sort(), n);
    for (const k of req) assertEquals(COUNTERS[n][k], [s.properties[k].minimum, s.properties[k].maximum], `${n}.${k}`);
    const others = Object.keys(s.properties).filter((k) => !["ride_id", "ride_secret", ...req].includes(k));
    assertEquals(CLOSED_BODY[n], others.length === 0 && s.additionalProperties === false, n);
  }
});
