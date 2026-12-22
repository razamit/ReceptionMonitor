#!/usr/bin/env bash
# Generated client queue scripts for the iOS upload queue (plan section 5, Client queue;
# tools/ingest_ref/INTERFACE.md section 4). The reference model writes the scripts and
# the expected exchanges and phone states; the Swift test runs the real queue on them.
#
#   ios/ReceptionCore/scripts/client-queue-cases.sh [COUNT] [SEED]
#
# CI: 500 per run (the default), 10,000 nightly in shards. Needs the ingest_ref venv
# (tools/ingest_ref: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt)
# and Docker. A failure names the case_id; rerun one with --offset <index> --count 1.
set -euo pipefail
count="${1:-500}"
seed="${2:-$(( $(date +%s) / 86400 ))}"
root="$(cd "$(dirname "$0")/../../.." && pwd)"
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
(cd "$root/tools/ingest_ref" && .venv/bin/python -m ingest_gen.cli client --count "$count" --seed "$seed" \
  > "$out/client.jsonl")
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -e CLIENT_CASES_FILE=/cases/client.jsonl \
  -v "$root":/src -v "$out":/cases:ro -w /src swift:6.4 \
  swift test --package-path ios/ReceptionCore --filter 'ClientQueueModelTests/generatedClientCases'
