#!/bin/bash
# The second half of run_s2.sh again (the first build of the probes failed on a lock call in
# an async function): the copy already has the switches. ios/project.yml is now in the copy,
# so the one test of the whole package run that reads it runs again here.
#   flock /tmp/rm-heavy.lock bash docs/reviews/W19-leg-port-tests/run_s2b.sh
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
W=/tmp/w19s2
D="docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -e W19_OUT=/out -e W19_SET=/cases -v /tmp/w19rev/set1:/cases:ro -v $W/out:/out -v $W/src:/src -w /src/ios/ReceptionCore swift:6.4"
cp "$HERE/W19MutantProbe.swift" "$W/src/ios/ReceptionCore/Tests/ReceptionPrivacyTests/"
cp "$HERE/W19RecorderProbe.swift" "$W/src/ios/ReceptionCore/Tests/ReceptionUploadTests/"
$D bash -c '
swift build --build-tests --jobs 4 > /out/build.log 2>&1 || { echo "build failed" >> /out/build.log; exit 1; }
F="W19MutantProbe|W19RecorderProbe|TurnTieTests|GeometryRuleTests|RideLimitTests|noAddressMeansNoUploadAndNoTransport"
swift test --skip-build --filter "$F" > /out/mut-0.log 2>&1; echo "exit $?" >> /out/mut-0.log
F="W19MutantProbe|TurnTieTests|GeometryRuleTests|RideLimitTests"
for m in 1 2 3 4 5 6 7 8; do
  W19_MUT=$m swift test --skip-build --filter "$F" > /out/mut-$m.log 2>&1; echo "exit $?" >> /out/mut-$m.log
done
echo done > /out/DONE'
