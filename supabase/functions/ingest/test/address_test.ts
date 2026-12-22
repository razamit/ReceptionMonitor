import { assertEquals } from "jsr:@std/assert@1";
import { addressKey, addressKeyHash, clientAddress, hex, israelDate } from "../address.ts";

const cases = JSON.parse(await Deno.readTextFile(new URL("./address_cases.json", import.meta.url)));

Deno.test("address key text equals Python ipaddress (IPv4, IPv6 /64, mapped IPv4, junk)", () => {
  for (const [addr, key] of cases.keys as [string, string | null][]) {
    assertEquals(addressKey(addr), key, addr);
  }
});

Deno.test("key hash equals the Python HMAC vector", async () => {
  const v = cases.hmac;
  // noon in Israel on that date
  const epoch = Date.parse(`${v.date}T10:00:00Z`) / 1000;
  const got = await addressKeyHash(new TextEncoder().encode(v.secret), v.key, epoch);
  assertEquals(hex(got), v.hex);
  assertEquals(got.byteLength, 32);
});

Deno.test("daily key: same address, other Israel day, other hash", async () => {
  const m = new TextEncoder().encode("x".repeat(40));
  const a = await addressKeyHash(m, "203.0.113.9", Date.parse("2027-03-26T20:59:00Z") / 1000);
  const b = await addressKeyHash(m, "203.0.113.9", Date.parse("2027-03-26T21:01:00Z") / 1000);
  assertEquals(israelDate(Date.parse("2027-03-26T20:59:00Z") / 1000), "2027-03-26");
  assertEquals(israelDate(Date.parse("2027-03-26T21:01:00Z") / 1000), "2027-03-27");
  assertEquals(hex(a) === hex(b), false);
});

Deno.test("client address is counted from the right, so client entries cannot move it", () => {
  const h = new Headers({ "x-forwarded-for": "6.6.6.6, 1.1.1.1 , 172.19.0.1" });
  assertEquals(clientAddress(h, "x-forwarded-for", 0), "172.19.0.1");
  assertEquals(clientAddress(h, "x-forwarded-for", 1), "1.1.1.1");
  assertEquals(clientAddress(h, "x-forwarded-for", 5), null);
  assertEquals(clientAddress(new Headers(), "x-forwarded-for", 0), null);
});
