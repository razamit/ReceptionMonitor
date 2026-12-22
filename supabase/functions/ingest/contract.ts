// The parts of the W01 contract (schema/v1) the function checks itself, before any RPC
// call (defence in depth; the RPCs validate the whole body again). test/contract_test.ts
// derives every list and pattern here from the schema files and fails on drift.
//
// 1. The envelope of each call: ride_id, ride_secret and the call's counters. A body
//    without a valid envelope never reaches an RPC (W06 review: a chunk without
//    ride_secret slipped past the secret check). finish and delete bodies are checked
//    whole, since the envelope is all they hold.
// 2. Integer fields written with a fraction or an exponent (146.0, 1.46e2): JSON Schema
//    counts them as integers, Postgres casts refuse them. Refused here (422 schema).
//    Non-integral values (146.5) go on to the RPC, which refuses them as the model does.

export const RIDE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
export const RIDE_SECRET = /^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$/;

/** Required keys of each call besides ride_id and ride_secret, with integer bounds. */
export const COUNTERS: Record<"chunk" | "finish" | "delete", Record<string, [number, number]>> = {
  chunk: { seq: [0, 7] },
  finish: { chunk_count: [1, 8], sample_count: [1, 3600] },
  delete: {},
};

/** Whether the schema allows keys other than the envelope (chunk: ride, samples). */
export const CLOSED_BODY = { chunk: false, finish: true, delete: true };

export const INTEGER_FIELDS = {
  chunk: ["seq"],
  finish: ["chunk_count", "sample_count"],
  delete: [] as string[],
  ride: ["schema_version", "filter_version", "consent_version", "duration_s", "sample_count",
    "test_bytes_down", "test_bytes_up"],
  sample: ["t_offset_s", "rsrp", "rsrq", "rssi", "sinr", "cqi", "timing_advance", "nr_ss_rsrp",
    "nr_ss_rsrq", "nr_ss_sinr", "pci", "tac", "arfcn", "band", "bandwidth_khz", "neighbour_count",
    "cell_info_age_ms", "cell_id", "down_bytes", "down_ms", "up_bytes", "up_ms", "battery_pct"],
};
