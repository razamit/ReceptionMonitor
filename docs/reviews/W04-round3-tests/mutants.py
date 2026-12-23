"""Mutation run of the W04 round 3 review (docs/reviews/W04-round3-mutants.md).

  python mutants.py list
  python mutants.py check                        # every mutant applies once and compiles
  python mutants.py run [--deep] ID [ID ...]     # ID "base" runs the unchanged tree

Each mutant runs in its own throwaway clone under WORK (never in a worktree), up to
SLOTS at a time. Run it as one command under the shared lock:
  flock /tmp/rm-heavy.lock <venv python> docs/reviews/W04-round3-tests/mutants.py run L01 L02 L04 L05

Per mutant two nets are asked, and the answer is written to WORK/results/<ID>.json:
- fixtures: replay_fixtures.py over the stored shared cases, judged as a platform port is
  (it ends at the third failing case; a mutant that fails none ran all of them);
- python: `pytest -x tests` without tests/test_fixtures.py (the model's own tests, which
  the ports do not have).
--deep adds a third net: `python -m gen.make_fixtures --check` (the generator with its
grids, invariants, ground truth and NI checks; about 3 minutes).

The mutant texts are in mutant_list.py. Delete WORK when done.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import time

from mutant_list import MUTANTS

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = HERE.parents[2]  # the review worktree; clones are taken from its HEAD
WORK = pathlib.Path(os.environ.get("R3B_WORK", "/tmp/r3b"))
SLOTS = 4
STOP = os.environ.get("R3B_STOP", "3")  # the replay ends at the third case a port would fail
PKG = "tools/privacy_ref/privacy_ref/"
KEEP = ["tools/privacy_ref", "schema/params.json", "schema/geometry", "schema/fixtures/privacy"]
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
ENV.pop("PYTHONPATH", None)


def git(*args, cwd=None):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def slot_dir(i):
    d = WORK / f"slot{i}"
    if not d.exists():
        # shallow, and only what the model's tests read
        git("clone", "--depth", "1", "--no-checkout", f"file://{SOURCE}", str(d))
        git("sparse-checkout", "set", "--no-cone", *("/" + k for k in KEEP), cwd=d)
        git("checkout", "-q", cwd=d)
    git("checkout", "-q", "--", ".", cwd=d)
    return d


def apply(d, mutant):
    for name, old, new in mutant["edits"]:
        path = d / (name if "/" in name else PKG + name)
        text = path.read_text()
        if text.count(old) != 1:
            raise SystemExit(f"{mutant['id']}: {name}: the old text occurs {text.count(old)} times, not once")
        path.write_text(text.replace(old, new))


def run_one(mutant, slots, deep):
    i = slots.get()
    try:
        d = slot_dir(i)
        if mutant["id"] != "base":
            apply(d, mutant)
        out = {"id": mutant["id"], "what": mutant["what"]}
        t0 = time.time()
        r = subprocess.run([sys.executable, str(HERE / "replay_fixtures.py"), str(d), "--stop", STOP],
                           capture_output=True, text=True, env=ENV)
        if r.returncode != 0:
            out["fixtures"] = {"crash": r.stderr.strip().splitlines()[-1:]}
        else:
            out["fixtures"] = json.loads(r.stdout)
            assert out["fixtures"]["package"].startswith(str(d)), out["fixtures"]["package"]
        out["fixtures_s"] = round(time.time() - t0)
        t0 = time.time()
        cwd = d / "tools" / "privacy_ref"
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests",
                            "--ignore", "tests/test_fixtures.py"], capture_output=True, text=True, env=ENV, cwd=cwd)
        failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", r.stdout, re.M)
        out["python"] = {"exit": r.returncode, "first_failure": failed[:1],
                         "summary": r.stdout.strip().splitlines()[-1:]}
        out["python_s"] = round(time.time() - t0)
        if deep:
            t0 = time.time()
            r = subprocess.run([sys.executable, "-m", "gen.make_fixtures", "--check"],
                               capture_output=True, text=True, env=ENV, cwd=cwd)
            last = (r.stdout.strip().splitlines() + r.stderr.strip().splitlines())[-1:]
            out["generator"] = {"exit": r.returncode, "last": [x[:300] for x in last]}
            out["generator_s"] = round(time.time() - t0)
        git("checkout", "-q", "--", ".", cwd=d)
        (WORK / "results").mkdir(parents=True, exist_ok=True)
        name = mutant["id"] + ("-deep" if deep else "")
        (WORK / "results" / f"{name}.json").write_text(json.dumps(out, indent=1))
        return out
    finally:
        slots.put(i)


def verdict(out):
    fx, py = out["fixtures"], out["python"]
    n = len(fx.get("port_fail", [])) if "crash" not in fx else -1
    line = (f"{out['id']:5} fixtures {'CRASH' if n < 0 else n} of {fx.get('ran')} port ({len(fx.get('exact_fail', []))} exact) "
            f"first {fx.get('port_fail', [])[:2]} | python exit {py['exit']} {py['first_failure']} {py['summary']}")
    if "generator" in out:
        line += f" | generator exit {out['generator']['exit']} {out['generator']['last']}"
    return line


def main(argv):
    by_id = {m["id"]: m for m in MUTANTS}
    by_id["base"] = {"id": "base", "what": "the unchanged tree", "edits": []}
    if argv[:1] == ["list"]:
        for m in MUTANTS:
            print(f"{m['id']:5} {m['edits'][0][0]:12} {m['what']}")
        return
    if argv[:1] == ["check"]:  # every old text occurs once in the unchanged tree
        for mt in MUTANTS:
            texts = {}
            for name, old, new in mt["edits"]:
                path = SOURCE / (name if "/" in name else PKG + name)
                text = texts.setdefault(path, path.read_text())
                assert text.count(old) == 1 and old != new, (mt["id"], name, text.count(old))
                texts[path] = text.replace(old, new)
            for path, text in texts.items():
                compile(text, str(path), "exec")
        print(len(MUTANTS), "mutants apply and compile")
        return
    if argv[:1] != ["run"]:
        raise SystemExit(__doc__)
    deep = "--deep" in argv
    ids = [a for a in argv[1:] if a != "--deep"]
    slots = queue.Queue()
    for i in range(SLOTS):
        slots.put(i)
    with concurrent.futures.ThreadPoolExecutor(SLOTS) as pool:
        for out in pool.map(lambda k: run_one(by_id[k], slots, deep), ids):
            print(verdict(out), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
