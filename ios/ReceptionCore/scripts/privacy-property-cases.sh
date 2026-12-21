#!/usr/bin/env bash
# Generated property cases for the iOS privacy filter (plan section 4, SPEC.md section 5).
# The Python reference model writes the cases; the Swift tests run only the iOS filter
# on them: expected results, invariants, determinism, and NI-1 to NI-3 on the variants.
#
#   ios/ReceptionCore/scripts/privacy-property-cases.sh [COUNT] [SEED_BASE]
#
# CI: 500 per run (the default), 10,000 nightly. Run from anywhere; needs python3 and
# Docker. Prints the Swift test summary.
set -euo pipefail
count="${1:-500}"
seed="${2:-$(( ($(date +%s) / 86400) * 1000000 ))}"
root="$(cd "$(dirname "$0")/../../.." && pwd)"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
(cd "$root/tools/privacy_ref" && python3 -m gen.platform_cases --out "$out" --count "$count" --seed-base "$seed")
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -e PRIVACY_PROPERTY_DIR=/props \
  -v "$root":/src -v "$out":/props:ro -w /src swift:6.4 \
  swift test --package-path ios/ReceptionCore --filter 'PropertyTests/generatedPropertyCases'
