# Ingest fixtures

Written by the ingest reference model (`tools/ingest_ref`); never edit by hand:

```
cd tools/ingest_ref
.venv/bin/python -m ingest_gen.make_fixtures            # write
.venv/bin/python -m ingest_gen.make_fixtures --check    # compare with the files here
```

All rides lie on the geometry named in `manifest.json` (`geom_version`). Times are Unix
seconds. `manifest.json` also holds the `app.config` rows the cases assume (`config`; the
limit and publication files carry their own scaled down `config`), the counts and the
coverage each generator asserted.

| Folder | For | Content |
|---|---|---|
| `validation/` | W06 S1 | one ride, one mutation (`mutation`), its calls with answers, `outcome` (accept, soft, hard, upgrade), `check`, `quarantine` reasons, final state. `named-partial-radio-*`, `named-radio-stretches-*` and `named-no-radio-*` are the cases of ticket 0027 (samples without a radio reading); `named-edge-way` and `named-edge-end` are those of ticket 0050 (1,150 s at rest 1 m inside a station zone, on the way and at the end) |
| `sequences/` | W06 S3, W07 S2 | random calls over several rides with clock steps and housekeeping |
| `concurrency/` | W06 S3 | `prefix`, then 2 or 3 `calls` run at once; `outcomes` lists every serial order with its answers and final state; the observed result must equal one |
| `limits/` | W07 S3, W06 | calls with `ctx` (address, attestation verdict, sizes) through the function and admission; each call's `by` says who answered (`function` or `rpc`); W06 runs only the `rpc` calls and compares with `final_rpc`; `named-fill-unattested-share.json` is the named test |
| `publication/` | W24 S2, S3 | uploads, deletes, `nightly`, `weekly` and `set_config` over 8 weeks; `weekly` lists the public rides and tombstones after each run; `nightly` lists the ride files each nightly run removed |
| `client/` | W12 S2, W21 S2 | a queue `script` and the `expected` requests in order (`exchanges`), phone state per ride and server state |

Event files (`validation`, `sequences`, `limits`, `publication`) hold `start`, `events` and
`final`. An event is `{"op", ..., "expect"}`; a body sent before is written
`{"body_of": index of that event}`. An `oversize` chunk has no body: send any body over the
named cap. The event list and the state format are described in
`tools/ingest_ref/INTERFACE.md`.
