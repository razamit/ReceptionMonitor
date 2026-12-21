import { SELF } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { route } from "../src/index";
import { UPLOAD_LIMIT_BYTES } from "../src/upload";
import { ASN_TO_GROUP, OTHER_GROUP } from "../src/asn-groups";
import operators from "../../schema/operators.json";

const BASE = "https://example.com";

function withCf(path: string, cf: Record<string, unknown>, init: RequestInit = {}): Request {
  return new Request(`${BASE}${path}`, { ...init, cf } as RequestInit);
}

function streamOf(totalBytes: number, chunkBytes = 64 * 1024): ReadableStream<Uint8Array> {
  let sent = 0;
  return new ReadableStream({
    pull(controller) {
      if (sent >= totalBytes) {
        controller.close();
        return;
      }
      const size = Math.min(chunkBytes, totalBytes - sent);
      sent += size;
      controller.enqueue(new Uint8Array(size));
    },
  });
}

describe("GET /ping", () => {
  it("answers 204 with no body and no caching", async () => {
    const res = await SELF.fetch(`${BASE}/ping`);
    expect(res.status).toBe(204);
    expect(await res.text()).toBe("");
    expect(res.headers.get("Cache-Control")).toBe("no-store");
    expect(res.headers.get("X-Asn-Group")).toBeTruthy();
    expect(res.headers.get("X-Colo")).toBeTruthy();
  });

  it("ignores a cache-busting query string", async () => {
    const res = await SELF.fetch(`${BASE}/ping?t=123`);
    expect(res.status).toBe(204);
  });

  it.each([
    [1680, "cellcom"],
    [12400, "partner_hot"],
    [9116, "partner_hot"],
    [16116, "pelephone"],
    [21450, "partner_hot"],
    [47956, "other"],
    [29310, "jawwal"],
    [13335, "other"],
  ])("maps ASN %i to %s", async (asn, group) => {
    const res = await route(withCf("/ping", { asn, colo: "TLV" }));
    expect(res.status).toBe(204);
    expect(res.headers.get("X-Asn-Group")).toBe(group);
    expect(res.headers.get("X-Colo")).toBe("TLV");
  });

  it("never returns the raw ASN", async () => {
    const res = await route(withCf("/ping", { asn: 1680, colo: "TLV" }));
    for (const [, value] of res.headers) expect(value).not.toContain("1680");
  });

  it.each([[undefined], ["1680"], [1680.5], [null]])("treats a missing or odd ASN %s as other", async (asn) => {
    const res = await route(withCf("/ping", { asn }));
    expect(res.headers.get("X-Asn-Group")).toBe("other");
  });

  it("does not pass an odd colo through", async () => {
    const res = await route(withCf("/ping", { asn: 1680, colo: "<script>" }));
    expect(res.headers.get("X-Colo")).toBe("unknown");
  });

  it.each(["POST", "PUT", "DELETE", "HEAD"])("refuses %s with 405", async (method) => {
    const res = await SELF.fetch(`${BASE}/ping`, { method });
    expect(res.status).toBe(405);
    expect(res.headers.get("Allow")).toBe("GET");
  });
});

describe("POST /up", () => {
  it("accepts and discards a 256 KB body", async () => {
    const res = await SELF.fetch(`${BASE}/up`, { method: "POST", body: new Uint8Array(256 * 1024) });
    expect(res.status).toBe(204);
    expect(res.headers.get("X-Received-Bytes")).toBe(String(256 * 1024));
    expect(await res.text()).toBe("");
  });

  it("accepts exactly the limit", async () => {
    const res = await SELF.fetch(`${BASE}/up`, { method: "POST", body: new Uint8Array(UPLOAD_LIMIT_BYTES) });
    expect(res.status).toBe(204);
    expect(res.headers.get("X-Received-Bytes")).toBe(String(UPLOAD_LIMIT_BYTES));
  });

  it("refuses a declared length over the limit with 413", async () => {
    const res = await SELF.fetch(`${BASE}/up`, { method: "POST", body: new Uint8Array(UPLOAD_LIMIT_BYTES + 1) });
    expect(res.status).toBe(413);
  });

  it("stops reading a streamed body once it passes the limit", async () => {
    const req = new Request(`${BASE}/up`, { method: "POST", body: streamOf(UPLOAD_LIMIT_BYTES + 100) });
    expect(req.headers.get("Content-Length")).toBeNull();
    const res = await route(req);
    expect(res.status).toBe(413);
  });

  it("counts a streamed body under the limit", async () => {
    const req = new Request(`${BASE}/up`, { method: "POST", body: streamOf(300_000) });
    const res = await route(req);
    expect(res.status).toBe(204);
    expect(res.headers.get("X-Received-Bytes")).toBe("300000");
  });

  it("accepts an empty body", async () => {
    const res = await SELF.fetch(`${BASE}/up`, { method: "POST" });
    expect(res.status).toBe(204);
    expect(res.headers.get("X-Received-Bytes")).toBe("0");
  });

  it.each(["abc", "1e3", "", "0x10", "-1"])("refuses a malformed Content-Length %j with 400", async (value) => {
    const req = new Request(`${BASE}/up`, { method: "POST", headers: { "Content-Length": value } });
    const res = await route(req);
    expect(res.status).toBe(400);
  });

  it.each(["GET", "PUT", "DELETE"])("refuses %s with 405", async (method) => {
    const res = await SELF.fetch(`${BASE}/up`, { method });
    expect(res.status).toBe(405);
    expect(res.headers.get("Allow")).toBe("POST");
  });
});

describe("fail closed", () => {
  it.each(["/", "/index.html", "/ping/", "/PING", "/up/x", "/admin", "/.env"])(
    "answers %s with an empty 404",
    async (path) => {
      const res = await SELF.fetch(`${BASE}${path}`);
      expect(res.status).toBe(404);
      expect(await res.text()).toBe("");
    },
  );

});

describe("ASN groups and the data contract", () => {
  it("uses only network groups that schema/operators.json defines", () => {
    const groups = new Set(Object.keys(operators.network_groups));
    expect(groups.has(OTHER_GROUP)).toBe(true);
    for (const [asn, group] of ASN_TO_GROUP) expect(groups.has(group), `ASN ${asn} -> ${group}`).toBe(true);
  });
});
