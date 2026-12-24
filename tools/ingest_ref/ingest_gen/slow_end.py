"""The accepted limit of 2026-12-24 on slow ends (docs/plans/2026-12-23-server-recheck.md, "Limit of any
server check"): at an end of the ride, interpolated samples of at most 15 s in all, with no gps sample
among them, may be slower than a train.

`slow_end_s` says whether the one stretch that a rule condemns is exactly that. It looks at the uploaded
samples; the caller gives the stretch, which it knows from the recording (supabase/harness/older_filters.py).
15 s is `f4_max_fix_gap_s`, the time from which the gap rule of C asks about a step."""

from __future__ import annotations

from .recordings import params


def slow_end_s(samples, held) -> int | None:
    """The seconds of the end, or None when the stretch is anything else. held: the indices of the
    samples that the condemned stretch and the ride have in common, the moving fix included."""
    p = params()["filter"]
    held = sorted(held)
    if len(held) < 2 or held != list(range(held[0], held[-1] + 1)):
        return None
    if held[-1] == len(samples) - 1:
        fix, others = held[0], held[1:]
    elif held[0] == 0:
        fix, others = held[-1], held[:-1]
    else:
        return None  # in the middle of the ride
    # The ride's last (first) gps sample is a visible moving group by itself when it is fast.
    if samples[fix]["loc_source"] != "gps" or (samples[fix].get("speed_mps") or 0) < p["f4_min_speed_mps"]:
        return None
    if any(samples[i]["loc_source"] != "interpolated" for i in others):
        return None
    seconds = samples[held[-1]]["t_offset_s"] - samples[held[0]]["t_offset_s"]
    return seconds if seconds <= p["f4_max_fix_gap_s"] else None
