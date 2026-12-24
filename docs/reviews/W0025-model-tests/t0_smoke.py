"""Smoke test and timing: the first stored cases, unchanged."""
import sys
from kit import Tally, judge, seed_cases

tally = Tally("seeds unchanged")
for name, case in seed_cases(limit=int(sys.argv[1]) if len(sys.argv) > 1 else 150):
    for ride, check, pair, names in judge(case["recording"]):
        tally.add(name, ride, check, pair, names)
tally.report()
