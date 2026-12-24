"""The tampers of the kind `recheck` (ingest_gen/tampers.py) make uploads that the schema takes. One that
it refuses never reaches the re-check, so it would test no rule and still count as a ride that agrees."""

import random

import pytest

from ingest_gen import recheck_cases
from ingest_gen import rides as R
from ingest_gen.recordings import honest_ride, upload_samples
from ingest_gen.sequences import BASE
from ingest_gen.tampers import TAMPERS
from ingest_ref.model import Model


@pytest.mark.parametrize("name", TAMPERS)
def test_a_tampered_ride_gets_past_the_schema(name, g, cfg):
    rng, found = random.Random(f"tampers {name}"), 0
    for _ in range(400):
        rows = TAMPERS[name](rng, g, honest_ride(rng, ["plain", "special", "long_run"])[0])
        if not rows or len(rows) > 3600:
            continue
        ride = recheck_cases._ride(rng, g, upload_samples(rows))
        body = R.chunks_of(ride, recheck_cases._sizes(rng, len(rows)))[0]
        answer = Model(cfg, BASE).apply({"op": "chunk", "body": body})
        assert answer["body"].get("check") != "schema", name
        found += 1
        if found == 4:
            return
    pytest.fail(f"{name}: {found} rides of 400")
