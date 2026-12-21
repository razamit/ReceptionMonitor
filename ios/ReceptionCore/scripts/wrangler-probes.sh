#!/usr/bin/env bash
# Runs the NetTest probes against a local `wrangler dev` of worker/ (W20 S2).
# Usage, from the repo root: ios/ReceptionCore/scripts/wrangler-probes.sh [port]
# Needs node with `npm ci` done in worker/, and Docker with the swift:6.4 image.
# The Swift container uses the host network so it reaches the Worker on 127.0.0.1.
set -euo pipefail

repo="$(cd "$(dirname "$0")/../../.." && pwd)"
port="${1:-}"
if [ -z "$port" ]; then
  port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
fi
inspector="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
log="$(mktemp -t wrangler-dev.XXXXXX.log)"

cd "$repo/worker"
WRANGLER_SEND_METRICS=false CI=1 setsid npx wrangler dev --port "$port" --ip 127.0.0.1 \
  --inspector-port "$inspector" >"$log" 2>&1 &
dev=$!
trap 'kill -TERM -- -"$dev" 2>/dev/null || true' EXIT

for _ in $(seq 120); do
  if curl -sf -o /dev/null "http://127.0.0.1:$port/ping"; then break; fi
  sleep 0.5
done
curl -sf -o /dev/null "http://127.0.0.1:$port/ping" || { echo "wrangler dev did not start; log: $log"; exit 1; }
echo "wrangler dev on port $port (log $log)"

cd "$repo"
docker run --rm --network host -u "$(id -u):$(id -g)" -e HOME=/tmp \
  -e RC_NETTEST_BASE="http://127.0.0.1:$port" -v "$repo":/src -w /src swift:6.4 \
  swift test --package-path ios/ReceptionCore --filter 'Wrangler'
