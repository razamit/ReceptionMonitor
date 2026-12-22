#!/usr/bin/env bash
# A local Supabase stack for the W21 end to end upload test, on its own project id and
# ports (55420 to 55429, inspector 8283), so it runs beside other helpers' stacks. It
# copies config.jsonc into a work folder, links this checkout's migrations and functions,
# and serves the ingest function. Never touches a stack it did not start.
#
#   ios/ReceptionCore/scripts/e2e-stack.sh start|serve|test|stop
#
# start: the stack. serve: `supabase functions serve` in the background (log in the work
# folder; the env file there holds a random local limiter secret). test: the Swift end to
# end tests against it with --network host. stop: the stack and the function server.
set -euo pipefail
. ~/tools/env.sh
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
WORK="${RM_W21_STACK_DIR:-/tmp/rm-w21-stack}"
PID="${RM_W21_PROJECT_ID:-rmw21upload}"
API="http://127.0.0.1:55421"

prepare() {
  mkdir -p "$WORK/supabase"
  sed -e "s/\"project_id\": \"receptionmonitor\"/\"project_id\": \"$PID\"/" \
      -e 's/5432\([0-9]\)/5542\1/g' -e 's/"inspector_port": 8083/"inspector_port": 8283/' \
      "$ROOT/supabase/config.jsonc" > "$WORK/supabase/config.jsonc"
  for d in migrations functions tests; do ln -sfn "$ROOT/supabase/$d" "$WORK/supabase/$d"; done
  if [ ! -f "$WORK/fn.env" ]; then
    umask 077
    echo "RM_LIMITER_SECRET=$(head -c 32 /dev/urandom | base64 | tr -d '=+/')" > "$WORK/fn.env"
  fi
}

case "${1:-}" in
  start)
    prepare
    supabase start --workdir "$WORK" \
      -x studio,mailpit,logflare,vector,imgproxy,supavisor,postgres-meta,realtime
    ;;
  serve)
    prepare
    nohup supabase functions serve --workdir "$WORK" --env-file "$WORK/fn.env" > "$WORK/serve.log" 2>&1 &
    echo $! > "$WORK/serve.pid"
    for _ in $(seq 60); do
      code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$API/functions/v1/ingest/v1/finish" \
        -H 'Content-Type: application/json' -d '{}' || true)
      [ "$code" != "000" ] && [ "$code" != "502" ] && [ "$code" != "503" ] && { echo "ingest up ($code)"; exit 0; }
      sleep 2
    done
    echo "ingest did not come up; see $WORK/serve.log" >&2; exit 1
    ;;
  test)
    docker run --rm --network host -u "$(id -u):$(id -g)" -e HOME=/tmp \
      -e RM_INGEST_URL="$API/functions/v1/ingest" -e RM_DB_URL="postgresql://postgres:postgres@127.0.0.1:55422/postgres" \
      -v "$ROOT":/src -w /src swift:6.4 \
      swift test --package-path ios/ReceptionCore --filter 'EndToEndTests'
    ;;
  stop)
    [ -f "$WORK/serve.pid" ] && kill "$(cat "$WORK/serve.pid")" 2>/dev/null || true
    supabase stop --workdir "$WORK"
    ;;
  *) echo "usage: $0 start|serve|test|stop" >&2; exit 2 ;;
esac
