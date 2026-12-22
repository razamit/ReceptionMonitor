// Supabase Edge Function `ingest`: the only write path of ReceptionMonitor (plan
// section 5). Routes: POST /ingest/v1/chunk, /ingest/v1/finish, /ingest/v1/delete.
// Deploy with --no-verify-jwt (config.jsonc, functions.ingest).

import { NoAttestation } from "./attestation.ts";
import { SOURCE_TEXT_ACCESS } from "./body.ts";
import { loadConfig } from "./config.ts";
import { IngestCoordinator } from "./coordinator.ts";
import { probe } from "./probe.ts";
import { PostgrestRpc } from "./rpc.ts";

// Fail closed: without JSON source text access the integer literal check cannot run.
if (!SOURCE_TEXT_ACCESS) throw new Error("ingest: JSON.parse source text access is missing");
const cfg = loadConfig((k) => Deno.env.get(k));
const coordinator = new IngestCoordinator(cfg, new PostgrestRpc(cfg.apiUrl, cfg.serviceKey), new NoAttestation());

Deno.serve((req) => probe(req, cfg) ?? coordinator.handle(req));
