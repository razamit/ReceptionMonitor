// The limiter's address key (plan section 5): an HMAC of the IPv4 address or of the
// IPv6 /64, never the address itself.
//
// The address is read from a header that the platform's proxy writes. For a comma list
// such as X-Forwarded-For, the entry is counted from the right: each proxy appends the
// address it saw, so the entries a client sends itself stay on the left and cannot move
// the chosen one. Which hop the hosted gateway uses is set by RM_ADDR_HOP_FROM_RIGHT.
//
// Key handling (ticket 0016): the master secret lives only in the function's environment.
// The day's key is HMAC(master, "rm-limiter-v1|" + Israel date), so keys differ per day
// and rows of one day cannot be joined with another day's. Nothing of the key is stored
// in the database, and the limiter rows themselves go within 48 hours (housekeeping).

const enc = new TextEncoder();

function parseIPv4(s: string): number[] | null {
  const m = s.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (!m) return null;
  const parts = m.slice(1).map(Number);
  if (parts.some((p, i) => p > 255 || (m[i + 1].length > 1 && m[i + 1][0] === "0"))) return null;
  return parts;
}

/** Eight 16 bit groups, or null. Accepts an embedded IPv4 tail and a zone id. */
function parseIPv6(input: string): number[] | null {
  let s = input.replace(/^\[|\]$/g, "");
  const pct = s.indexOf("%");
  if (pct >= 0) s = s.slice(0, pct);
  if (!/^[0-9a-fA-F:.]+$/.test(s)) return null;
  const lastColon = s.lastIndexOf(":");
  if (lastColon < 0) return null;
  if (s.slice(lastColon + 1).includes(".")) {
    const v4 = parseIPv4(s.slice(lastColon + 1));
    if (!v4) return null;
    const hi = ((v4[0] << 8) | v4[1]).toString(16), lo = ((v4[2] << 8) | v4[3]).toString(16);
    s = s.slice(0, lastColon + 1) + hi + ":" + lo;
  }
  const halves = s.split("::");
  if (halves.length > 2) return null;
  const toGroups = (h: string) => (h === "" ? [] : h.split(":"));
  const left = toGroups(halves[0]);
  const right = halves.length === 2 ? toGroups(halves[1]) : [];
  if ([...left, ...right].some((g) => !/^[0-9a-fA-F]{1,4}$/.test(g))) return null;
  const fill = 8 - left.length - right.length;
  if (halves.length === 2 ? fill < 1 : fill !== 0) return null;
  return [...left, ...Array(halves.length === 2 ? fill : 0).fill("0"), ...right].map((g) => parseInt(g, 16));
}

/** RFC 5952 text, as Python's ipaddress writes it. */
function formatIPv6(g: number[]): string {
  let best = -1, bestLen = 0;
  for (let i = 0; i < 8;) {
    if (g[i] !== 0) {
      i++;
      continue;
    }
    let j = i;
    while (j < 8 && g[j] === 0) j++;
    if (j - i > bestLen && j - i >= 2) {
      best = i;
      bestLen = j - i;
    }
    i = j;
  }
  const hex = g.map((x) => x.toString(16));
  if (best < 0) return hex.join(":");
  return hex.slice(0, best).join(":") + "::" + hex.slice(best + bestLen).join(":");
}

/** The address key text: the IPv4 address, or the IPv6 /64 such as "2001:db8::/64".
 * IPv4 mapped IPv6 addresses count as their IPv4 address. Null when not an address. */
export function addressKey(addr: string): string | null {
  const s = addr.trim();
  const v4 = parseIPv4(s);
  if (v4) return v4.join(".");
  const g = parseIPv6(s);
  if (!g) return null;
  if (g.slice(0, 5).every((x) => x === 0) && g[5] === 0xffff) {
    return [g[6] >> 8, g[6] & 255, g[7] >> 8, g[7] & 255].join(".");
  }
  return formatIPv6([...g.slice(0, 4), 0, 0, 0, 0]) + "/64";
}

/** The client address from the platform header, or null when it holds none. */
export function clientAddress(headers: Headers, header: string, hopFromRight: number): string | null {
  const raw = headers.get(header);
  if (!raw) return null;
  const list = raw.split(",").map((x) => x.trim()).filter(Boolean);
  const pick = list[list.length - 1 - hopFromRight];
  return pick ?? null;
}

/** Israel calendar date (YYYY-MM-DD) of a Unix time in seconds. */
export function israelDate(epochS: number): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Jerusalem",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(epochS * 1000));
}

async function hmac(key: Uint8Array, msg: string): Promise<Uint8Array> {
  const k = await crypto.subtle.importKey("raw", key as Uint8Array<ArrayBuffer>, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(msg)));
}

/** The 32 byte key hash passed to the RPCs as p_addr_key. */
export async function addressKeyHash(master: Uint8Array, keyText: string, epochS: number): Promise<Uint8Array> {
  const day = await hmac(master, "rm-limiter-v1|" + israelDate(epochS));
  return hmac(day, keyText);
}

export function hex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
