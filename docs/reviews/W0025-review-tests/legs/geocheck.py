import random, sys, psycopg
from geo import Geo, DSN
rnd = random.Random(11)
c = psycopg.connect(DSN, autocommit=True)
for v in ("2026-12-20.1", "2026-12-20.2", "2026-12-20.3"):
    g = Geo(v, c)
    lines = sorted(g.length)
    pairs = []
    for _ in range(1500):
        la, lb = rnd.choice(lines), rnd.choice(lines)
        ma = rnd.uniform(0, g.length[la]); mb = rnd.uniform(0, g.length[lb])
        if rnd.random() < 0.25:  # exactly at a node
            ma = rnd.choice(g.nodes[la])
        if rnd.random() < 0.25:
            mb = rnd.choice(g.nodes[lb])
        if rnd.random() < 0.1:   # just beside a node
            ma = min(g.length[la], max(0, rnd.choice(g.nodes[la]) + rnd.choice([-1e-6, 1e-6, -0.5, 0.5])))
        pairs.append((la, ma, lb, mb))
    worst = 0; bad = 0; nopath = 0
    cur = c.cursor()
    for la, ma, lb, mb in pairs:
        s = cur.execute("select app.track_step(%s,%s,%s,%s,%s)", (v, la, ma, lb, mb)).fetchone()[0]
        mine = g.step(la, ma, lb, mb)
        if (s is None) != (mine is None):
            bad += 1; print("path differs", v, la, ma, lb, mb, s, mine)
        elif s is None:
            nopath += 1
        else:
            worst = max(worst, abs(s - mine))
            if abs(s - mine) > 1e-6:
                bad += 1
                if bad < 10: print("len differs", v, la, ma, lb, mb, s, mine)
    print(v, "lines", len(lines), "junction rows", len(g.j), "nodes", sum(len(x) for x in g.nodes.values()), "pairs", len(pairs), "no path", nopath, "bad", bad, "worst diff", worst)
