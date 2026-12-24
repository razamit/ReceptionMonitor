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

m = Model(cfg, now, gate=False)   # gate=True puts the function's own checks in front (W07)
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

`ctx` fields:

| Field | Read by | Meaning |
|---|---|---|
| `addr` | ingest_chunk (admission), the function | client address as the function sees it; the address key is the IPv4 address or the IPv6 /64. A chunk without `addr` is keyed `ride:<ride_id>`, so each ride counts alone |
| `attested` | ingest_chunk | the attestation verifier's verdict for chunk 0 (true gives `trust = 2` when the header has a token) |
| `gzip_bytes` | ingest_chunk, the function | request size on the wire: charged as archive bytes for every stored chunk, and checked against the payload cap. 0 when absent |
| `json_bytes` | the function | request size after gunzip, for the payload cap (413) |

### Who owns which check (W06 and W07)

The ingest function (W07, `gate.py`) owns, before every call and in this order:

1. the hourly request limit per address key: 429 with `retry_after_s` to the next hour,
   one `limit_refused` counter row;
2. the payload cap: 413 when `gzip_bytes` or `json_bytes` passes its cap, no counter;
3. what the model does not compute: gunzip and JSON parsing, the HMAC of the address
   key, and the attestation verifier.

A call the function refuses never reaches an RPC. The function never checks the
breaker, rides per address or the budgets itself. It then calls:

| RPC (W06) | Inputs from the function |
|---|---|
| `ingest_chunk` | `body`, `p_addr_key` (HMAC of the address key), `p_attested` (verifier verdict, boolean), `p_gzip_bytes` (wire size) |
| `finish_ride` | `body` |
| `delete_ride` | `body` |

`ingest_chunk` (W06, `server.py` with `admission.py`) owns everything else, in one
transaction, in the order of the `server.py` docstring: envelope, tombstone, stub,
secret, duplicate and conflict, `seq` above 0 without a ride, versions (426), the hard
checks (422 and a stub), then admission for a new ride only: breaker (503), rides per
address today (429), daily budgets with the attested share and pressure (429), each
with `retry_after_s` to the next Israel midnight. Then the ride opens and the chunk is
stored, with `p_gzip_bytes` charged as archive bytes. So an off-track ride from an
address past its limit gets 422 and a stub, and a repeated chunk 0 of an open ride gets
200 `duplicate`, whatever the limits say. The model with `gate=False` is W06 alone;
with `gate=True` it is the function in front of W06.

A response is `{"http": code, "body": {...}}` with a body of
`schema/v1/response.schema.json`: `stored`, `duplicate`, `accepted`, `quarantined`,
`deleted` (200), `wrong_secret` (403), `unknown_ride` (404), `conflict` (409, with
`conflict`: `seq_content` or `ride_finished`), `gone` (410), `too_large` (413), `invalid`
(422, with `check`: `schema`, `limits`, `C1`, `C2`, `C3` or `C7`), `upgrade_required` (426),
`rate_limited` (429) and `unavailable` (503), both with `retry_after_s`.

### Snapshot views

All three views share these keys:

| Key | Content |
|---|---|
| `now` | the model's clock |
| `rides` | `ride_id` -> `status` (`open`, `processed`, `quarantined`, `published`), `trust`, `received_date`, `chunks` (stored seqs), `samples` (stored sample count), `open_until` (on the hour: now plus 24 h rounded up), `from_station`, `to_station`, `staged_on`, `publish_batch` |
| `stubs` | `ride_id` -> the check that made the stub (its `expires_at` is on the hour too, rounded up) |
| `tombstones` | `ride_id` -> `deleted_date`, `was_published`, `publish_batch` |
| `files` | `archive` and `staged`: sorted ride IDs that have a private file of that kind |
| `counters` | `"<Israel date>\|<counter>\|<trust class>"` -> count, the `app.ingest_counters` rows |

| `admission` | `rides_day` (`"<address key>|<date>"` -> rides opened, the `rides_day` scope of `app.rate_limits`) and `breaker` (`open`, `attested_only` or `closed`, from the last `measure`) |

- `rpc`: the keys above, all owned by W06.
- `http`: also `requests` (`"<address key>|<hour start>"` -> admitted requests, the
  function's hourly scope of `app.rate_limits`). Only with `gate=True`.
- `publication`: also `public`: `rides` and `ride_files` (`ride_id` -> public ride
  record), `tombstones` (sorted IDs) and `releases` (`[{"batch", "rides"}]`).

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
- Limit cases (made with `gate=True`) also mark each call with `by`: `function` when
  the function answered it, `rpc` when it was passed on. `final_rpc` is the `rpc` view
  that W06 reaches when it runs only the `rpc` calls, with every other event as it is.
- Publication cases also carry `nightly`: one entry `{"at", "removed"}` for each nightly
  run that removed public ride files (the files of deleted rides), and `weekly`: after
  each weekly run, `released`, the public ride IDs and the tombstones.
- Validation cases add `mutation`, `outcome` (`accept`, `soft`, `hard`, `upgrade`),
  `check` and `quarantine` (the soft check reasons).
- Concurrency cases: `start`, `prefix` (events to apply first), `calls` (2 or 3 events
  to run at once), `outcomes` (every serial order: `order`, `responses` by call index,
  `final` in the `rpc` view) and `distinct_outcomes`.
- Client cases: `script` (`start`, `rides`, `faults`, `steps`, documented in
  `ingest_ref/scripts.py`) and `expected`: `exchanges` (every request in order:
  `run`, `step`, `ride`, `call`, `seq`, `attempt`, `fault`, `http`, `response`), `rides`
  (phone state per ride: `status`, `answer`, `reason`, `delete_pending`,
  `waiting_update`) and `server` (the `rpc` view). Status is one of `queued`,
  `uploading`, `uploaded`, `rejected`, `too_short`, `deleted`, `delete_failed`.
- `honest`, `recheck` and `broken` cases (streamed only, no fixtures): one ride of the privacy
  filter each, as it is, with zero to two tampers, or from the filter with one rule switched off.
  Beside `events` and `final` they hold `refused_by` (the rules that refuse the ride), `near`
  (the model's other answers when its position limits move by what the server's track can differ
  from the phone's) and `facts`. `ingest_gen/recheck_cases.py` describes them.
- `sequences`, `limits` and `client` cases carry `tags`, the situations the case reached.

## 3. Streaming generated cases

```
.venv/bin/python -m ingest_gen.cli <kind> --count N --seed S [--offset K] [--resolve] [--no-header]
```

`kind` is `validation`, `sequences`, `limits`, `publication`, `client`, `concurrency`,
`honest`, `recheck` or `broken`. Output is JSON lines: first a header `{"header": true, "kind", "seed",
"offset", "count", "geom_version", "config"}`, then one case per line with a `case_id`
of `<kind>/<seed>/<index>`. Each case is seeded by its `case_id`, so case 7 of seed 3 is
the same in a run of 10 and a run of 10,000, and `--offset` splits a run into shards.
A failing case is reproduced alone with `--offset <index> --count 1`.

CI (plan section 5): 500 cases per kind on every run, with the run number as seed; 10,000
nightly, in shards of 500 with `--offset`, seed from the date. A failure report names
the `case_id`. Rough cost of generation: under 0.3 s a case for validation, sequences,
client and concurrency, about 0.7 s for limits and 1.7 s for publication, 1 s for honest and recheck, 3 s for broken.

## 4. How each package drives the model

### W06: the RPCs (S1 validation, S3 sequences and concurrency)

Run each event's body through `ingest_chunk`, `finish_ride` or `delete_ride` in a fresh
local database; `advance` sets the test clock, `housekeeping` calls the housekeeping
function, `measure` writes the nightly size row. For `ingest_chunk`, pass the inputs from
`ctx` (see "Who owns which check"): `p_addr_key` is the address key of `ctx.addr` as
text, or `ride:<ride_id>` when the event has no `addr`; `p_attested` is `ctx.attested`
or false; `p_gzip_bytes` is `ctx.gzip_bytes` or 0. Limit cases run here too: skip the
calls marked `by: function` and compare with `final_rpc`. Compare every answer with `expect`, then read the tables and build the `rpc`
view: `app.rides` (status, trust, received date, open until, stations, staging fields),
`app.ride_chunks` (seqs and sample counts), `app.ride_stubs`, `app.deletions` (tombstones), the
archive and staged objects in Storage, `app.ingest_counters`, and for `admission` the
`rides_day` rows of `app.rate_limits` and the breaker level. For a rejected payload, also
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
with the `rpc` view. Send a chunk without `ctx.addr` from an address of its own per
ride, and have a test hook report `gzip_bytes` (or 0 when absent) to `ingest_chunk`, so
the archive charge matches. Limits: `gate=True` cases; send each request from `ctx.addr` (the
`X-Forwarded-For` the local runtime trusts), with an attestation stub that answers
`ctx.attested`, and gzip bodies to the sizes in `ctx`. `measure` events write the
nightly size row. Compare answers, including `retry_after_s`, the `by` of each call
(a function test double for the RPC records which calls reached it), and the `http` view
built from `app.rate_limits`, `app.ingest_counters` and the breaker state. The function
must not check admission before calling `ingest_chunk`. The named test is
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
equal `expected.rides`. The delete call follows the answer code (`client.py`): 200, 404
and 410 end it; 426 waits for an app update; 429, 5xx and no answer retry with backoff,
never given up; any other code ends it with status `delete_failed` and an error that
points the rider to the privacy page form. A ride given up as `expired` after a chunk
was handed over also owes a delete call. The other plan properties (no chunk after a delete, only filter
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
tombstones must equal the case's `weekly` list. After each `nightly` event, the ride
files it removed must equal the case's `nightly` entry for that time (none when there
is no entry), while dumps, aggregates and tombstones stay as they were. The small pair
decision is stored per ride (a column such as `period_rule`: `week` or `month`) at the
first weekly run where the ride is due and that releases rides, and never recounted. A
run under the minimum batch decides nothing (W30 re-check, changed by W24). At the end, parse the written files into
the `public` part of the `publication` view and compare every field. Shuffle check: a
history re-timed with its `shuffle_seed` must give byte-identical files.

```python
for e in resolve(case["events"]):
    out = jobs.run(e)                      # RPC call, nightly, weekly or set_config
    assert out == e["expect"]
assert read_public_files(out_dir) == case["final"]["public"]
```

## 5. Model decisions the packages must follow

Where the plan is silent or conflicts, the model decides as below. The W30 full review
answered all twelve; the conductor accepted each on the reviewer's recommendation, with
the changes of the W30 fix round (`docs/reports/W30.md`, "Fix round").

1. Finish runs the whole-ride hard checks (C2 across chunks, last offset equals
   `duration_s`, C3 at the end) and can answer 422. The plan's finish row gains 422.
2. A replay (same `content_hash` as a stored ride) is quarantined; the copy keeps no
   hash. W06 turns the unique violation of two concurrent finishes into a quarantine.
3. Stubs answer 422 with the check of the first failure, so `app.ride_stubs` needs a
   `check` column (a W06 migration). Delete on a stub answers 200 and changes nothing.
4. Expiry happens only in housekeeping: open rides and stubs go when `now >= open_until`
   or `expires_at`. Both are stored on the hour: now plus 24 hours (stubs: plus
   `rejected_stub_hours`), rounded up to the next whole hour.
5. Versions (426) are checked at chunk 0 only, before the schema, when the field has the
   right type. A delete is never version gated. Admission (breaker, rides per address,
   budgets) applies at chunk 0 of a new ride only, inside `ingest_chunk`, after the hard
   checks (section 1, "Who owns which check").
6. Hard checks from ticket 0001: Android fields in later chunks of an iOS ride and
   `lat`/`lon` beyond 5 decimals (schema); impossible `started_hour` dates, an offset
   other than Israel's and offsets above `duration_s` (C2). `sample_count` under 60 is
   soft, under C4.
7. C4 stop: a run of consecutive steps under 0.5 m/s, measured from the run's first
   sample; speed by chord; progress by track path. C5 asn: soft when more than half of
   the named asn groups differ from the ride's.
8. The summary cap counts come from `process_ride` (a callable in the model).
9. Limits: one rides-per-address counter for both classes; pressure per class; the
   request counter counts admitted requests; Retry-After runs to the next hour (request
   limit) or the next Israel midnight (admission). Revisit at W28.
10. Publication: the month of a batch is the month of its ISO week's Thursday, so 29
    March and 4 April 2027 both give `2027-M04`; station pairs ignore direction;
    `publish_batch` is the run date minus 14 days. The small pair rule is decided once
    per ride, at the first weekly run where it is due and rides are released, by counting the undecided due
    rides of its own batch (received ISO week) on its pair. A held ride goes out in the
    first releasing run where every week of its batch month is due, with the month as
    period, so all held rides of a month leave together (ticket 0029, W24 fix round:
    `batch_month(today - 7) > batch_month(received_date)`). The decision is never
    recounted.

W06 fix round (docs/reviews/W06-review.md, findings 2 and 6; docs/reports/W06.md, "Fix
round"):

- C3 leaves out every station whose zone holds a sample of the ride `position_tol_m` [3] m or
  more inside: F6 keeps no tick in the start or end station. A ride that starts on a platform, or
  before the zone and then through it, fails C3. Since ticket 0025 this holds on every kept line,
  and the 300 m have 6 m of slack, at chunk 0 too (item 15). Before ticket 0050 it was
  `c1_max_track_distance_m` [10] m.
- Chunk 0 backs its declared count: the header's `sample_count` may be at most
  `max_chunks` times the samples of chunk 0, or `max_samples_per_chunk`, whichever is
  larger; else 422 `limits`. A phone that fills chunk 0 first or splits evenly always
  meets it. One sample chunks can reserve at most 500 rows each.
11. Client: serial queue (deletes first, then rides in queue order); a delete call is owed
    once a chunk was handed to the transport, acknowledged or not, and also when a ride
    is given up after that; the delete answer rules of section 4 (W12, W21); 404 on
    chunk 0 backs off like a 5xx, 404 later restarts from seq 0; give-up checks include
    rides waiting after 426; clock jumps change nothing, since the queue measures time
    with a monotonic clock that a wall clock change does not move. Scripts model app
    kills, not reboots; which clock carries queue ages across a reboot is open (review
    note 16, in the fix round ticket).
12. Attestation: `trust = 2` needs the header token and the verifier's verdict in
    `ctx.attested`. The finish-time content hash re-check (W28) is not modelled; W28
    extends the model first.

13. Samples without a radio reading (decision 27, ticket 0027). `rat`, `in_service`,
    `data_state` and `transport` are one group: all present or all absent. The other radio
    fields (`display_override` to `cell_id`) need the group. A partial group, or a radio
    value without it, is a schema error, so the whole ride gets 422. Position, tests,
    battery and screen are free of it. What an unknown sample does to a ride's events,
    seconds, shares and distance is in the docstring of `ingest_ref/summaries.py`, and
    `tests/test_summaries.py` has one case per rule. An all unknown ride is accepted and
    released like any other. The SQL refuses a bad group only when it inserts the samples,
    because pg_jsonschema ignores `dependentRequired`, so a chunk that also fails a later
    check or an admission limit gets that answer from the RPC (for example `C2` or 429)
    and `schema` from the model.
14. An unread data state (ticket 0027, addition). `in_service: true` with `data_state:
    unknown` is service: no `no_data` event, its seconds go to `data_unknown_s` and not to
    `no_data_s`, and `connected_share` leaves them out of its total. A `no_data` run looks
    past it; a dropout ends at it. Out of service, `data_state` changes nothing.
15. The re-check at finish (tickets 0025 and 0032, `docs/plans/2026-12-23-server-recheck.md`, section 1).
    After C2, `checks.recheck` asks rule A0, then the station pair with rules A, E and H, then B, C,
    D and F: each failure is `C3`. Rule G, the longest slow stretch, is `C7`. The rules are in
    `recheck_track.py`, `recheck_legs.py` and `recheck_ends.py`. The stations of a pair are those
    of the filter: the ids of `f6_same_place` are one station, under the first id. **The SQL does
    not do this before stage S6 of that plan**, so until then `run_model_cases.py` reports
    differences, for example on the mutation `long_stop` (`C3` here, quarantined with `C4` there).
    Ticket 0050 (`docs/plans/2026-12-24-server-recheck-zone-edge.md`) changed C, D and H for stands at
    the edge of a station zone. C and D share one walk over the parts, `recheck_legs.legs`. It also names
    the stations where the ride stood outside of any track stop (`stood`), and H takes none of these for an
    end station. H asks for them although C and D run after it, since they only refuse and do not choose
    stations. Its rule S1 also asks the inner sample of an F7 chain step for a speed of 8 or more, or none
    (`chain_steps`), so a fix at rest ends the chain. Rule J: between two gps samples a step keeps its line. A
    pair of kept positions on two lines counts only when the later sample does not keep the line of the
    earlier one (`RideTrack.step`). **The database does not do this before stage Z2 of that plan.**

`ingest_ref/summaries.py` is the reference for what `process_ride` and staging compute
from the samples of a ride: `events`, `class_rows`, `all_rows`, `ride_values`,
`dropouts_per_100km` and `cap_counts`. It takes snapped samples (`line_id`, `track_km` and
`segment_id` set) and is not wired into `Model`: the summary cap stays a callable there.
`supabase/harness/run_summary_cases.py` compares it with the SQL on random rides.

About a third of the generated rides have stretches without a reading, one in 40 has none
at all (`rides.radio_gaps`, drawn from the ride ID). As many have stretches in service with
a data state that is unread or not connected (`rides.data_gaps`). `validation` streams add the named
mutations `partial_radio`, `radio_stretches`, `no_radio`, `data_unread`, `edge_end` and `edge_way`; the committed ones are
`validation/named-*.json`.

## 6. Stability

Event names, snapshot keys and case formats change only with a new fixture set and a
note in `docs/reports/W30.md`. `make_fixtures --check` fails when the model's output
drifts from the committed fixtures.
