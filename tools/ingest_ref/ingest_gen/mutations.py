"""One random mutation of a valid ride, for the validation cases (plan section 5, tests:
"valid fixtures, each with one random mutation"). A mutation returns the changed ride
(header and samples) and the chunk sizes to send. The model decides the outcome; the
names below only say what was changed."""

from __future__ import annotations

import copy

from privacy_ref.synth import beside

from ingest_ref import checks, clock

from . import rides as R


def partial_radio(rng, ride, g, now):
    """Ticket 0027: a sample with a part of the radio group, or one without the group that
    still has a radio value. Refused with the whole ride. It is in NAMED, not in
    MUTATIONS, where it would move every seeded fixture after it."""
    s = rng.choice(ride["samples"])
    s.update(rat="LTE", in_service=True, data_state="connected", transport="cellular")
    if ride["header"]["platform"] == "android" and rng.random() < 0.5:
        R.drop_radio(s)
        s[rng.choice(["rsrp", "nr_ss_rsrp"])] = -100
        return
    for k in rng.sample(R.RADIO_GROUP, rng.randint(1, 3)):
        del s[k]


def radio_stretches(rng, ride, g, now):
    """Ticket 0027: no radio reading at the start and for a stretch on the way. Valid."""
    n = len(ride["samples"])
    for start, length in [(0, 3), (n // 2, rng.randint(1, n // 4))]:
        for s in ride["samples"][start:start + length]:
            R.drop_radio(s)


def no_radio(rng, ride, g, now):
    """Ticket 0027: a ride whose radio was never read. Valid."""
    for s in ride["samples"]:
        R.drop_radio(s)


def data_unread(rng, ride, g, now):
    """Ticket 0027, addition: the radio was read and the data state was not, at the start,
    for a stretch on the way, and in a sample out of service. Valid."""
    n = len(ride["samples"])
    read = dict(rat="LTE", in_service=True, data_state="unknown", transport="other")
    for start, length in [(0, 3), (n // 2, rng.randint(1, n // 4))]:
        for s in ride["samples"][start:start + length]:
            s.update(read)
    ride["samples"][-2].update(rat="NONE", in_service=False, data_state="unknown", transport="none")


def _rebase(ride):
    h = ride["header"]
    h["sample_count"] = len(ride["samples"])
    h["duration_s"] = ride["samples"][-1]["t_offset_s"]


def _pos(g, s):
    _, line, m = g.nearest(s["lat"], s["lon"])
    return line, m


def _move(g, s, lateral=0.0, along=0.0):
    line, m = _pos(g, s)
    ln = g.by_id[line]
    m = min(max(m + along, 0.0), ln.length_m)
    lat, lon = beside(g, line, m, lateral) if lateral else ln.point_at(m)
    s["lat"], s["lon"] = round(lat, 5), round(lon, 5)


def off_track(rng, ride, g, now):
    s = rng.choice(ride["samples"])
    _move(g, s, lateral=rng.choice([-1, 1]) * rng.uniform(25, 300))


def offset_order(rng, ride, g, now):
    smp = ride["samples"]
    i = rng.randrange(1, len(smp) - 2)
    smp[i]["t_offset_s"], smp[i + 1]["t_offset_s"] = smp[i + 1]["t_offset_s"], smp[i]["t_offset_s"]


def first_offset(rng, ride, g, now):
    d = rng.randint(1, 30)
    for s in ride["samples"]:
        s["t_offset_s"] += d
    _rebase(ride)


def hour_minute(rng, ride, g, now):
    ride["header"]["started_hour"] = ride["header"]["started_hour"].replace(":00:00", ":30:00")


def hour_offset(rng, ride, g, now):
    h = ride["header"]["started_hour"]
    ride["header"]["started_hour"] = h[:-6] + ("+03:00" if h.endswith("+02:00") else "+02:00")


def hour_future(rng, ride, g, now):
    ride["header"]["started_hour"] = clock.started_hour_text(now + rng.randint(2, 48) * 3600)


def hour_old(rng, ride, g, now):
    ride["header"]["started_hour"] = clock.started_hour_text(now - rng.randint(31, 60) * 86400)


def hour_date(rng, ride, g, now):
    ride["header"]["started_hour"] = rng.choice(["2027-02-30T07:00:00+02:00",
                                                 "2026-11-31T07:00:00+02:00"])


def unknown_field(rng, ride, g, now):
    target = ride["header"] if rng.random() < 0.5 else rng.choice(ride["samples"])
    target[rng.choice(["note", "imei", "home_lat", "ssid"])] = "x"


def bad_version(rng, ride, g, now):
    field, value = rng.choice([("schema_version", 2), ("filter_version", 99),
                               ("geom_version", "2025-01-01.1")])
    ride["header"][field] = value


def end_outside(rng, ride, g, now):
    n = len(ride["samples"])
    del ride["samples"][n - rng.randint(n // 4, n // 2):]
    _rebase(ride)


def start_outside(rng, ride, g, now):
    n = len(ride["samples"])
    del ride["samples"][:rng.randint(n // 4, n // 2)]
    t0 = ride["samples"][0]["t_offset_s"]
    for s in ride["samples"]:
        s["t_offset_s"] -= t0
    _rebase(ride)


def over_cap(rng, ride, g, now):
    s = rng.choice(ride["samples"])
    key, value = rng.choice([("latency_ms", 70000), ("accuracy_m", 51), ("speed_mps", 101),
                             ("rsrp", -20), ("lat", 33.5)])
    s[key] = value


def extra_samples(rng, ride, g, now):
    ride["header"]["sample_count"] -= rng.randint(1, 3)


def duration_mismatch(rng, ride, g, now):
    ride["header"]["duration_s"] += rng.randint(1, 60)


def six_decimals(rng, ride, g, now):
    s = rng.choice(ride["samples"])
    s["lon"] = round(s["lon"] + 0.000003, 6)


def late_android_field(rng, ride, g, now):
    """Only meaningful for an iOS ride sent in two or more chunks."""
    ride["samples"][-1]["rsrp"] = -100


def speed_jump(rng, ride, g, now):
    smp = ride["samples"]
    i = rng.randrange(len(smp) // 3, 2 * len(smp) // 3)
    sign = 1 if _pos(g, smp[-1])[1] > _pos(g, smp[0])[1] else -1
    _move(g, smp[i], along=sign * rng.uniform(1500, 3000))


def long_stop(rng, ride, g, now):
    smp = ride["samples"]
    i = rng.randrange(1, len(smp) - 2)
    pause = rng.randint(1300, 2400)
    for s in smp[i + 1:]:
        s["t_offset_s"] += pause
    smp.insert(i + 1, dict(copy.deepcopy(smp[i]), t_offset_s=smp[i]["t_offset_s"] + pause))
    _rebase(ride)


def foreign_operator(rng, ride, g, now):
    ride["header"]["operator_mccmnc"] = rng.choice(["31026", "42599", "42690"])


def asn_mismatch(rng, ride, g, now):
    own = checks.network_group(ride["header"]["operator_mccmnc"])
    other = rng.choice([x for x in ["partner_hot", "cellcom", "pelephone"] if x != own])
    for s in ride["samples"][::2]:
        s.update(probe_ok=True, latency_ms=80, conn_reused=True, asn_group=other)
        s.pop("probe_err", None)


def _edge_stand(ride, i, where, g):
    """1,150 s at rest at `where`, 5 s after sample i, with a sample every 10 s: under the 1,200 s of C4."""
    smp = ride["samples"]
    lat, lon = g.latlon(where)
    t = smp[i]["t_offset_s"] + 5
    for s in smp[i + 1:]:
        s["t_offset_s"] += 1155
    smp[i + 1:i + 1] = [dict(copy.deepcopy(smp[i]), t_offset_s=t + k, lat=round(lat, 5), lon=round(lon, 5),
                             loc_source="gps", accuracy_m=8, speed_mps=0) for k in range(0, 1151, 10)]
    _rebase(ride)


def edge_end(rng, ride, g, now):
    """Ticket 0050: the ride goes on to 1 m inside the zone it ends beside, and stands there. In NAMED,
    as the next one is, so that the seeded fixtures stay as they are."""
    line, m = _pos(g, ride["samples"][-1])
    edges = [(abs(edge - m), edge + inward) for st in g.stations for on in st.on if on["line"] == line
             for edge, inward in zip(on["zone_m"], (1, -1))]
    _edge_stand(ride, len(ride["samples"]) - 1, (line, min(edges)[1]), g)


def edge_way(rng, ride, g, now):
    """Ticket 0050: a stand 1 m inside the zone of a station on the way, at its near or its far edge.
    A ride that passes no station gets edge_end."""
    smp, places = ride["samples"], []
    for i, (a, b) in enumerate(zip(smp, smp[1:])):
        (line, m1), (other, m2) = _pos(g, a), _pos(g, b)
        places += [(i, (line, edge + inward)) for st in g.stations for on in st.on if on["line"] == line == other
                   for edge, inward in zip(on["zone_m"], (1, -1)) if min(m1, m2) < edge < max(m1, m2)]
    if places:
        _edge_stand(ride, *rng.choice(places), g)
    else:
        edge_end(rng, ride, g, now)


MUTATIONS = {f.__name__: f for f in [
    off_track, offset_order, first_offset, hour_minute, hour_offset, hour_future, hour_old,
    hour_date, unknown_field, bad_version, end_outside, start_outside, over_cap,
    extra_samples, duration_mismatch, six_decimals, late_android_field, speed_jump,
    long_stop, foreign_operator, asn_mismatch]}
NAMED = {f.__name__: f for f in [partial_radio, radio_stretches, no_radio, data_unread, edge_end, edge_way]}


def mutate(rng, base, g, now, name=None):
    """(name, ride, sizes). name None picks one at random; "none" changes nothing."""
    ride = copy.deepcopy(base)
    name = name or rng.choice(["none"] + sorted(MUTATIONS))
    if name == "late_android_field" and ride["header"]["platform"] != "ios":
        ride["header"]["platform"] = "ios"
        ride["header"]["operator_source"] = "user"
        for k in ("sim_mccmnc", "roaming", "multi_sim", "attestation"):
            ride["header"].pop(k, None)
        for s in ride["samples"]:
            for f in ("rsrp", "sinr", "pci", "band"):
                s.pop(f, None)
    if name != "none":
        {**MUTATIONS, **NAMED}[name](rng, ride, g, now)
    n = len(ride["samples"])
    sizes = R.split_counts(rng, n)
    if name == "late_android_field" and len(sizes) < 2:
        sizes = [n - 1, 1]
    return name, ride, sizes


def run_upload(server, ride, sizes, ctx=None):
    """Send chunks until one is refused, then finish if all were stored. Returns the
    responses and the outcome: accept, soft, hard (with check), upgrade or other."""
    out = []
    for body in R.chunks_of(ride, sizes):
        out.append(server.chunk(body, ctx))
        if out[-1]["http"] != 200:
            break
    else:
        out.append(server.finish(R.finish_of(ride, len(sizes)), ctx))
    last = out[-1]["body"]
    outcome = {"accepted": "accept", "quarantined": "soft", "invalid": "hard",
               "upgrade_required": "upgrade"}.get(last["status"], "other")
    return out, outcome, last.get("check")
