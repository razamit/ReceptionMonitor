#!/usr/bin/env bash
# Runs WorkerIntegrationTest against a local `wrangler dev` of worker/.
#
#   android/core-nettest/scripts/worker-it.sh
#
# Needs node 22 and `npm ci` done once in worker/ (npm 10 or newer). Starts the Worker on
# a free port on 127.0.0.1, waits for /ping, runs the test class with RM_WORKER_URL set,
# then stops the Worker. Nothing leaves the machine except wrangler's own startup checks.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
android="$(cd "$here/../.." && pwd)"
worker="$(cd "$android/../worker" && pwd)"

if [ -f "$HOME/tools/env.sh" ]; then
  # shellcheck disable=SC1091
  . "$HOME/tools/env.sh"
fi

port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
log="$(mktemp -t worker-it.XXXXXX.log)"

cd "$worker"
setsid npx wrangler dev --ip 127.0.0.1 --port "$port" > "$log" 2>&1 &
wrangler_pid=$!
cleanup() {
  kill -- "-$wrangler_pid" 2>/dev/null || kill "$wrangler_pid" 2>/dev/null || true
}
trap cleanup EXIT

url="http://127.0.0.1:$port"
for _ in $(seq 120); do
  if [ "$(curl -s -o /dev/null -w '%{http_code}' "$url/ping" || true)" = "204" ]; then
    break
  fi
  if ! kill -0 "$wrangler_pid" 2>/dev/null; then
    echo "wrangler dev exited; log:" >&2
    cat "$log" >&2
    exit 1
  fi
  sleep 1
done
if [ "$(curl -s -o /dev/null -w '%{http_code}' "$url/ping" || true)" != "204" ]; then
  echo "wrangler dev did not answer /ping on $url; log:" >&2
  cat "$log" >&2
  exit 1
fi
echo "wrangler dev up on $url"

cd "$android"
RM_WORKER_URL="$url" ./gradlew :core-nettest:testDebugUnitTest \
  --tests 'com.rzailabs.receptionmonitor.nettest.WorkerIntegrationTest' --console=plain "$@"
