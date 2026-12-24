"""Reviewer's own reading of rules C, D, F and G (plan section 1), brute force, on exact positions.
A sample: dict t, src, v (None = no speed), lines [..], ms [..]."""
E = 3.0
VMIN = 8.0
GAP = 15
MINFIX = 3
ADV = 60.0
STAY = 180
STOP = 480

def sgn(x): return (x > 0) - (x < 0)

class Model:
    def __init__(self, geo):
        self.g = geo

    def step(self, a, b):
        best = None
        for la, ma in zip(a["lines"], a["ms"]):
            for lb, mb in zip(b["lines"], b["ms"]):
                d = self.g.step(la, ma, lb, mb)
                if d is None: continue
                if best is None or d > best[0]:
                    best = (d, la if la == lb else None, sgn(mb - ma) if la == lb else 0)
        return best or (None, None, 0)

    @staticmethod
    def stretches(steps):
        k = 0; line = None; d = 0; first = True
        for (L, ln, dr, D) in steps:
            if ln is None:
                k += 1; line = None; d = 0
            elif first or line != ln:
                k += 1; line = ln; d = dr
            elif dr != 0 and d != 0 and dr != d:
                k += 1; d = dr
            elif dr != 0:
                d = dr
            first = False
        return k

    def slow(self, steps, more=0.0):
        """steps: list of (L, line, dir, D). Any part of the row."""
        n = len(steps)
        for i in range(n):
            for j in range(i, n):
                part = steps[i:j + 1]
                if any(s[0] is None for s in part): return True
                if sum(s[0] for s in part) + 2 * E * self.stretches(part) < VMIN * (sum(s[3] for s in part) - 1 - more):
                    return True
        return False

    def places(self, s, tol):
        """(touched, held): places whose zone grown by tol holds one kept line; shrunk by tol holds all."""
        touched = set(); cnt = {}
        for i, (l, m) in enumerate(zip(s["lines"], s["ms"])):
            for (p, zl, z0, z1) in self.g.zones:
                if zl != l: continue
                if z0 - tol <= m <= z1 + tol: touched.add(p)
                if z0 + tol <= m <= z1 - tol: cnt.setdefault(p, set()).add(i)
        held = {p for p, ii in cnt.items() if len(ii) == len(s["lines"])}
        return touched, held

    def check(self, ride):
        n = len(ride)
        gi = [i for i, s in enumerate(ride) if s["src"] == "gps"]
        g = [ride[i] for i in gi]
        m = len(g)
        st = []
        for k in range(m - 1):
            L, ln, dr = self.step(g[k], g[k + 1])
            st.append((L, ln, dr, g[k + 1]["t"] - g[k]["t"]))
        bad_c = False
        # gap rule
        def gap_bad(a, b):
            L, _, _ = self.step(a, b); D = b["t"] - a["t"]
            return L is None or (D > GAP and L + 2 * E < VMIN * (D - 1))
        for k in range(m - 1):
            if st[k][0] is None or (st[k][3] > GAP and st[k][0] + 2 * E < VMIN * (st[k][3] - 1)):
                bad_c = True
        ends = []
        if m == 0:
            if n >= 2: ends.append((0, n - 1))
        else:
            if gi[0] > 0: ends.append((0, gi[0]))
            if gi[-1] < n - 1: ends.append((gi[-1], n - 1))
        for a, b in ends:
            if ride[a]["src"] != "extrapolated" and ride[b]["src"] != "extrapolated" and gap_bad(ride[a], ride[b]):
                bad_c = True
        bad_d = False
        if m >= 2:
            fast = [s["v"] is not None and s["v"] >= VMIN for s in g]
            moving = [None] * m   # group number
            rows = []
            k = 0
            while k < m:
                if not fast[k]: k += 1; continue
                j = k
                while j + 1 < m and fast[j + 1] and st[j][3] <= GAP: j += 1
                rows.append((k, j)); k = j + 1
            gn = 0
            for (a, b) in rows:
                ss = st[a:b]
                ok = a == 0 or b == m - 1
                if not ok and b - a + 1 >= MINFIX and all(s[0] is not None for s in ss):
                    ok = sum(s[0] for s in ss) >= ADV - 2 * E * self.stretches(ss)
                if ok:
                    gn += 1
                    for i in range(a, b + 1): moving[i] = gn
            mv = [i for i in range(m) if moving[i] is not None]
            parts = []   # (a, b, between)
            if not mv:
                parts.append((0, m - 1, False))
            else:
                if mv[0] > 0: parts.append((0, mv[0], False))
                for x, y in zip(mv, mv[1:]):
                    if moving[x] != moving[y]: parts.append((x, y, True))
                if mv[-1] < m - 1: parts.append((mv[-1], m - 1, False))
            tp = [self.places(s, E) for s in g]
            # chain by definition
            def chainlike_end(s):   # steps s..m-2 towards the end
                for k in range(s, m - 1):
                    if st[k][3] > GAP: return False
                    v = g[k + 1]["v"]
                    if v is not None and v < VMIN: return False
                row = []
                for k in range(s, m - 1):
                    if g[k + 1]["v"] is None: row.append(st[k])
                    else:
                        if row and self.slow(row): return False
                        row = []
                return not (row and self.slow(row))
            def chainlike_start(s):  # steps 0..s towards the start
                for k in range(0, s + 1):
                    if st[k][3] > GAP: return False
                    v = g[k]["v"]
                    if v is not None and v < VMIN: return False
                row = []
                for k in range(s, -1, -1):
                    if g[k]["v"] is None: row.append(st[k])
                    else:
                        if row and self.slow(row): return False
                        row = []
                return not (row and self.slow(row))
            ce = [chainlike_end(s) for s in range(m - 1)]
            cs = [chainlike_start(s) for s in range(m - 1)]
            stops = []   # (last sample, seconds)
            for (a, b, between) in parts:
                row = []; failed = False
                for k in range(a, b):
                    good = (st[k][3] <= GAP and bool(tp[k][0] & tp[k + 1][0])) \
                        or (ce[k] and g[k + 1]["v"] is not None) or (cs[k] and g[k]["v"] is not None)
                    if good:
                        if row and self.slow(row): failed = True
                        row = []
                    else:
                        row.append(st[k])
                if row and self.slow(row): failed = True
                if failed:
                    ok = between and all(st[k][3] <= GAP for k in range(a, b))
                    if ok:
                        common = set(g[a]["lines"])
                        for i in range(a, b + 1): common &= set(g[i]["lines"])
                        found = False
                        for ln in common:
                            ms = [mm for i in range(a, b + 1) for l, mm in zip(g[i]["lines"], g[i]["ms"]) if l == ln]
                            lo, hi = min(ms), max(ms)
                            if not any(zl == ln and max(lo, z0 + E) <= min(hi, z1 - E) for (_, zl, z0, z1) in self.g.zones):
                                found = True
                        ok = found
                    if ok:
                        z = max([i for i in range(0, b + 1) if tp[i][0]], default=None)
                        earlier = [s for s in stops if z is None or s[0] > z]
                        secs = g[b]["t"] - g[a]["t"]
                        ok = secs + sum(s[1] for s in earlier) <= STOP + len(earlier)
                        if ok:
                            stops = earlier + [(b, secs)]
                    if not ok:
                        bad_c = True
                        break
            # D
            for (a, b, between) in parts:
                if all(ce[k] for k in range(a, b)) or all(cs[k] for k in range(a, b)):
                    continue
                span = {}
                for i in range(a, b + 1):
                    for p in tp[i][1]:
                        lo, hi = span.get(p, (g[i]["t"], g[i]["t"]))
                        span[p] = (min(lo, g[i]["t"]), max(hi, g[i]["t"]))
                if any(hi - lo > STAY for lo, hi in span.values()): bad_d = True
        # F
        bad_f = False
        marks = sorted(set(gi) | {0, n - 1})
        for x, y in zip(marks, marks[1:]):
            if y <= x + 1 or ride[x + 1]["src"] == "extrapolated": continue
            X, Y = ride[x], ride[y]; D = Y["t"] - X["t"]
            okpair = False
            for la, ma in zip(X["lines"], X["ms"]):
                for lb, mb in zip(Y["lines"], Y["ms"]):
                    L = self.g.step(la, ma, lb, mb)
                    if L is None or D - 1 == 0: continue
                    tol = L / (D - 1) + 2 * E
                    allok = True
                    for s in ride[x + 1:y]:
                        u = s["t"] - X["t"]
                        if not any((d1 := self.g.step(la, ma, lk, mk)) is not None and (d2 := self.g.step(lk, mk, lb, mb)) is not None
                                   and abs(d1 - L * u / D) <= tol and abs(d2 - L * (D - u) / D) <= tol
                                   for lk, mk in zip(s["lines"], s["ms"])):
                            allok = False; break
                    if allok: okpair = True
            if not okpair: bad_f = True
        # G
        longest = 0; since = None; gnull = False
        out = [not self.places(s, 0)[0] for s in ride]
        for i in range(n - 1):
            L, _, _ = self.step(ride[i], ride[i + 1]); D = ride[i + 1]["t"] - ride[i]["t"]
            if L is None: gnull = True; break
            if L < VMIN * D and out[i] and out[i + 1]:
                if since is None: since = ride[i]["t"]
                longest = max(longest, ride[i + 1]["t"] - since)
            else:
                since = None
        return ([x for x, b in (("C", bad_c), ("D", bad_d), ("F", bad_f)) if b], None if gnull else longest)
