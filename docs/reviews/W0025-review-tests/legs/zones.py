import json, sys, psycopg
REPO = str(__import__("pathlib").Path(__file__).resolve().parents[4])
DSN = "postgresql://postgres:postgres@127.0.0.1:56622/postgres"
c = psycopg.connect(DSN, autocommit=True)
for v in ("2026-12-20.1","2026-12-20.2","2026-12-20.3"):
    b = json.load(open(f"{REPO}/schema/geometry/{v}/phone_bundle.json"))
    if v.endswith(".3"):
        print("bundle keys", list(b.keys()))
        print("station sample", json.dumps(b["stations"][0])[:400])
    phone = {}
    for s in b["stations"]:
        for on in s["on"]:
            phone.setdefault((s["id"], on["line"]), []).append((on["zone_m"][0], on["zone_m"][1], on.get("carried", False), on.get("m")))
    db = {}
    for sid, line, km, z0, z1 in c.execute("select station_id, line_id, km, zone_km_start, zone_km_end from app.station_lines where geom_version=%s", (v,)):
        db.setdefault((sid, line), []).append((z0*1000, z1*1000, km*1000))
    only_phone = sorted(set(phone)-set(db)); only_db = sorted(set(db)-set(phone))
    print(v, "phone entries", sum(len(x) for x in phone.values()), "db entries", sum(len(x) for x in db.values()), "only phone", only_phone, "only db", only_db)
    worst = 0
    for k in set(phone)&set(db):
        p = sorted(phone[k]); d = sorted(db[k])
        if len(p)!=len(d): print("count differs", k, p, d); continue
        for a,bb in zip(p,d):
            diff = max(abs(a[0]-bb[0]), abs(a[1]-bb[1]))
            worst = max(worst, diff)
            if diff > 0.051: print("zone differs", k, a, bb)
            if a[3] is not None and abs(a[3]-bb[2])>0.051: print("m differs", k, a, bb)
    print("worst zone end difference m", worst)
    carried = [(k, x) for k, xs in phone.items() for x in xs if x[2]]
    print("carried entries in phone:", carried)
