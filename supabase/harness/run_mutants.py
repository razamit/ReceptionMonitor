"""Mutants of the server re-check: which faults in the SQL would no test notice?
(docs/plans/2026-12-23-server-recheck.md, section 5 "Mutants"; docs/reports/W0025.md, section S8-1.)

  tools/ingest_ref/.venv/bin/python supabase/harness/run_mutants.py [--only TEXT ...] [--workers 6]
  ... --random "run_privacy_fixtures.py legs --count 1000 --seed 5" [--random ...] --only TEXT

A mutant is one function of the migrations 20261223300000 to 20261223300400 with one piece of its text
replaced (mutants_track.py, mutants_ends.py, mutants_legs.py). It is never written to the database of
the stack: the script copies that database, one copy per worker, and drops the copies at the end.

- Without --random each mutant meets supabase/tests, the files that CI runs. It is applied inside the
  transaction of each file, which the file rolls back. Caught: a test fails, the file stops with an
  error, or it runs out of time. The first file that catches it is the last one that runs.
- With --random each mutant is written to a copy and the given commands of this folder run against it, a
  worker for each mutant. Afterwards the function is put back and its text compared.

Before the mutants the same tests run on the unchanged functions; they have to pass. A mutant with
`equivalent` changes no answer, for the reason given there; it is run all the same and has to survive.
Exit code 1 when a mutant survives that is not named so, when one that is named so is caught, or when the
text to replace is not in the function exactly once.
Needs docker (psql of the stack's container, --container) and RM_DB_URL."""

from __future__ import annotations

import argparse
import concurrent.futures
import os
import queue
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg

import mutants_ends
import mutants_legs
import mutants_track
from rpcdb import DSN, REPO, RIDE_TABLES

HARNESS = REPO / "supabase" / "harness"
# The files of the re-check go first.
TESTS = sorted((REPO / "supabase" / "tests").glob("*.sql"), key=lambda p: (p.name[:2] not in ("16", "17", "18", "19", "20"), p.name))
FUNCTION = """select p.oid::regprocedure::text, pg_get_functiondef(p.oid) from pg_proc p
join pg_namespace n on n.oid = p.pronamespace where n.nspname || '.' || p.proname = %s"""


def all_mutants():
    for group in (mutants_track, mutants_ends, mutants_legs):
        for name, fn, old, new, *more in group.MUTANTS:
            yield dict(name=name, fn=fn if "." in fn else "app." + fn, old=old, new=new, **(more[0] if more else {}))


def mutate(conn, mutant) -> tuple[str, str]:
    """The function's own definition and the mutant's."""
    rows = conn.execute(FUNCTION, (mutant["fn"],)).fetchall()
    if len(rows) != 1:
        raise SystemExit(f"{mutant['name']}: {len(rows)} functions {mutant['fn']}")
    source = rows[0][1]
    if source.count(mutant["old"]) != mutant.get("times", 1) or mutant["old"] == mutant["new"]:
        raise SystemExit(f"{mutant['name']}: the text is {source.count(mutant['old'])} times in {mutant['fn']}")
    if "nth" in mutant:  # only this one of `times`
        parts = source.split(mutant["old"])
        k = mutant["nth"]
        return source, mutant["old"].join(parts[:k]) + mutant["new"] + mutant["old"].join(parts[k:])
    return source, source.replace(mutant["old"], mutant["new"])


def url_of(name: str) -> str:
    return urlunsplit(urlsplit(DSN)._replace(path="/" + name))


class Copies:
    """Copies of the stack's database, made and dropped by its superuser."""

    def __init__(self, container: str, n: int):
        self.container, self.names = container, [f"mutant_{k}" for k in range(n)]
        self.source = urlsplit(DSN).path.lstrip("/")

    def admin(self, *statements: str, check=True):
        args = [x for s in statements for x in ("-c", s)]
        subprocess.run(["docker", "exec", self.container, "psql", "-U", "supabase_admin", "-d", "template1", "-qX",
                        "-v", "ON_ERROR_STOP=1", *args], check=check, capture_output=True)

    def __enter__(self):
        for name in self.names:
            for attempt in range(5):  # a background worker may come back between the two
                try:
                    self.admin(f"select pg_terminate_backend(pid) from pg_stat_activity where datname = '{self.source}'",
                               f"drop database if exists {name} with (force)",
                               f"create database {name} template {self.source} owner postgres")
                    break
                except subprocess.CalledProcessError as error:
                    if attempt == 4:
                        raise SystemExit(error.stderr.decode()) from error
                    time.sleep(1)
            with psycopg.connect(url_of(name)) as conn:  # the harness leaves its last ride and a test clock
                conn.execute("truncate " + ", ".join(RIDE_TABLES) + " cascade")
        return self

    def __exit__(self, *_):
        for name in self.names:
            self.admin(f"drop database if exists {name} with (force)", check=False)


def run_file(copies: Copies, db: str, path: Path, definition: str, limit_s: int) -> str | None:
    """What fails in one test file with this definition in place, or None."""
    script = f"begin;\nset local statement_timeout = '{limit_s}s';\n{definition};\n{path.read_text()}"
    res = subprocess.run(["docker", "exec", "-i", copies.container, "psql", "-U", "postgres", "-d", db, "-qAtX",
                          "-v", "ON_ERROR_STOP=1"], input=script, capture_output=True, text=True)
    bad = re.findall(r"^not ok \d+ - (.*)$", res.stdout, re.M)
    if bad:
        return f"{path.name[:2]}: {len(bad)} fail, first '{bad[0]}'"
    if res.returncode:
        return f"{path.name[:2]}: " + next((x for x in res.stderr.splitlines() if "ERROR" in x), res.stderr[-200:])
    plan = re.search(r"^1\.\.(\d+)$", res.stdout, re.M)
    n = len(re.findall(r"^ok \d+", res.stdout, re.M))
    return None if plan and int(plan[1]) == n else f"{path.name[:2]}: {n} tests of {plan and plan[1]}"


def by_pgtap(copies, db, mutant, limit_s):
    with psycopg.connect(url_of(db), autocommit=True) as conn:
        definition = mutate(conn, mutant)[1] if mutant else "select"
    for path in TESTS:
        if caught := run_file(copies, db, path, definition, limit_s):
            return caught
    return None


def by_random(db, mutant, commands):
    """The commands against a copy that holds the mutant, then the function as it was."""
    with psycopg.connect(url_of(db), autocommit=True) as conn:
        source, definition = mutate(conn, mutant) if mutant else ("select", "select")
        conn.execute(definition)
        found = []
        try:
            for command in commands:
                script, *args = command.split()
                res = subprocess.run([sys.executable, "-B", str(HARNESS / script), *args], capture_output=True, text=True,
                                     env=dict(os.environ, RM_DB_URL=url_of(db)))
                if res.returncode:
                    lines = [x for x in res.stdout.splitlines() if x.startswith("FAIL") or "unexplained" in x]
                    found.append(f"{' '.join(command.split()[:2])}: {(lines or res.stderr.splitlines() or ['?'])[-1][:160]}")
                    break
        finally:
            conn.execute(source)
        if mutant and mutate(conn, mutant)[0] != source:
            raise SystemExit(f"{mutant['name']}: the function is not back")
    return found[0] if found else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", action="append", default=[], help="mutants with this text in their name")
    ap.add_argument("--random", action="append", default=[], help="a command of this folder, in place of pgTAP")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit-s", type=int, default=120, help="time for one statement of a test file")
    ap.add_argument("--container", default=os.environ.get("RM_DB_CONTAINER", "supabase_db_receptionmonitor"))
    a = ap.parse_args()
    mutants = [m for m in all_mutants() if not a.only or any(x in m["name"] for x in a.only)]
    names = [m["name"] for m in mutants]
    if len(set(names)) < len(names) or not mutants:
        raise SystemExit("no mutant, or two with one name")
    with psycopg.connect(DSN) as conn:  # every text fits, before anything runs
        for m in mutants:
            mutate(conn, m)

    def check(db, mutant):
        return by_random(db, mutant, a.random) if a.random else by_pgtap(copies, db, mutant, a.limit_s)

    counts = dict.fromkeys(("caught", "survived", "equivalent", "WRONG"), 0)
    with Copies(a.container, min(a.workers, len(mutants))) as copies:
        started = time.time()
        if broken := check(copies.names[0], None):
            raise SystemExit(f"the unchanged functions fail: {broken}")
        print(f"unchanged functions: pass, {time.time() - started:.0f} s", flush=True)
        free = queue.Queue()
        for name in copies.names:
            free.put(name)

        def work(mutant):
            db = free.get()
            try:
                return mutant, check(db, mutant)
            finally:
                free.put(db)

        with concurrent.futures.ThreadPoolExecutor(len(copies.names)) as pool:
            for mutant, caught in pool.map(work, mutants):
                why = mutant.get("equivalent")
                word = ("WRONG" if caught else "equivalent") if why else "caught" if caught else "survived"
                counts[word] += 1
                print(f"{word:10} {mutant['name']} | {caught or why or ''}", flush=True)
    print(f"{len(mutants)} mutants: " + ", ".join(f"{n} {word}" for word, n in counts.items()))
    return 1 if counts["survived"] or counts["WRONG"] else 0


if __name__ == "__main__":
    sys.exit(main())
