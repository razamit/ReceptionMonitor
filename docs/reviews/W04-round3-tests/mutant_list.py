"""The reviewer's mutants of the third W04 round (run by mutants.py). Each is a list of
edits (file, old text, new text); the old text must occur exactly once in the file. A file
name without a slash is in tools/privacy_ref/privacy_ref/.

Kinds: "rule" breaks a rule; "edge" moves a comparison by its equal case; "port" is a
reading of SPEC.md or of the port list that a port author could take and the model does
not."""

MUTANTS = []


def m(mid, kind, what, *edits):
    MUTANTS.append({"id": mid, "kind": kind, "what": what, "edits": [tuple(e) for e in edits]})


GAP = 'if any(infos[y].t_ms - infos[x].t_ms > p["f4_max_fix_gap_s"] * 1000 for x, y in zip(between, between[1:])):'
DIRS = "if groups[max(member[a])].direction != groups[min(member[b])].direction:"
USABLE = 'if info.f1_ok and (info.cls != "on" or info.pos[0] != line or info.d > _track_stop_d(info, p)):'
ZONE = 'return not any(on["line"] == line and on["zone_m"][0] <= hi and lo <= on["zone_m"][1]'
ZONE2 = "                   for st in bundle.stations for on in st.on)"
LIMIT = 'return min(p["f5_track_stop_d_m"] + info.fix["acc_m"], p["f5_track_stop_max_d_m"])'
RESET = "        if any(station_at(bundle, infos[k].pos) for k in between):\n            stop_ms = 0"
TIME = 'elif (stop_ms + pair_ms <= p["f5_track_stop_max_s"] * 1000'

# ---- legs.py, _track_stop: the conditions -------------------------------------------------
m("L01", "edge", "in sight: a step of exactly 15 s ends the track stop",
  ("legs.py", GAP, GAP.replace("> p[", ">= p[")))
m("L02", "rule", "in sight: no limit on a step inside a track stop",
  ("legs.py", GAP, "if False:"))
m("L04", "rule", "direction: the two groups may differ",
  ("legs.py", DIRS, "if False:"))
m("L05", "port", "direction: of the first group holding a and the last holding b",
  ("legs.py", DIRS, "if groups[min(member[a])].direction != groups[max(member[b])].direction:"))
m("L06", "rule", "on the track: a fix placed on another line does not end it",
  ("legs.py", USABLE, USABLE.replace("info.pos[0] != line or ", "")))
m("L07a", "rule", "on the track: an off fix does not end it",
  ("legs.py", USABLE, USABLE.replace("info.f1_ok and (", 'info.f1_ok and info.cls != "off" and (')))
m("L07b", "rule", "on the track: a usable fix that F2 classes no fix does not end it",
  ("legs.py", USABLE, USABLE.replace("info.f1_ok and (", 'info.f1_ok and info.cls != "none" and (')))
m("L08", "edge", "on the track: d of exactly the limit ends it",
  ("legs.py", USABLE, USABLE.replace("info.d > _track", "info.d >= _track")))
m("L09", "rule", "on the track: no 40 m ceiling (20 m plus accuracy only)",
  ("legs.py", LIMIT, 'return p["f5_track_stop_d_m"] + info.fix["acc_m"]'))
m("L10", "rule", "on the track: the 40 m ceiling only (accuracy not looked at)",
  ("legs.py", LIMIT, 'return p["f5_track_stop_max_d_m"]'))
m("L11", "port", "on the track: d measured to the F8a line, not to the nearest track",
  ("legs.py", USABLE, USABLE.replace(
      "info.d > _track", 'bundle.by_id[line].distance(info.fix["lat"], info.fix["lon"])[0] > _track')))
m("L13", "edge", "no station: a zone that shares only its end with the stretch is not touched",
  ("legs.py", ZONE, ZONE.replace("<= hi and lo <=", "< hi and lo <")))
m("L14", "rule", "no station: only fixes placed in a zone count, not the stretch between fixes",
  ("legs.py", ZONE + "\n" + ZONE2, "return not any(station_at(bundle, infos[k].pos) for k in between)"))
m("L15", "port", "no station: the stretch from m of a to m of b, not smallest to largest m",
  ("legs.py", "ms = [infos[k].pos[1] for k in between]", "ms = [infos[a].pos[1], infos[b].pos[1]]"))
m("L16", "rule", "no station: zones of every line are compared by m alone",
  ("legs.py", ZONE, ZONE.replace('on["line"] == line and ', "")))
m("L17", "rule", "no station: condition off",
  ("legs.py", ZONE + "\n" + ZONE2, "return True"))

# ---- legs.py, train_stretches: the 480 s sum and its reset ---------------------------------
m("S01", "edge", "time: a sum of exactly 480 s cuts",
  ("legs.py", TIME, TIME.replace("pair_ms <= p[", "pair_ms < p[")))
m("S02", "rule", "time: every stop is judged alone, nothing adds up",
  ("legs.py", "                stop_ms += pair_ms", "                stop_ms += 0"))
m("S03", "rule", "reset: a fix in a station zone does not start the sum again",
  ("legs.py", RESET, RESET.replace("if any(", "if False and any(")))
m("S04", "port", "reset: only looked at for a pair of two groups, not for a pair inside a group",
  ("legs.py", RESET, RESET.replace("if any(", "if not (member[a] & member[b]) and any(")))
m("S05", "port", "reset: only when a or b is in a zone, not a fix between them",
  ("legs.py", RESET, RESET.replace("for k in between", "for k in (a, b)")))
m("S06", "port", "reset: after a cut the sum starts with the stop that cut, not with 0",
  ("legs.py", "                cur = []\n                stop_ms = 0", "                cur = []\n                stop_ms = pair_ms"))
m("S07", "port", "time: a pair of train steps that also meets the track stop conditions adds to the sum",
  ("legs.py", "                pass\n",
   "                stop_ms += pair_ms if _track_stop(a, b, between, groups, member, infos, bundle, p) else 0\n"))
m("S08", "port", "reset: looked at after the pair is judged, not before",
  ("legs.py", RESET + "\n", ""),
  ("legs.py", "        cur.append(b)\n    pieces.append(cur)",
   RESET + "\n        cur.append(b)\n    pieces.append(cur)"))

# ---- legs.py, split_legs: rule 1 and rule 2 ------------------------------------------------
STOP = 'if tb - ta > p["f5_station_stop_split_s"] * 1000:'
ONE = "if len(st) == 1 and None not in st:"
ENDS = "stop_fixes = [k for k in run.fixes if g.fixes[-1] <= k <= h.fixes[0]]"
m("R01", "edge", "rule 2: a stop of exactly 180 s splits",
  ("legs.py", STOP, STOP.replace("tb - ta >", "tb - ta >=")))
m("R02", "rule", "rule 2: the fixes may lie in several stations",
  ("legs.py", ONE, "if None not in st:"))
m("R03", "rule", "rule 2: fixes outside every zone count as one place too",
  ("legs.py", ONE, "if len(st) == 1:"))
m("R04", "port", "rule 2: G's last and H's first fix are left out of the station test",
  ("legs.py", ENDS, "stop_fixes = [k for k in run.fixes if g.fixes[-1] < k < h.fixes[0]]"))
m("R05", "edge", "rule 2: the latest tick wins a tie for the split tick",
  ("legs.py", "(abs(2 * infos[k].t_ms - mean2), k))", "(abs(2 * infos[k].t_ms - mean2), -k))"))
m("R06", "port", "rule 2: the split tick is chosen among on fixes, not among all ticks",
  ("legs.py", "cands = range(g.fixes[-1], h.fixes[0] + 1)", "cands = stop_fixes"))
m("R07", "port", "rule 1: the tick before H's fix also when that fix is in G as well",
  ("legs.py", "if best in h.fixes and best not in g.fixes:", "if best in h.fixes:"))
m("R08", "port", "rule 1: the split tick is G's last fix, not the tick before H's fix",
  ("legs.py", "best -= 1  #", "best = g.fixes[-1]  #"))
m("R09", "port", "rule 1: the split tick is the on fix before H's fix, not the tick before it",
  ("legs.py", "best -= 1  #", "best = max(k for k in run.fixes if k < best)  #"))

m("R10", "edge", "rule 1: the latest fix wins a tie for the largest P",
  ("legs.py", "(run.P[k] * g.direction, -k))", "(run.P[k] * g.direction, k))"))

# ---- classify.py: Progress P and the turn-off ------------------------------------------------
SIDE = "if sign(a[1] - a[2]) * sign(b[2] - b[1]) != s:"
FAR1 = 'if (bundle.by_id[b[0]].distance(*start)[0] > p["f2_corridor_m"]'
FAR2 = 'and bundle.by_id[a[0]].distance(*end)[0] > p["f2_corridor_m"]'
FAST = 'and point_distance(start, end) <= p["f7_max_fit_speed_mps"] * seconds):'
CROSS = "o *= crossing_sign(bundle, before, visit, seconds, p)"
m("C01", "rule", "turn-off: the side test looks at the other side of the junction",
  ("classify.py", SIDE, "if sign(a[2] - a[1]) * sign(b[2] - b[1]) != s:"))
m("C02", "edge", "turn-off: exactly 100 m from the new line is far enough",
  ("classify.py", FAR1, FAR1.replace("[0] > p[", "[0] >= p[")))
m("C03", "edge", "turn-off: exactly 100 m from the old line is far enough",
  ("classify.py", FAR2, FAR2.replace("[0] > p[", "[0] >= p[")))
m("C04", "edge", "turn-off: exactly 50 m/s is too fast",
  ("classify.py", FAST, FAST.replace("<= p[", "< p[")))
m("C05", "port", "turn-off: the 100 m and 50 m/s tests use the fixes, not their places on the lines",
  ("classify.py", "            _advance(cur, info.index, step,",
   '            _RAW[:] = [(last.fix["lat"], last.fix["lon"]), (info.fix["lat"], info.fix["lon"])]\n'
   "            _advance(cur, info.index, step,"),
  ("classify.py", "start, end = bundle.latlon((a[0], a[1])), bundle.latlon((b[0], b[2]))", "start, end = _RAW"),
  ("classify.py", "def _advance(run, idx, step, seconds, bundle, p):",
   "_RAW = []\n\n\ndef _advance(run, idx, step, seconds, bundle, p):"))
m("C06", "port", "turn-off: only for a step over two lines; a step over three uses the plain sign",
  ("classify.py", CROSS, "o *= (crossing_sign(bundle, before, visit, seconds, p) if len(step[2]) == 2\n"
   "                  else bundle.junction_sign(before[0], before[2], visit[0], visit[1]))"))
m("C07", "port", "turn-off: on a step over three lines the two ends are the two fixes' places",
  ("classify.py", CROSS, "o *= crossing_sign(bundle, before, visit, seconds, p, step[2])"),
  ("classify.py", "def crossing_sign(bundle, a, b, seconds, p):", "def crossing_sign(bundle, a, b, seconds, p, vs):"),
  ("classify.py", "start, end = bundle.latlon((a[0], a[1])), bundle.latlon((b[0], b[2]))",
   "start, end = bundle.latlon((vs[0][0], vs[0][1])), bundle.latlon((vs[-1][0], vs[-1][2]))"))
m("C08", "port", "turn-off: the side test passes when an end lies exactly at the junction",
  ("classify.py", SIDE, "if sign(a[1] - a[2]) * sign(b[2] - b[1]) == -s:"))
m("C09", "port", "Progress P: the first fix of a run has orientation -1",
  ("classify.py", "cur.orient[info.index] = 1", "cur.orient[info.index] = -1"))
m("C10", "rule", "Progress P: the sign is applied after the line is walked, not before",
  ("classify.py", "            o *= crossing_sign(bundle, before, visit, seconds, p)\n        P += o * (visit[2] - visit[1])\n",
   "            nxt = crossing_sign(bundle, before, visit, seconds, p)\n        P += o * (visit[2] - visit[1])\n"
   "        o *= nxt if before is not None else 1\n"))

# ---- geo.py: the junction sign and the distances of the turn-off ------------------------------
WAY = "return (lon2 - lon1) * kx, (lat2 - lat1) * ky"
m("G02", "port", "junction sign: the vectors are taken in degrees, without kx and ky",
  ("geo.py", WAY, "return (lon2 - lon1), (lat2 - lat1)"))
m("G03", "port", "junction sign: the vector runs from m to m + 50, not from m - 50",
  ("geo.py", "lat1, lon1 = line.point_at(m - JUNCTION_WAY_M)", "lat1, lon1 = line.point_at(m)"))
m("G04", "port", "junction sign: the points are not clamped to the line (a line end gives no vector)",
  ("geo.py", "        lat1, lon1 = line.point_at(m - JUNCTION_WAY_M)\n        lat2, lon2 = line.point_at(m + JUNCTION_WAY_M)\n",
   "        if m - JUNCTION_WAY_M < line.verts[0][2] or m + JUNCTION_WAY_M > line.verts[-1][2]:\n"
   "            return 0.0, 0.0\n"
   "        lat1, lon1 = line.point_at(m - JUNCTION_WAY_M)\n        lat2, lon2 = line.point_at(m + JUNCTION_WAY_M)\n"))
m("G06", "rule", "turn-off: the straight distance scales longitude with ky",
  ("geo.py", "dx, dy = (q[1] - p[1]) * kx, (q[0] - p[0]) * ky", "dx, dy = (q[1] - p[1]) * ky, (q[0] - p[0]) * ky"))
m("G07", "port", "turn-off: the straight distance takes kx and ky at the first point, not the mean latitude",
  ("geo.py", "kx, ky = scales((p[0] + q[0]) / 2.0)", "kx, ky = scales(p[0])"))
m("G08", "port", "same place: the merged station takes the id listed last",
  ("geo.py", "            for sid in present[1:]:\n                alias[sid] = present[0]",
   "            for sid in present[:-1]:\n                alias[sid] = present[-1]"))
m("G09", "port", "same place: the merged station is underground only when its first member is",
  ("geo.py", "            merged[sid].underground = merged[sid].underground or st.underground\n", ""))

m("G10", "port", "track graph: of two shortest paths of equal length the one found last is taken",
  ("geo.py", "if nd < dist.get(nxt, math.inf):", "if nxt not in done and nd <= dist.get(nxt, math.inf):"))

# ---- model.py and ends.py ----------------------------------------------------------------------
m("M01", "rule", "same place: no merge",
  ("model.py", '    bundle = bundle.same_place(p["f6_same_place"])\n', ""))
m("E01", "port", "F7: the heading uses the orientation of G, the last moving fix, not of F",
  ("ends.py", "heading = run.orient[F] * group.direction", "heading = run.orient[G] * group.direction"))
m("E02", "port", "F8: ticks are placed along the visits, 0 m lines included, not along the stretches",
  ("ends.py", "length, pieces, _ = run.steps[b]", "length, _, pieces = run.steps[b]"))
m("E03", "port", "F7: the heading takes the orientation of the leg's first on fix",
  ("ends.py", "heading = run.orient[F] * group.direction", "heading = run.orient[leg.fixes[0]] * group.direction"))
