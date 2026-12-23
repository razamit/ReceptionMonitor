# 0035: the RPC accepts test results that the contract refuses

Status: open. Found in the review of ticket 0027 (docs/reviews/T0027-review.md, finding 1).

## Symptom

`rpc.ingest_chunk` takes a sample with a latency and no `probe_ok`, and one with `down_kbps`
and no `down_bytes`. The JSON schema and the reference model refuse both.

## Evidence

2026-12-23, local stack, a ride of 66 samples whose sample 5 had the fields of the fixture
(its own time and position kept), all rolled back:

| Fixture (`schema/fixtures/v1/sample/invalid/`) | Chunk | Finish | In the statistics tables |
|---|---|---|---|
| `latency-without-probe-ok.json` | 200 `stored`, 66 samples | 200 `accepted`, then staged | `probe_count` 0, `latency_med` null: the latency is in no count and no median |
| `down-kbps-without-bytes.json` | 200 `stored`, 66 samples | 200 `accepted`, then staged | `down_kbps_med` of the ride is 18432.5, the value of that sample |
| `missing-rat.json`, for comparison | 422 `schema`, nothing stored | | |

The cause is the validator: pg_jsonschema 0.3.3 ignores `dependentRequired`, and
`schema/v1/sample.schema.json` states these rules with that keyword. For the radio group the
constraints on `app.samples` (ticket 0027) do the check instead. The test fields have none.

By reading, not tried: the other rules under the same keyword must pass too. These are
`probe_err`, `conn_reused` and `connect_ms` without `probe_ok`, `down_kbps` without `down_ms`,
and `up_kbps` without `up_bytes` or `up_ms`. No other schema in `schema/v1/` uses the keyword.

## Why it matters

The apps' own schema tests keep them from sending this, so it takes a faulty app or somebody
else's client. Then a speed without its size and duration reaches the public statistics,
where nobody can check it, and the public samples can hold a latency without a result. The
database and the model disagree, and no CI job shows it.

## Scope to decide

- Where: constraints on `app.samples`, as for the radio group, or a check in
  `app.chunk_check`. A constraint also covers other writers, but it answers after the
  admission limits. A check in `chunk_check` keeps the order of the model.
- Or write the rules in the contract with keywords that pg_jsonschema knows. Try them
  first. The radio group could then move there too.
- A refusal costs the whole ride (422, not retried), as for every schema error.
- A test that sends every invalid sample fixture through the RPC in CI would find the next
  keyword the validator does not know. See ticket 0034 for the harnesses that are not in CI.
