"""A turn-around whose last two fast fixes have one P, on the real phone bundle
(docs/reviews/W04-round3-recheck.md, finding 1).

F5 rule 1 splits at the fix that lies farthest in G's direction. When G's last two fixes lie at
one place, the earliest used to win, G's last fix became the first moving fix of the way back,
and F5 step 3 joined it to H over any stay in a station zone (1,800 s of a home published).
Two fast fixes have one P past the end of a line, where every fix is placed at the line's end,
and when the phone delivers the same coordinates twice.

Every trace is a list of 5 s ticks, as the reviewer built them. ROWS: a car that turns, stands
at a home beside the track in the zone of another station, label "stay", and drives on. No
second of the stay may be published. The controls are the same drives without the second fix.

Two rows are for the other mistake on a tie, the latest fix wins it (docs/reviews/W04-f7-tie-review.md,
finding 1): the way back starts with fast fixes at the same place as G's last ones. The split
belongs at G's last fix; a filter that takes the latest gives the way out two fixes of the way back."""

from __future__ import annotations

from privacy_ref.synth import Ticks

COAST, EMEK = "coast", "emek"
HAMIFRATZ, AKKO, AFULA = "hamifratz-central", "akko", "afula"
KIRYAT_HAIM, KIRYAT_MOTZKIN = "kiryat-haim", "kiryat-motzkin"


def on_line(bundle, station, line):
    return next(o for st in bundle.stations if st.id == station for o in st.on if o["line"] == line)


class Drive(Ticks):
    def __init__(self, bundle):
        super().__init__(bundle)
        self.labels = []

    def fix(self, *a, label="vehicle", **kw):
        self.labels.append(label)
        return super().fix(*a, **kw)

    def none(self, n=1, gap_ms=None, label="vehicle"):
        self.labels += [label] * n
        return super().none(n, gap_ms)

    def stand(self, line, m, seconds, lateral, label="vehicle"):
        self.dwell(line, m, seconds // 5, lateral, label=label)

    def same_again(self, speed):
        """The coordinates of the last fix once more, with a new time."""
        fx = self.ticks[-1]["fix"]
        self.fix(fx["lat"], fx["lon"], acc=fx["acc_m"], speed=speed)

    def go(self, line, m_from, m_to, v, lateral, field="speed"):
        """Constant speed, the first fix one tick after m_from. field: "speed", "no_speed" (-1 in
        every fix) or "dark" (no fix)."""
        d = 1 if m_to >= m_from else -1
        m = m_from + d * v * 5
        while (m_to - m) * d >= 0:
            if field == "dark":
                self.none()
            else:
                self.on(line, m, lateral, speed=v if field == "speed" else -1)
            m += d * v * 5


def nahariya(second_fix=True, back="no_speed", home_s=1800):
    """North on the coast line past its end at Nahariya (m 0), one or two fast fixes past the end;
    back south to a home in the zone of Akko and on to HaMifratz."""
    def build(bundle):
        akko = float(on_line(bundle, AKKO, COAST)["m"])
        tk = Drive(bundle)
        tk.stand(COAST, 12000.0, 30, 30.0)
        tk.go(COAST, 12000.0, 28.0, 14.0, 30.0)
        tk.on(COAST, -42.0, 30.0, speed=14.0)
        if second_fix:
            tk.on(COAST, -95.0, 10.0, speed=14.0)
        tk.on(COAST, -60.0, -20.0, speed=3.0)
        tk.go(COAST, 0.0, akko - 40.0, 20.0, -30.0, back)
        tk.stand(COAST, akko, home_s, -60.0, "stay")
        tk.go(COAST, akko, 25500.0, 20.0, -30.0)
        tk.stand(COAST, 25815.0, 60, -30.0)
        return tk
    return build


def fast_past_the_end(second_visit):
    """North on the coast line past its end at Nahariya (m 0), two fast fixes past the end; then two
    more, the first ones of the way back south to HaMifratz. Between the two pairs: two slow fixes
    past the end, or (second_visit) no fix to the zone of Akko, a stay there, and no fix back."""
    v, start = (30.0, 20000.0) if second_visit else (14.0, 12000.0)

    def build(bundle):
        akko = float(on_line(bundle, AKKO, COAST)["m"])
        tk = Drive(bundle)
        tk.stand(COAST, start, 30, 30.0)
        tk.go(COAST, start, 28.0, v, 30.0)
        tk.on(COAST, -42.0, 30.0, speed=v)
        tk.on(COAST, -95.0, 10.0, speed=v)
        if second_visit:
            tk.go(COAST, 0.0, akko - 40.0, 20.0, -30.0, "dark")
            tk.stand(COAST, akko, 1800, -60.0, "stay")
            tk.go(COAST, akko, 0.0, 20.0, -30.0, "dark")
        else:
            tk.on(COAST, -60.0, -20.0, speed=3.0)
            tk.on(COAST, -61.0, -20.0, speed=3.0)
        tk.on(COAST, -50.0, 5.0, speed=12.0)
        tk.on(COAST, -60.0, 5.0, speed=12.0)
        tk.go(COAST, 0.0, 25500.0, 20.0, -30.0)
        tk.stand(COAST, 25815.0, 60, -30.0)
        return tk
    return build


def motzkin(second_fix=True):
    """North on the coast line into the zone of Kiryat Motzkin; the last fast fix comes twice. No
    fix for 20 s, a home in the zone of Kiryat Haim, and south to Haifa."""
    def build(bundle):
        home = on_line(bundle, KIRYAT_HAIM, COAST)["zone_m"][0] + 60.0
        tk = Drive(bundle)
        tk.stand(COAST, 25815.0, 30, 30.0)
        tk.go(COAST, 25815.0, on_line(bundle, KIRYAT_MOTZKIN, COAST)["zone_m"][1] - 60.0, 15.0, 30.0)
        if second_fix:
            tk.same_again(15.0)
        tk.none(4)
        tk.stand(COAST, home, 1800, -60.0, "stay")
        tk.go(COAST, home, 38000.0, 18.0, -30.0)
        tk.stand(COAST, 38821.0, 60, -30.0)
        return tk
    return build


def beit_shean(back, second_fix=True):
    """East on the Emek line past its end at Beit Shean, back west 23 km to a home in the zone of
    Afula, and on to Migdal HaEmek. Up to geometry 2026-12-20.2 the zone of Beit Shean ended 0.5 m
    before the line's end, and the turn was cut there."""
    def build(bundle):
        end = bundle.by_id[EMEK].length_m
        edge = on_line(bundle, AFULA, EMEK)["zone_m"][1]
        tk = Drive(bundle)
        tk.stand(EMEK, end - 9000.0, 30, 30.0)
        tk.go(EMEK, end - 9000.0, end - 28.0, 14.0, 30.0)
        tk.on(EMEK, end + 42.0, 30.0, speed=14.0)
        if second_fix:
            tk.on(EMEK, end + 95.0, 10.0, speed=14.0)
        tk.on(EMEK, end + 60.0, -20.0, speed=3.0)
        tk.go(EMEK, end, edge - 100.0, 24.0, -30.0, back)
        tk.stand(EMEK, edge - 150.0, 1800, -60.0, "stay")
        tk.go(EMEK, edge - 150.0, 25300.0, 24.0, -30.0)
        tk.stand(EMEK, 25164.0, 60, -30.0)
        return tk
    return build


ON_FROM_AKKO = [(AKKO, HAMIFRATZ)]
ON_FROM_HAIM = [(KIRYAT_HAIM, "haifa-bat-galim")]
ON_FROM_AFULA = [(AFULA, "migdal-haemek")]
ON_FROM_NAHARIYA = [("nahariya", HAMIFRATZ)]
ROWS = [  # (name, build, ride pairs, stored[, (first tick, last tick) of every leg])
    ("nahariya", nahariya(), ON_FROM_AKKO, True),
    ("nahariya-one-fix-past-the-end", nahariya(second_fix=False), ON_FROM_AKKO, True),
    ("nahariya-no-fix-on-the-way-back", nahariya(back="dark"), ON_FROM_AKKO, True),
    ("nahariya-3600s", nahariya(home_s=3600), ON_FROM_AKKO, False),
    ("kiryat-motzkin", motzkin(), ON_FROM_HAIM, True),
    ("kiryat-motzkin-no-repeated-fix", motzkin(second_fix=False), ON_FROM_HAIM, True),
    ("beit-shean", beit_shean("no_speed"), ON_FROM_AFULA, True),
    ("beit-shean-no-fix-on-the-way-back", beit_shean("dark"), ON_FROM_AFULA, True),
    ("beit-shean-one-fix-past-the-end", beit_shean("no_speed", second_fix=False), ON_FROM_AFULA, True),
    ("nahariya-way-back-starts-past-the-end", fast_past_the_end(False), ON_FROM_NAHARIYA, True, [(6, 178), (181, 437)]),
    ("nahariya-second-visit-past-the-end", fast_past_the_end(True), ON_FROM_NAHARIYA, True, [(6, 140), (679, 935)]),
]


def stay_seconds(res, labels):
    return 5 * sum(labels[s["tick"]] == "stay" for x in res["rides"] for s in x["samples"])


def trace(row, bundle, geom):
    """(recording, labels, check) of a row."""
    _, build, pairs, _, *legs = row
    tk = build(bundle)

    def check(res):
        got = [(x["first_tick"], x["last_tick"]) for x in res["legs"]]
        return res["status"] == "ok" and stay_seconds(res, tk.labels) == 0 and legs in ([], [got]) and \
            [(x["from_station"], x["to_station"]) for x in res["rides"]] == pairs
    return tk.recording(geom), tk.labels, check


CASES = [{"id": f"turntie-{r[0]}", "rule": "F5", "build": lambda bundle, geom, r=r: trace(r, bundle, geom)}
         for r in ROWS if r[3]]
