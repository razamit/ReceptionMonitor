# Ingest reference model: interface for W06, W07, W12, W21 and W24

The model in `tools/ingest_ref/` is the expected behaviour of the ingest RPCs (W06), the
ingest function (W07), the phone upload queues (W12, W21) and the staging and release
jobs (W24). No package ports it. Each package reads cases written by the model, either
the committed fixtures in `schema/fixtures/ingest/` or a stream from the CLI below, runs
its own code on the same inputs, and compares answers and final state.

Setup, once per checkout:

```
cd tools/ingest_ref
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

## 1. The Python interface

```python
from ingest_ref.model import Model

m = Model(cfg, now, gate=False)   # gate=True puts the function's limits in front (W07)
out = m.apply(event)              # a response, None, or {"released": n} for weekly
state = m.snapshot("rpc")         # or "http", "publication"
```

- `cfg` is the `app.config` table as a dict. The CLI header and `manifest.json` give the
  one the cases assume; limit and publication cases carry their own `config`.
- `now` is Unix seconds. The model has no wall clock: only `advance` moves it.
- `ingest_ref.concurrency.serial_orders(cfg, now, prefix, calls)` returns every serial
  order of a group of calls with its answers and final state, and
  `matching_order(...)` finds the one that equals an observed run.
- `ingest_ref.scripts.run_script(cfg, script)` runs a client queue script against the
  model as the fake server and returns what the phone must do.

### Events

Every event is a JSON object with `op`.

| op | Fields | Answer |
|---|---|---|
| `chunk` | `body`: the request body of `POST /ingest/v1/chunk`; `ctx` | response |
| `finish` | `body`: the body of `POST /ingest/v1/finish`; `ctx` | response |
| `delete` | `body`: the body of `POST /ingest/v1/delete`; `ctx` | response |
| `advance` | `s`: seconds to move the clock | None |
| `housekeeping` | | None: removes expired open rides, stubs and limiter windows |
| `measure` | `db_bytes`, `storage_bytes` (gate only) | None: the nightly size measurement for the breaker |
| `stage` | | None: nightly staging, and removal of deleted rides' public files |
| `nightly` | | None: `housekeeping` then `stage` |
| `weekly` | | `{"released": n}`: the weekly release |
| `set_config` | `key`, `value` | None: changes one `app.config` row |

`ctx` fields, read only with `gate=True` except `attested`:

| Field | Meaning |
|---|---|
| `addr` | client address as the function sees it; IPv6 is keyed by its /64 |
| `attested` | the attestation verifier's verdict for chunk 0 (true gives `trust = 2` when the header has a token) |
| `gzip_bytes`, `json_bytes` | request size on the wire and after gunzip, for the payload cap (413) |

A response is `{"http": code, "body": {...}}` with a body of
`schema/v1/response.schema.json`: `stored`, `duplicate`, `accepted`, `quarantined`,
`deleted` (200), `wrong_secret` (403), `unknown_ride` (404), `conflict` (409, with
`conflict`: `seq_content` or `ride_finished`), `gone` (410), `too_large` (413), `invalid`
(422, with `check`: `schema`, `limits`, `C1`, `C2` or `C3`), `upgrade_required` (426),
`rate_limited` (429) and `unavailable` (503), both with `retry_after_s`.

### Snapshot views

All three views share these keys:

| Key | Content |
|---|---|
| `now` | the model's clock |
| `rides` | `ride_id` -> `status` (`open`, `processed`, `quarantined`, `published`), `trust`, `received_date`, `chunks` (stored seqs), `samples` (stored sample count), `open_until`, `from_station`, `to_station`, `staged_on`, `publish_batch` |
| `stubs` | `ride_id` -> the check that made the stub |
| `tombstones` | `ride_id` -> `deleted_date`, `was_published`, `publish_batch` |
| `files` | `archive` and `staged`: sorted ride IDs that have a private file of that kind |
| `counters` | `"<Israel date>\|<counter>\|<trust class>"` -> count, the `app.ingest_counters` rows |

- `rpc`: the keys above.
- `http`: also `limits`: `requests` (`"<address key>|<hour start>"` -> admitted requests),
  `rides_day` (`"<address key>|<date>"` -> rides opened) and `breaker` (`open`,
  `attested_only` or `closed`). Only with `gate=True`.
- `publication`: also `public`: `rides` and `ride_files` (`ride_id` -> public ride
  record), `field_stats` (field -> value -> rounded ride count), `tombstones` (sorted
  IDs) and `releases` (`[{"batch", "rides"}]`).

The snapshot holds no hashes, secrets or sample values. Secret hashes, content hashes and
file bytes are not compared: a package checks those in its own unit tests.

## 2. Case formats

The fixtures and the CLI write the same case objects, described in
`schema/fixtures/ingest/README.md`.

- Event cases (`validation`, `sequences`, `limits`, `publication`): `start`, `events`,
  `final`, and for limits and publication their own `config`. Every event carries
  `expect`, the model's answer. A body sent before is written `{"body_of": i}`, the
  index of the event that first sent it; `ingest_gen.sequences.resolve` (or the CLI's
  `--resolve`) writes the body in full. An `oversize` chunk in a limit case has no body:
  send any body over the named cap.
- Validation cases add `mutation`, `outcome` (`accept`, `soft`, `hard`, `upgrade`),
  `check` and `quarantine` (the soft check reasons).
- Concurrency cases: `start`, `prefix` (events to apply first), `calls` (2 or 3 events
  to run at once), `outcomes` (every serial order: `order`, `responses` by call index,
  `final` in the `rpc` view) and `distinct_outcomes`.
- Client cases: `script` (`start`, `rides`, `faults`, `steps`, documented in
  `ingest_ref/scripts.py`) and `expected`: `exchanges` (every request in order:
  `run`, `step`, `ride`, `call`, `seq`, `attempt`, `fault`, `http`, `response`), `rides`
  (phone state per ride: `status`, `answer`, `reason`, `delete_pending`,
  `waiting_update`) and `server` (the `rpc` view).
- `sequences`, `limits` and `client` cases carry `tags`, the situations the case reached.

## 3. Streaming generated cases

```
.venv/bin/python -m ingest_gen.cli <kind> --count N --seed S [--offset K] [--resolve] [--no-header]
```

`kind` is `validation`, `sequences`, `limits`, `publication`, `client` or
`concurrency`. Output is JSON lines: first a header `{"header": true, "kind", "seed",
"offset", "count", "geom_version", "config"}`, then one case per line with a `case_id`
of `<kind>/<seed>/<index>`. Each case is seeded by its `case_id`, so case 7 of seed 3 is
the same in a run of 10 and a run of 10,000, and `--offset` splits a run into shards.
A failing case is reproduced alone with `--offset <index> --count 1`.

CI (plan section 5): 500 cases per kind on every run, with the run number as seed; 10,000
nightly, in shards of 500 with `--offset`, seed from the date. A failure report names
the `case_id`. Rough cost of generation: under 0.3 s a case for validation, sequences,
client and concurrency, about 0.7 s for limits and 1.7 s for publication.

## 4. How each package drives the model

### W06: the RPCs (S1 validation, S3 sequences and concurrency)

Run each event's body through `ingest_chunk`, `finish_ride` or `delete_ride` in a fresh
local database; `advance` sets the test clock, `housekeeping` calls the housekeeping
function. Compare every answer with `expect`, then read the tables and build the `rpc`
view: `app.rides` (status, trust, received date, open until, stations, staging fields),
`app.ride_chunks` (seqs and sample counts), `app.ride_stubs`, `app.deletions` (tombstones), the
archive and staged objects in Storage, and `app.ingest_counters`. For a rejected payload, also
check that no table, file or log holds any of its values. Concurrency: run `prefix`,
start the `calls` on separate connections at once, and pass when the observed answers
and state equal one of `outcomes`.

```python
for e in resolve(case["events"]):
    got = {"chunk": rpc.ingest_chunk, "finish": rpc.finish_ride,
           "delete": rpc.delete_ride}[e["op"]](e["body"]) if "body" in e else db.step(e)
    assert got == e.get("expect")
assert db.rpc_view() == case["final"]
```

### W07: the ingest function over HTTP (S2 sequences, S3 limits)

Sequences: the same cases as W06, sent as HTTP requests to the local function, compared
with the `rpc` view. Limits: `gate=True` cases; send each request from `ctx.addr` (the
`X-Forwarded-For` the local runtime trusts), with an attestation stub that answers
`ctx.attested`, and gzip bodies to the sizes in `ctx`. `measure` events write the
nightly size row. Compare answers, including `retry_after_s`, and the `http` view built
from `app.rate_limits` and the breaker state. The named test is
`limits/named-fill-unattested-share.json`.

```python
for e in resolve(case["events"]):
    if e["op"] == "chunk":
        got = http.post("/ingest/v1/chunk", e.get("body") or oversize(e), addr=e["ctx"]["addr"],
                        attest=e["ctx"]["attested"])
        assert got == e["expect"]
assert http_view(db) == case["final"]
```

### W12 (Android) and W21 (iOS): the upload queue (S2)

The real queue runs against a fake transport that replays `expected.exchanges`. Each
`run` step starts the queue from its persisted store; a `kill_*` fault ends the run as
the script says. The fake transport checks that each request matches the next exchange
(`ride`, `call`, `seq`) and answers with its `http` and `response`, or with a network
error for `network` and `lost`. Time comes from a test clock moved by `advance`;
`clock_jump` moves only the wall clock. After the script, the phone's state per ride must
equal `expected.rides`. The other plan properties (no chunk after a delete, only filter
output sent, a ride that met only 429, 503 or network errors still queued) are checked
on the same run.

```kotlin
val fake = ReplayTransport(case.expected.exchanges)
for (step in case.script.steps) driver.apply(step, queue, fake, clock)
assertEquals(case.expected.rides, queue.rides().map { it.toModelState() })
fake.assertAllUsed()
```

### W24: staging and release (S2 histories, S3 deletes)

Publication cases run on a local database and the jobs writing to a local folder:
uploads and deletes through the RPCs, `nightly` and `stage` run the nightly job,
`weekly` runs the weekly job, `set_config` writes `app.config`. After each `weekly`
event, the released count must equal `expect.released` and the public ride IDs and
tombstones must equal the case's `weekly` list. At the end, parse the written files into
the `public` part of the `publication` view and compare every field. Shuffle check: a
history re-timed with its `shuffle_seed` must give byte-identical files.

```python
for e in resolve(case["events"]):
    out = jobs.run(e)                      # RPC call, nightly, weekly or set_config
    assert out == e["expect"]
assert read_public_files(out_dir) == case["final"]["public"]
```

## 5. Model decisions the packages must follow

Where the plan is silent or conflicts, the model decides as below (also in
`docs/reports/W30.md`; a full review of W30 may change them).

1. Finish runs the whole-ride hard checks (C2 across chunks, last offset equals
   `duration_s`, C3 at the end) and can answer 422.
2. A replay (same `content_hash` as a stored ride) is quarantined; the copy keeps no hash.
3. Stubs answer 422 with the check of the first failure, so `app.ride_stubs` needs a
   `check` column. Delete on a stub answers 200 and changes nothing.
4. Expiry happens only in housekeeping: open rides and stubs go when `now >= open_until`
   or `expires_at`.
5. Versions (426) are checked at chunk 0 only, before the schema, when the field has the
   right type. Budgets, breaker and versions apply at chunk 0 only.
6. Hard checks from ticket 0001: Android fields in later chunks of an iOS ride and
   `lat`/`lon` beyond 5 decimals (schema); impossible `started_hour` dates, an offset
   other than Israel's and offsets above `duration_s` (C2).
7. C4 stop: consecutive steps under 0.5 m/s; speed by chord; progress by track path. C5
   asn: soft when more than half of the named asn groups differ from the ride's.
8. The summary cap counts come from `process_ride` (a callable in the model).
9. Limits: one rides-per-address counter for both classes; pressure per class; the
   request counter counts admitted requests; Retry-After runs to the next hour or the next
   Israel midnight.
10. Publication: the month of a batch is the month of its ISO week's Thursday; station
    pairs ignore direction; `publish_batch` is the run date minus 14 days.
11. Client: serial queue (deletes first, then rides in queue order); a delete call is owed
    only once a chunk was handed to the transport; give-up checks include rides waiting
    after 426; clock jumps change nothing.
12. Attestation: `trust = 2` needs the header token and the verifier's verdict in
    `ctx.attested`. The finish-time content hash re-check (W28) is not modelled.

## 6. Stability

Event names, snapshot keys and case formats change only with a new fixture set and a
note in `docs/reports/W30.md`. `make_fixtures --check` fails when the model's output
drifts from the committed fixtures.
