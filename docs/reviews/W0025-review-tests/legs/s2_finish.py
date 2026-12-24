"""S2: rides through rpc.ingest_chunk and rpc.finish_ride on geometry 2026-12-20.1, each answer checked against
schema/v1/response.schema.json. Everything runs in one transaction that is rolled back."""
import json, sys, pathlib, psycopg, jsonschema
from geo import DSN
V = sys.argv[1] if len(sys.argv) > 1 else "2026-12-20.1"
import os
REPO = os.environ.get("RM_REPO") or str(pathlib.Path(__file__).resolve().parents[4])
SCHEMA = json.loads(pathlib.Path(REPO, "schema/v1/response.schema.json").read_text())
VALID = jsonschema.Draft202012Validator(SCHEMA)
HTTP = {"stored": 200, "duplicate": 200, "accepted": 200, "quarantined": 200, "invalid": 422, "conflict": 409}

def go(m0, m1, mps, v, src="gps", dt=5, line="coast"):
    n = max(1, round(abs(m1 - m0) / (mps * dt)))
    return [dict(line=line, m=m0 + (m1 - m0) * k / n, v=v, src=src, dt=dt) for k in range(n)]
def stand(m, seconds, v, src="gps", dt=5, line="coast"):
    return [dict(line=line, m=m, v=v, src=src, dt=dt) for _ in range(seconds // dt)]
def train(m0, m1):
    return go(m0, m1, 30, 30)

def wire(c, rows):
    out, t = [], 0
    for r in rows:
        lat, lon = c.execute("""select round(extensions.st_y(g)::numeric, 5)::float8, round(extensions.st_x(g)::numeric, 5)::float8
          from (select extensions.st_transform(extensions.st_setsrid(app.track_point(%s, %s, %s), 2039), 4326) g) x""",
          (V, r["line"], r["m"])).fetchone()
        s = dict(t_offset_s=t, loc_source=r["src"], lat=lat, lon=lon, rat="LTE", in_service=True,
                 data_state="connected", transport="cellular")
        if r["v"] is not None: s["speed_mps"] = r["v"]
        if r["src"] == "gps": s["accuracy_m"] = 8
        out.append(s); t += r["dt"]
    return out

def answer(tag, r):
    body = r["body"]
    errs = [e.message for e in VALID.iter_errors(body)]
    extra = sorted(set(r) - {"http", "body", "files"})
    ok = not errs and not extra and HTTP.get(body.get("status")) == r["http"]
    print(f"  {tag}: {json.dumps(r, sort_keys=True)}  schema {'ok' if ok else 'BAD ' + str(errs) + str(extra)}")
    return r

def send(c, n, samples, finish=True):
    rid = "00000000-0000-4000-8000-" + str(n).zfill(12)
    sec = "A" * 43
    total = len(samples)
    for q in range((total - 1) // 500 + 1):
        body = dict(ride_id=rid, ride_secret=sec, seq=q, samples=samples[q * 500:(q + 1) * 500])
        if q == 0:
            body["ride"] = dict(schema_version=1, geom_version=V, platform="android", app_version="1.0.0", os_version="16",
              filter_version=1, budget_profile="light", consent_version=1, device_maker="samsung", device_model="SM-S921B",
              operator_mccmnc="42502", operator_source="api", sim_mccmnc="42502", roaming=False, multi_sim=False,
              started_hour="2027-01-05T06:00:00+02:00", duration_s=samples[-1]["t_offset_s"], sample_count=total,
              test_bytes_down=0, test_bytes_up=0)
        r = c.execute("select rpc.ingest_chunk(%s::jsonb, pg_catalog.sha256(%s::bytea), false, 1000)",
                      (json.dumps(body), f"addr-{n}".encode())).fetchone()[0]
        if r["http"] != 200:
            answer(f"chunk {q}", r); return rid, r
    if not finish:
        return rid, None
    return rid, fin(c, rid, total)

def fin(c, rid, total, tag="finish"):
    r = c.execute("select rpc.finish_ride(%s::jsonb)", (json.dumps(dict(ride_id=rid, ride_secret="A" * 43,
                  chunk_count=(total - 1) // 500 + 1, sample_count=total)),)).fetchone()[0]
    return answer(tag, r)

def state(c, rid):
    ride = c.execute("select status, from_station, to_station, quarantine_reasons, geom_version from app.rides where ride_id=%s", (rid,)).fetchone()
    stub = c.execute("select kind, check_name from app.ride_stubs where ride_id=%s", (rid,)).fetchone()
    ns = c.execute("select count(*) from app.samples where ride_id=%s", (rid,)).fetchone()[0]
    nc = c.execute("select count(*) from app.ride_chunks where ride_id=%s", (rid,)).fetchone()[0]
    seg = c.execute("select count(*) from app.ride_segments where ride_id=%s", (rid,)).fetchone()[0]
    print(f"    ride row {ride}, stub {stub}, samples {ns}, chunks {nc}, segment rows {seg}")

RIDES = {
  "train, Hadera West to Netanya": train(82200, 95020),
  "301 s on a platform on the way (D)": train(71300, 73400) + stand(73950, 301, 0) + [dict(line="coast", m=73950, v=0, src="gps", dt=5)] + train(74400, 81200),
  "11 minutes at 1 m/s, speed field 9 (G)": train(82200, 83000) + go(83000, 83660, 1, 9) + train(83660, 95020),
  "590 s at 1 m/s, speed field 9": train(82200, 83000) + go(83000, 83590, 1, 9) + train(83590, 95020),
}
if __name__ == "__main__":
    with psycopg.connect(DSN) as c:
        c.execute("insert into app.test_clock values (true, extract(epoch from timestamptz '2027-01-05 08:00+02')::bigint)")
        print("geometry", V)
        for n, (name, rows) in enumerate(RIDES.items(), 1):
            print(name)
            s = wire(c, rows)
            rid, r = send(c, n, s)
            state(c, rid)
            fin(c, rid, len(s), "finish again")
        print("counters", c.execute("select counter, trust_class, value from app.ingest_counters order by 1, 2").fetchall())
        c.rollback()
