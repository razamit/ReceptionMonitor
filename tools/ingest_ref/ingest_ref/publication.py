"""Staging and weekly release (plan section 4, "Time, publication and identity"; section 5,
ride states): what W24's nightly and weekly jobs are tested against. The public state is
logical, one entry per public file kind; W24 maps it to files.

  rides        ride_id -> public ride record  (dumps and aggregates; changed weekly only)
  ride_files   ride_id -> public ride record  (one file per ride; added weekly, removed
               by the nightly job when the ride is deleted, by the weekly run when its
               filter version leaves the allowlist)
  field_stats  field -> {value: ride_count}    (weekly only)
  tombstones   sorted ride_ids of deleted rides that had been released (weekly only)
  releases     [{"batch", "rides"}] one entry per weekly run that released rides

Model definitions where the plan is silent (see INTERFACE.md):
- A weekly run releases processed, staged rides whose received week has ended and the
  week after it too (the run's date is at least the received Monday plus 14 days) and
  whose filter_version is in publish_filter_versions.
- Station pairs ignore direction everywhere.
- Small pair rule, decided once per ride (W30 review blocker 4): at the first weekly run
  where a ride is due and that releases rides, it is counted with the other undecided
  due rides of its own batch (received ISO week) on the same pair. A run under the
  minimum batch decides nothing, so deletions before the releasing run count (W30
  re-check, ticket 0020; changed by W24). Under small_pair_rides, it is held: it waits
  until the month of its batch has ended, then goes out with that month as its period.
  Otherwise it goes out with its week. The decision (ride["period_rule"], a column for
  W24) never changes, so held rides cannot later be counted into a week cell. The month
  of a batch is the month of its ISO week's Thursday, so every upload of one week gets
  the same month.
- Minimum release: when fewer than min_batch_rides rides are due, none are released and
  all wait for the next run (they pool with the next week's batch). Deleted rides and
  filter allowlist changes still take effect in that run.
- publish_batch of a released ride is the ISO week label of the run's date minus 14 days.
- field_stats: counts only (medians come from ride_segments, W24). A value is named when
  it has min_rides rides from min_pairs pairs in min_batches publish batches; an unnamed
  device_model folds into "<maker> (other models)", which is named by the same rule, and
  everything left goes to "other". Counts round down to count_round_to; zero rows go."""

from __future__ import annotations

import datetime as dt

from . import checks, clock

FIELDS = ("device_maker", "device_model", "os_version", "app_version", "operator_brand",
          "sim_operator", "roaming", "multi_sim", "budget_profile", "filter_version", "day_type")


def pair(ride):
    return tuple(sorted((ride["from_station"], ride["to_station"])))


def batch_pair(ride):
    """(received ISO week, station pair): the cell the small pair rule counts."""
    return clock.week_label(dt.date.fromisoformat(ride["received_date"])), pair(ride)


def brand(mccmnc):
    plmn = checks.operators()[0].get(mccmnc) if mccmnc else None
    return (plmn.get("brand") or plmn["operator"]) if plmn else "other"


def started_local(ride):
    epoch, _ = clock.parse_started_hour(ride["header"]["started_hour"])
    return clock.to_local(epoch)


def public_record(rid, ride):
    h = ride["header"]
    return {"ride_id": rid, "from_station": ride["from_station"], "to_station": ride["to_station"],
            "period": ride["period"], "day_part": clock.day_part(started_local(ride).hour),
            "network_group": checks.network_group(h["operator_mccmnc"]),
            "platform": h["platform"], "trust": ride["trust"],
            "schema_version": h["schema_version"], "geom_version": h["geom_version"],
            "duration_s": h["duration_s"], "sample_count": h["sample_count"],
            "test_bytes_down": h["test_bytes_down"], "test_bytes_up": h["test_bytes_up"]}


def field_value(field, ride):
    h = ride["header"]
    if field in ("sim_operator", "roaming", "multi_sim") and h["platform"] != "android":
        return None
    return {"device_maker": lambda: h["device_maker"], "device_model": lambda: h["device_model"],
            "os_version": lambda: f"{h['platform']} {h['os_version']}",
            "app_version": lambda: f"{h['platform']} {h['app_version']}",
            "operator_brand": lambda: brand(h["operator_mccmnc"]),
            "sim_operator": lambda: brand(h.get("sim_mccmnc")),
            "roaming": lambda: str(h["roaming"]).lower(),
            "multi_sim": lambda: str(h["multi_sim"]).lower(),
            "budget_profile": lambda: h["budget_profile"],
            "filter_version": lambda: str(h["filter_version"]),
            "day_type": lambda: clock.day_type(started_local(ride).date())}[field]()


class Publication:
    def __init__(self):
        self.public = {"rides": {}, "ride_files": {}, "field_stats": {}, "tombstones": [],
                       "releases": []}

    # ---- nightly ----------------------------------------------------------------------
    def stage(self, server):
        today = clock.date_str(server.now)
        for rid, ride in server.rides.items():
            if ride["status"] == "processed" and ride["staged_on"] is None:
                ride["staged_on"] = today
                server.files["staged"].add(rid)
        for rid, t in server.tombstones.items():
            if t["was_published"]:
                self.public["ride_files"].pop(rid, None)

    # ---- weekly -----------------------------------------------------------------------
    def weekly(self, server):
        cfg, pc = server.cfg, server.cfg["publication"]
        today = clock.local_date(server.now)
        allowed = set(cfg["publish_filter_versions"])
        due = [(rid, r) for rid, r in sorted(server.rides.items())
               if r["status"] == "processed" and r["staged_on"] is not None
               and r["header"]["filter_version"] in allowed
               and today >= clock.week_monday(dt.date.fromisoformat(r["received_date"]))
               + dt.timedelta(days=14)]
        cells = {}
        undecided = [r for _, r in due if r.get("period_rule") is None]
        for r in undecided:
            cells[batch_pair(r)] = cells.get(batch_pair(r), 0) + 1
        rule = {id(r): r.get("period_rule") or
                ("month" if cells[batch_pair(r)] < pc["small_pair_rides"] else "week") for _, r in due}
        release = []
        for rid, r in due:
            if rule[id(r)] == "month":
                month = clock.batch_month(dt.date.fromisoformat(r["received_date"]))
                if today >= clock.next_month(month):
                    release.append((rid, r, clock.month_label(month)))
            else:
                release.append((rid, r, clock.week_label(started_local(r).date())))
        if len(release) >= pc["min_batch_rides"]:
            for r in undecided:  # decided only in a run that releases (W30 re-check)
                r["period_rule"] = rule[id(r)]
            batch = clock.week_label(today - dt.timedelta(days=14))
            for rid, r, period in release:
                r.update(status="published", publish_batch=batch, period=period,
                         published_on=today.isoformat())
                server.files["staged"].discard(rid)
            self.public["releases"].append({"batch": batch, "rides": len(release)})
        self._rebuild(server, allowed)
        return len(release) if len(release) >= pc["min_batch_rides"] else 0

    def _rebuild(self, server, allowed):
        visible = {rid: r for rid, r in sorted(server.rides.items())
                   if r["status"] == "published" and r["header"]["filter_version"] in allowed}
        records = {rid: public_record(rid, r) for rid, r in visible.items()}
        self.public["rides"] = records
        self.public["ride_files"] = dict(records)
        self.public["field_stats"] = field_stats(visible, server.cfg["publication"])
        self.public["tombstones"] = sorted(rid for rid, t in server.tombstones.items()
                                           if t["was_published"])


def field_stats(visible, pc):
    def named(rs):
        return (len(rs) >= pc["field_value_min_rides"]
                and len({pair(r) for r in rs}) >= pc["field_value_min_pairs"]
                and len({r["publish_batch"] for r in rs}) >= pc["field_value_min_batches"])

    out = {}
    for field in FIELDS:
        groups = {}
        for r in visible.values():
            v = field_value(field, r)
            if v is not None:
                groups.setdefault(v, []).append(r)
        rows, rest = {}, []
        for v, rs in groups.items():
            (rows.__setitem__(v, len(rs)) if named(rs) else rest.extend(rs))
        if field == "device_model":
            folds = {}
            for r in rest:
                folds.setdefault(f"{r['header']['device_maker']} (other models)", []).append(r)
            rest = []
            for v, rs in folds.items():
                (rows.__setitem__(v, len(rs)) if named(rs) else rest.extend(rs))
        if rest:
            rows["other"] = rows.get("other", 0) + len(rest)
        step = pc["count_round_to"]
        out[field] = {v: n // step * step for v, n in sorted(rows.items()) if n // step}
    return out
