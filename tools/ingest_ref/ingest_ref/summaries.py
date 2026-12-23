"""Events, segment rows and ride values of one processed ride: the reference for
app.ride_event_rows, app.process_ride and app.stage_ride (supabase/migrations). Input: the
samples in idx order as dicts of the contract's fields plus line_id, track_km and
segment_id (set by the server's snapping); a missing key or None is absent.

Unknown samples (decision 27, ticket 0027). rat, in_service, data_state and transport come
together or not at all. A sample without them was not read, and what the phone had then
is unknown:
- its seconds count neither as service nor as no service: `seconds`, no_service_s,
  no_data_s, connected_share and nr_share are of known samples only;
- the track from it to the next sample is not in track_km either, so dropouts_per_100km
  divides the dropouts seen by the distance on which one could have been seen;
- it is in no radio class row, only in the row "all" (sample_count, tests);
- a dropout (or no_data) run looks past it: the same state before and after an unknown
  stretch is one event, from the first to the last of its samples, since a second one was
  not seen to begin. Another state after it, or none, ends the event at the first unknown
  sample. An event never starts or ends inside a stretch of unknown samples;
- a radio type or cell that differs on its two sides makes no rat_change or cell_change:
  the change was not seen, so its time and place are unknown;
- test results in it count as in any other sample.
With no known second the shares are None, and with less than 1 km known the dropout rate
is None: the ride counts for its tests, not for its service.

Unread data state (ticket 0027, addition). in_service true with data_state "unknown" means
that the radio was read and the data state was not. It is service, not missing data:
- its seconds are in `seconds` and the track in track_km. They are in data_unknown_s, not
  in no_data_s, and connected_share leaves them out of its total. nr_share does not;
- a no_data run looks past it, as past an unknown sample. A dropout ends at it, because
  service was seen. Radio type and cell changes hold as in any other sample.
Out of service with data_state "unknown" is a dropout like any other.
"""

from __future__ import annotations

import statistics

MAX_GAP_S = 60
MIN_RATE_KM = 1
CLASSES = {"NR": "5G", "LTE": "4G", "3G": "3G", "2G": "2G", "NONE": "none"}
MEDIANS = ("rsrp", "rsrq", "rssi", "sinr", "nr_ss_rsrp", "nr_ss_rsrq", "nr_ss_sinr")


def known(s) -> bool:
    return s.get("rat") is not None


def state(s):
    """dropout, no_data, unread (in service, data state unknown) or None (connected). Known
    samples only."""
    if not s["in_service"]:
        return "dropout"
    return {"connected": None, "unknown": "unread"}.get(s["data_state"], "no_data")


def gaps(samples) -> list:
    """Seconds each sample stands for: to the next sample, at most 60; the last one 0."""
    ts = [s["t_offset_s"] for s in samples]
    return [min(b - a, MAX_GAP_S) for a, b in zip(ts, ts[1:])] + [0] * bool(ts)


# ---- events --------------------------------------------------------------------------------
def _event(kind, s, duration=None, frm=None, to=None):
    return {"kind": kind, "t_offset_s": s["t_offset_s"], "duration_s": duration, "line_id": s.get("line_id"),
            "track_km": s.get("track_km"), "segment_id": s.get("segment_id"), "from_value": frm, "to_value": to}


def _runs(samples):
    """(state, index of the first sample, index of the last) of every dropout and no_data run."""
    out, cur = [], None
    for i, s in enumerate(samples):
        if not known(s):
            continue
        st = state(s)
        if st == "unread":
            if not (cur and cur[0] == "dropout"):
                continue
            st = None  # service is back: the dropout is over, and no no_data run began
        if cur and cur[0] == st:
            cur[2] = i
            continue
        cur = [st, i, i]
        out.append(cur)
    return [r for r in out if r[0] is not None]


def _changes(a, b):
    """Radio type and cell changes between two samples in a row."""
    if not (known(a) and known(b)):
        return []
    out = []
    if a["in_service"] and b["in_service"] and a["rat"] != b["rat"]:
        out.append(("rat_change", a["rat"], b["rat"]))
    cells, pcis = (a.get("cell_id"), b.get("cell_id")), (a.get("pci"), b.get("pci"))
    if None not in cells:
        changed = cells[0] != cells[1]
    else:
        changed = None not in pcis and pcis[0] != pcis[1] and a["rat"] == b["rat"]
    if changed:
        frm, to = (str(c if c is not None else p) for c, p in zip(cells, pcis))
        out.append(("cell_change", frm, to))
    return out


def events(samples) -> list:
    at = {}
    for kind, first, last in _runs(samples):
        end = samples[min(last + 1, len(samples) - 1)]["t_offset_s"]
        at.setdefault(first, []).append(_event(kind, samples[first], end - samples[first]["t_offset_s"]))
    for i in range(1, len(samples)):
        for kind, frm, to in _changes(samples[i - 1], samples[i]):
            at.setdefault(i, []).append(_event(kind, samples[i], None, frm, to))
    return [e for i in sorted(at) for e in at[i]]


# ---- segment rows --------------------------------------------------------------------------
def _median(values):
    vs = [v for v in values if v is not None]
    return statistics.median(vs) if vs else None


def _latencies(rows):
    return [s.get("latency_ms") if s.get("probe_ok") else None for s in rows]


def _row(pairs) -> dict:
    rows = [s for s, _ in pairs]
    kn = [(s, sec) for s, sec in pairs if known(s)]
    out = {"sample_count": len(rows), "seconds": sum(sec for _, sec in kn),
           "no_service_s": sum(sec for s, sec in kn if state(s) == "dropout"),
           "no_data_s": sum(sec for s, sec in kn if state(s) == "no_data"),
           "data_unknown_s": sum(sec for s, sec in kn if state(s) == "unread"),
           "probe_count": sum(s.get("probe_ok") is not None for s in rows),
           "probe_fail_count": sum(s.get("probe_ok") is False for s in rows),
           "latency_med": _median(_latencies(rows)),
           "cell_ids": sorted({s["cell_id"] for s in rows if s.get("cell_id") is not None}) or None}
    for m in MEDIANS:
        out[f"{m}_med"] = _median(s.get(m) for s in rows)
    for d in ("down", "up"):
        out[f"{d}_test_count"] = sum(s.get(f"{d}_kbps") is not None for s in rows)
        out[f"{d}_kbps_med"] = _median(s.get(f"{d}_kbps") for s in rows)
    return out


def segment_connected_share(row):
    """The segment_stats value of one row: its share of the seconds whose data state is known."""
    secs = row["seconds"] - row["data_unknown_s"]
    return (secs - row["no_service_s"] - row["no_data_s"]) / secs if secs else None


def _grouped(samples, key) -> dict:
    groups = {}
    for s, sec in zip(samples, gaps(samples)):
        k = key(s)
        if k is not None:
            groups.setdefault(k, []).append((s, sec))
    return {k: _row(v) for k, v in groups.items()}


def class_rows(samples) -> dict:
    """(segment_id, radio class) -> row: what process_ride writes."""
    return _grouped(samples, lambda s: (s["segment_id"], CLASSES[s["rat"]])
                    if known(s) and s.get("segment_id") is not None else None)


def all_rows(samples) -> dict:
    """segment_id -> row of radio class "all": what staging writes, unknown samples included."""
    return _grouped(samples, lambda s: s.get("segment_id"))


def cap_counts(samples) -> tuple:
    """(ride_segments rows, ride_events rows) that the summary cap compares."""
    return len(class_rows(samples)), len(events(samples))


# ---- ride values ---------------------------------------------------------------------------
def ride_values(samples) -> dict:
    """The ride_summaries row: what route_stats reads."""
    pairs = [(s, sec) for s, sec in zip(samples, gaps(samples)) if known(s)]
    read = [(s, sec) for s, sec in pairs if state(s) != "unread"]
    total = lambda of: sum(sec for _, sec in of)  # noqa: E731
    share = lambda hit, of: total([p for p in of if hit(p[0])]) / total(of) if total(of) else None  # noqa: E731
    first = lambda s, a, b: s[a] if s.get(a) is not None else s.get(b)  # noqa: E731
    km = sum(abs(b["track_km"] - a["track_km"]) for a, b in zip(samples, samples[1:])
             if known(a) and a.get("line_id") is not None and a["line_id"] == b.get("line_id"))
    return {"sample_count": len(samples), "seconds": total(pairs), "track_km": km,
            "rsrp_med": _median(first(s, "rsrp", "nr_ss_rsrp") for s in samples),
            "sinr_med": _median(first(s, "sinr", "nr_ss_sinr") for s in samples),
            "latency_med": _median(_latencies(samples)),
            "down_kbps_med": _median(s.get("down_kbps") for s in samples),
            "up_kbps_med": _median(s.get("up_kbps") for s in samples),
            "connected_share": share(lambda s: state(s) is None, read),
            "nr_share": share(lambda s: s["rat"] == "NR", pairs),
            "dropouts": sum(e["kind"] == "dropout" for e in events(samples))}


def dropouts_per_100km(values):
    """The route_stats value of one ride, from its ride_values."""
    km = values["track_km"]
    return 100 * values["dropouts"] / km if km >= MIN_RATE_KM else None
