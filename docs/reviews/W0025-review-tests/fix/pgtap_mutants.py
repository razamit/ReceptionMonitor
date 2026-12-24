"""Review of the zone edge fix (ticket 0050), point 4: does pgTAP notice a wrong rule?

Each mutant changes one place of a function of migrations 20261223300150 or 20261223300300. The
function is replaced inside a transaction, the named pgTAP files run in it, and all is rolled back.
A mutant is caught when a file reports a `not ok`. Usage, from the repository root, with the local
database of the worktree running:

    python docs/reviews/W0025-review-tests/fix/pgtap_mutants.py postgresql://postgres:postgres@127.0.0.1:PORT/postgres [name ...]
"""
import pathlib
import re
import sys

import psycopg

ROOT = pathlib.Path(__file__).resolve().parents[4]
MIG = ROOT / "supabase" / "migrations"
LEGS = "20261223300300_w0025_recheck_legs.sql"
# name: (migration, function, old text, new text, pgTAP files)
MUTANTS = {
    "none": (LEGS, "leg_recheck", "", "", ["20_recheck_zone_edge", "19_recheck_rides", "18_recheck_pieces"]),
    "restart-at-a": (LEGS, "leg_recheck", "last_touch[part.a - 1] > stop_to", "last_touch[part.a] > stop_to",
                     ["20_recheck_zone_edge", "19_recheck_rides"]),
    "restart-at-stop-end": (LEGS, "leg_recheck", "last_touch[part.a - 1] > stop_to", "last_touch[part.a - 1] >= stop_to",
                            ["20_recheck_zone_edge", "19_recheck_rides"]),
    "h2-with-the-sum": (LEGS, "leg_recheck", "part.stop and ts[part.b] - ts[part.a] <= max_stop, false) then",
                        "part.stop and stop_s + ts[part.b] - ts[part.a] <= max_stop + stop_n, false) then",
                        ["20_recheck_zone_edge"]),
    "stand-step-not-slow": (LEGS, "leg_recheck", "not c.chained and coalesce(k.l + slack < vmin * (k.d - 1), true)",
                            "not c.chained", ["20_recheck_zone_edge"]),
    "s1-no-speed-ends-chain": (LEGS, "chain_length", "coalesce(p_speeds[n + 2] >= p_vmin, true)",
                               "coalesce(p_speeds[n + 2] >= p_vmin, false)", ["20_recheck_zone_edge", "18_recheck_pieces"]),
}


def function_sql(migration, name):
    text = (MIG / migration).read_text()
    found = re.search(r"create function app\." + name + r"\(.*?\n\$\$;\n", text, re.S)
    return found.group(0).replace("create function", "create or replace function", 1)


def run(url, name):
    migration, fn, old, new, files = MUTANTS[name]
    sql = function_sql(migration, fn)
    assert old in sql, name
    out = []
    for f in files:
        body = (ROOT / "supabase" / "tests" / f"{f}.test.sql").read_text()
        body = re.sub(r"^begin;", "", body.strip(), count=1, flags=re.M)
        body = re.sub(r"rollback;\s*$", "", body)
        bad, total = [], 0
        with psycopg.connect(url) as c:
            cur = c.cursor()
            cur.execute("set search_path = public, extensions")
            cur.execute(sql.replace(old, new) if old else sql)
            cur.execute(body)
            while True:
                if cur.description:
                    for row in cur.fetchall():
                        for line in str(row[0]).splitlines():
                            total += line.startswith(("ok ", "not ok "))
                            if line.startswith("not ok") or line.startswith("# Looks like"):
                                bad.append(line[:110])
                if not cur.nextset():
                    break
            c.rollback()
        out.append(f"{name} | {f} | {total} assertions | {len(bad)} bad" + "".join("\n    " + b for b in bad[:6]))
    return out


if __name__ == "__main__":
    for mutant in sys.argv[2:] or MUTANTS:
        print("\n".join(run(sys.argv[1], mutant)), flush=True)
