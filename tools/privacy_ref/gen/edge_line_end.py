"""A tick placed past a line's end, on the real phone bundle (docs/reviews/W04-round3-recheck.md,
finding 7): a junction's m is a whole metre and can lie past the last vertex of its line."""

from __future__ import annotations

from privacy_ref.synth import Ticks

COAST = "coast"
PAST_M = 0.05


def past_the_line_end(bundle, geom):
    """A train south through Tel Aviv University: a fix in its zone, one tick without a fix, 35 s
    without a tick, a fix on the next line. F8 puts the tick without a fix 0.05 m past the end of
    the coast line, on the 0.1 m to the junction. The mistakes: a port that finds no segment there
    and fails (F11), and one that takes the position into the zone, which starts the ride at Savidor."""
    end, m_b = bundle.by_id[COAST].length_m, 700.0
    junction, m_j = next((m, n) for a, m, b, n in bundle.junctions if (a, b) == (COAST, "ayalon"))
    # the tick comes 5 s into a step of 40 s, so the step is 8 * d long, d from the first fix to it
    d = (junction - end - PAST_M + m_b - m_j) / 7
    m_a = end + PAST_M - d
    tk = Ticks(bundle)
    for i in range(20):
        tk.on(COAST, m_a - (20 - i) * 125.0, 3.0, speed=25.0)
    tk.on(COAST, m_a, 3.0, speed=25.0)
    gap = tk.none()
    tk.on("ayalon", m_b, 3.0, speed=20.0, gap_ms=35000)
    tk.ride("ayalon", m_b + 125.0, 12000.0, 25.0, 3.0)

    def check(res):
        if [(x["from_station"], x["to_station"]) for x in res["rides"]] != [("tel-aviv-university", "bat-yam-yoseftal")]:
            return False
        first = res["rides"][0]["samples"][0]
        return first["tick"] == gap and first["line"] == COAST and end < first["m"] < junction
    return tk.recording(geom), ["train"] * len(tk.ticks), check


CASES = [{"id": "line-end-tick-before-the-junction", "rule": "F8", "build": past_the_line_end}]
