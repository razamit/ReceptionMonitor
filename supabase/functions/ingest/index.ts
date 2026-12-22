// Supabase Edge Function `ingest`: the only write path of ReceptionMonitor (plan
// section 5). Routes: POST /ingest/v1/chunk, /ingest/v1/finish, /ingest/v1/delete.
// Deploy with --no-verify-jwt (config.jsonc, functions.ingest).

import { NoAttestation } from "./attestation.ts";
import { loadConfig } from "./config.ts";
import { IngestCoordinator } from "./coordinator.ts";
import { probe } from "./probe.ts";
import { PostgrestRpc } from "./rpc.ts";

const cfg = loadConfig((k) => Deno.env.get(k));
const coordinator = new IngestCoordinator(cfg, new PostgrestRpc(cfg.apiUrl, cfg.serviceKey), new NoAttestation());

Deno.serve((req) => probe(req, cfg) ?? coordinator.handle(req));
