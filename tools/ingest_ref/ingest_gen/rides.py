"""Seeded rides on the real geometry that pass every server check: one station-to-station
leg along one line, sampled every 5 s, positions on the centerline at 5 decimals. The
first sample is 20 to 150 m past the first station's zone, the last 20 to 150 m short of
the last one's, so C3 has a wide margin. Speeds stay between 20 and 45 m/s."""

from __future__ import annotations

import base64
import random
import uuid

from ingest_ref import checks, clock
from ingest_ref.schema import android_only_sample_fields

MAKERS = [("samsung", "SM-S921B"), ("Google", "Pixel 9"), ("Xiaomi", "2201116SG"),
          ("OnePlus", "CPH2581"), ("Apple", "iPhone16,2")]
OPERATORS = ["42501", "42502", "42503", "42507", "42508", "42512"]


RADIO_GROUP = ("rat", "in_service", "data_state", "transport")


def new_id(rng) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def new_secret(rng) -> str:
    return base64.urlsafe_b64encode(rng.getrandbits(256).to_bytes(32, "big")).decode().rstrip("=")


def station_pairs(g, min_m, max_m):
    """(line, from_end_m, to_end_m) for stations on one line, from_end/to_end being the
    zone ends that face each other, with their gap between min_m and max_m."""
    out = []
    for line in g.lines:
        ons = sorted((on["m"], on["zone_m"], st.id) for st in g.stations for on in st.on
                     if on["line"] == line.id)
        for i in range(len(ons)):
            for j in range(i + 1, len(ons)):
                a_hi, b_lo = ons[i][1][1], ons[j][1][0]
                if min_m <= b_lo - a_hi <= max_m:
                    out.append((line.id, a_hi, b_lo, ons[i][2], ons[j][2]))
    return out


def pairs_past_a_station(g, min_m, max_m):
    """The station_pairs with a whole zone between the two."""
    return [p for p in station_pairs(g, min_m, max_m)
            if any(on["line"] == p[0] and p[1] < on["zone_m"][0] and on["zone_m"][1] < p[2] for st in g.stations for on in st.on)]


def sample_fields(rng, platform, group, lean=False):
    s = {"rat": rng.choice(["LTE", "LTE", "NR", "3G"]), "in_service": True,
         "data_state": "connected", "transport": "cellular"}
    if rng.random() < 0.1:
        s.update(rat="NONE", in_service=False, data_state="disconnected")
    if platform == "android" and s["rat"] != "NONE":
        s["rsrp"] = rng.randint(-120, -70)
        if not lean:
            s.update(sinr=rng.randint(-5, 25), pci=rng.randint(0, 503),
                     band=rng.choice([1, 3, 7, 20, 28, 78]))
    r = rng.random()
    if r < 0.3:
        s.update(probe_ok=True, latency_ms=rng.randint(30, 400), conn_reused=rng.random() < 0.8,
                 asn_group=group if rng.random() < 0.9 else "other")
    elif r < 0.35:
        s.update(probe_ok=False, probe_err="timeout")
    return s


def drop_radio(s):
    """The sample of a tick whose radio was not read (ticket 0027): no radio field at all."""
    for k in (*RADIO_GROUP, *android_only_sample_fields()):
        s.pop(k, None)


def radio_gaps(ride_id, samples):
    """Stretches of samples without a radio reading: in about a third of the rides, all of
    the ride in one of 40. Drawn from the ride ID, not from the caller's generator, so the
    rest of a seeded case stays as it was before ticket 0027."""
    rng, n = random.Random(f"radio gaps/{ride_id}"), len(samples)
    x = rng.random()
    if x < 0.025:
        spans = [(0, n)]
    elif x < 0.35:
        spans = [(rng.choice([0, rng.randrange(n)]), rng.choice([1, 1, 2, 3, 8, 30])) for _ in range(rng.randint(1, 4))]
    else:
        spans = []
    for start, length in spans:
        for s in samples[start:start + length]:
            drop_radio(s)


def data_gaps(ride_id, samples):
    """Stretches in service whose data state was not read ("unknown") or was not connected, in
    about a third of the rides; all of the ride unread in one of 40. Drawn from the ride ID
    like radio_gaps, and only where the radio was read."""
    rng, n = random.Random(f"data gaps/{ride_id}"), len(samples)
    x = rng.random()
    if x < 0.025:
        spans = [(0, n, "unknown")]
    elif x < 0.35:
        spans = [(rng.randrange(n), rng.choice([1, 1, 2, 3, 8, 30]),
                  rng.choice(["unknown", "unknown", "disconnected", "suspended"])) for _ in range(rng.randint(1, 6))]
    else:
        spans = []
    for start, length, state in spans:
        for s in samples[start:start + length]:
            if s.get("in_service"):
                s["data_state"] = state


def make_ride(rng, g, *, start_epoch, platform=None, attest=False, min_m=6000,
              max_m=25000, mccmnc=None, step_s=5, lean=False, pairs=None):
    """A valid ride: {"ride_id", "ride_secret", "header", "samples", "stations"}.
    step_s above 5 and lean=True give small rides for the sequence fixtures: the server
    checks rising offsets, not the 5 s tick. pairs limits the station pairs drawn from."""
    platform = platform or rng.choice(["android", "android", "ios"])
    line_id, a_end, b_end, a_id, b_id = rng.choice(pairs or station_pairs(g, min_m, max_m))
    m0, m1 = a_end + rng.uniform(20, 150), b_end - rng.uniform(20, 150)
    if rng.random() < 0.5:
        m0, m1 = m1, m0
    line = g.by_id[line_id]
    mccmnc = mccmnc or rng.choice(OPERATORS)
    group = checks.network_group(mccmnc)
    v = rng.uniform(20, 45)
    total = abs(m1 - m0)
    step = step_s
    n = max(2, int(total / (v * step)) + 1)
    samples = []
    for i in range(n):
        frac = min(1.0, i * v * step / total) if i < n - 1 else 1.0
        t = i * step if i < n - 1 else max((n - 2) * step + 1, int(round(total / v)))
        lat, lon = line.point_at(m0 + (m1 - m0) * frac)
        s = {"t_offset_s": t, "lat": round(lat, 5), "lon": round(lon, 5)}
        if rng.random() < 0.85:
            s.update(loc_source="gps", accuracy_m=rng.randint(3, 30), speed_mps=round(v, 1))
        else:
            s["loc_source"] = "interpolated"
        s.update(sample_fields(rng, platform, group, lean))
        samples.append(s)
    maker, model = rng.choice(MAKERS[:4] if platform == "android" else MAKERS[4:])
    header = {"schema_version": 1, "geom_version": g.geom_version, "platform": platform,
              "app_version": rng.choice(["1.0.0", "1.0.1", "1.1.0"]),
              "os_version": rng.choice(["14", "15", "16"] if platform == "android" else ["17", "18"]),
              "filter_version": 1, "budget_profile": rng.choice(["light", "light", "detailed"]),
              "consent_version": 1, "device_maker": maker, "device_model": model,
              "operator_mccmnc": mccmnc,
              "operator_source": "api" if platform == "android" else "user",
              "started_hour": clock.started_hour_text(start_epoch),
              "duration_s": samples[-1]["t_offset_s"], "sample_count": len(samples),
              "test_bytes_down": rng.randint(0, 40_000_000), "test_bytes_up": rng.randint(0, 9_000_000)}
    if platform == "android":
        header.update(sim_mccmnc=mccmnc, roaming=False, multi_sim=rng.random() < 0.1)
    if attest:
        header["attestation"] = {"kind": "play_integrity" if platform == "android" else "app_attest",
                                 "token": "tok" + "A" * rng.randint(16, 40)}
    ride_id = new_id(rng)
    radio_gaps(ride_id, samples)
    data_gaps(ride_id, samples)
    return {"ride_id": ride_id, "ride_secret": new_secret(rng), "header": header,
            "samples": samples, "stations": (a_id, b_id) if m0 < m1 else (b_id, a_id)}


def other_content(s):
    """Change a sample so that it is still valid but its chunk has another hash."""
    if "rat" in s:
        s["rat"] = "2G" if s["rat"] != "2G" else "3G"
    else:
        s["battery_pct"] = 50 if s.get("battery_pct") != 50 else 51


def split_counts(rng, n, max_chunks=8, max_per_chunk=500):
    k = rng.randint(max(1, -(-n // max_per_chunk)), min(max_chunks, n))
    cuts = sorted(rng.sample(range(1, n), k - 1)) if k > 1 else []
    bounds = [0] + cuts + [n]
    return [bounds[i + 1] - bounds[i] for i in range(k)]


def chunks_of(ride, sizes):
    """Chunk bodies for a ride split into the given sizes (header in seq 0)."""
    out, pos = [], 0
    for seq, size in enumerate(sizes):
        body = {"ride_id": ride["ride_id"], "ride_secret": ride["ride_secret"], "seq": seq,
                "samples": ride["samples"][pos:pos + size]}
        if seq == 0:
            body["ride"] = ride["header"]
        out.append(body)
        pos += size
    return out


def finish_of(ride, chunk_count):
    return {"ride_id": ride["ride_id"], "ride_secret": ride["ride_secret"],
            "chunk_count": chunk_count, "sample_count": ride["header"]["sample_count"]}


def delete_of(ride):
    return {"ride_id": ride["ride_id"], "ride_secret": ride["ride_secret"]}
