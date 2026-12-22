// Settings of the ingest function, read once per isolate from its environment.
// Limits that the database owns (payload caps, the hour limit, budgets) live in
// app.config and reach the function through rpc.gate_request; only the hard read
// ceilings, secrets and wiring are here.

export interface IngestConfig {
  /** Base URL of the project's API, such as http://kong:8000 locally. */
  apiUrl: string;
  /** service_role key (or secret key). Never logged. */
  serviceKey: string;
  /** Master secret of the address limiter key. The daily key is derived from it. */
  limiterSecret: Uint8Array;
  /** Hard ceilings for reading a body, far above the app.config caps. */
  readCeilingWireBytes: number;
  readCeilingJsonBytes: number;
  /** Where the client address comes from (see address.ts). */
  addrHeader: string;
  /** Which entry of a comma list header, counted from the right (0 = rightmost). */
  addrHopFromRight: number;
  /** Website origins allowed to call the delete route from a browser. */
  siteOrigins: string[];
  /** Test hooks: a request carrying this token may set addr, attested, gzip size, clock. */
  testHookToken: string | null;
}

export class ConfigError extends Error {}

function required(env: (k: string) => string | undefined, key: string): string {
  const v = env(key);
  if (!v) throw new ConfigError(`missing ${key}`);
  return v;
}

function isLocalUrl(url: string): boolean {
  try {
    const h = new URL(url).hostname;
    return h === "kong" || h === "127.0.0.1" || h === "localhost" || h === "host.docker.internal";
  } catch {
    return false;
  }
}

export function loadConfig(env: (k: string) => string | undefined): IngestConfig {
  const apiUrl = required(env, "SUPABASE_URL");
  const serviceKey = env("RM_SERVICE_KEY") ?? required(env, "SUPABASE_SERVICE_ROLE_KEY");
  const secret = required(env, "RM_LIMITER_SECRET");
  if (secret.length < 32) throw new ConfigError("RM_LIMITER_SECRET must hold at least 32 characters");
  const hook = env("RM_TEST_HOOK_TOKEN") ?? null;
  // Test hooks can never be switched on against a hosted project.
  if (hook !== null && (hook.length < 24 || !isLocalUrl(apiUrl))) {
    throw new ConfigError("RM_TEST_HOOK_TOKEN is for local stacks only");
  }
  const int = (k: string, d: number) => {
    const v = env(k);
    const n = v === undefined ? d : Number(v);
    if (!Number.isInteger(n) || n < 0) throw new ConfigError(`bad ${k}`);
    return n;
  };
  return {
    apiUrl: apiUrl.replace(/\/+$/, ""),
    serviceKey,
    limiterSecret: new TextEncoder().encode(secret),
    readCeilingWireBytes: int("RM_READ_CEILING_WIRE_BYTES", 409600),
    readCeilingJsonBytes: int("RM_READ_CEILING_JSON_BYTES", 2457600),
    addrHeader: (env("RM_ADDR_HEADER") ?? "x-forwarded-for").toLowerCase(),
    addrHopFromRight: int("RM_ADDR_HOP_FROM_RIGHT", 0),
    siteOrigins: (env("RM_SITE_ORIGINS") ?? "").split(",").map((s) => s.trim()).filter(Boolean),
    testHookToken: hook,
  };
}
