#!/bin/bash
# The review's S2 run: one lock, two containers on a copy under /tmp.
#   mkdir -p /tmp/w19s2/src /tmp/w19s2/out
#   git archive HEAD ios/ReceptionCore schema | tar -x -C /tmp/w19s2/src
#   flock /tmp/rm-heavy.lock bash docs/reviews/W19-leg-port-tests/run_s2.sh
# 1. the whole package as it is at HEAD; 2. the switches of mutants_s2.py and the two probe
# files, one build, then the probes with every switch off and once per switch.
# Needs /tmp/w19rev/set1 (gen_w19.py, see the review). Results: /tmp/w19s2/out.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
W=/tmp/w19s2
D="docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -e W19_OUT=/out -e W19_SET=/cases -v /tmp/w19rev/set1:/cases:ro -v $W/out:/out -v $W/src:/src -w /src/ios/ReceptionCore swift:6.4"

$D bash -c 'swift test --jobs 4 > /out/full.log 2>&1; echo "exit $?" >> /out/full.log'

python3 "$HERE/mutants_s2.py" "$W/src" > "$W/out/edits.log" 2>&1 || exit 1
cp "$HERE/W19MutantProbe.swift" "$W/src/ios/ReceptionCore/Tests/ReceptionPrivacyTests/"
cp "$HERE/W19RecorderProbe.swift" "$W/src/ios/ReceptionCore/Tests/ReceptionUploadTests/"

$D bash -c '
swift build --build-tests --jobs 4 > /out/build.log 2>&1 || { echo "build failed" >> /out/build.log; exit 1; }
F="W19MutantProbe|W19RecorderProbe|TurnTieTests|GeometryRuleTests|RideLimitTests"
swift test --skip-build --filter "$F" > /out/mut-0.log 2>&1; echo "exit $?" >> /out/mut-0.log
F="W19MutantProbe|TurnTieTests|GeometryRuleTests|RideLimitTests"
for m in 1 2 3 4 5 6 7 8; do
  W19_MUT=$m swift test --skip-build --filter "$F" > /out/mut-$m.log 2>&1; echo "exit $?" >> /out/mut-$m.log
done
echo done > /out/DONE'
