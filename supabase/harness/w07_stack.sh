#!/usr/bin/env bash
# A second local Supabase stack for the ingest function tests (W07), so it can run beside
# another helper's stack on the default ports. It copies config.jsonc with its own
# project id and ports (55320 to 55329, inspector 8183) into a work folder and links the
# migrations and functions of this checkout, then starts the stack with the edge runtime.
#
#   supabase/harness/w07_stack.sh start|stop|reset|env
#
# `env` prints the variables the harness reads (API and DB URLs only, no keys).
set -euo pipefail
. ~/tools/env.sh
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="${RM_W07_STACK_DIR:-/tmp/rm-w07-stack}"
PID="${RM_W07_PROJECT_ID:-rmw07ingest}"

prepare() {
  mkdir -p "$WORK/supabase"
  sed -e "s/\"project_id\": \"receptionmonitor\"/\"project_id\": \"$PID\"/" \
      -e 's/5432\([0-9]\)/5532\1/g' -e 's/"inspector_port": 8083/"inspector_port": 8183/' \
      "$REPO/supabase/config.jsonc" > "$WORK/supabase/config.jsonc"
  for d in migrations functions tests; do
    ln -sfn "$REPO/supabase/$d" "$WORK/supabase/$d"
  done
}

case "${1:-}" in
  start)
    prepare
    supabase start --workdir "$WORK" \
      -x studio,mailpit,logflare,vector,imgproxy,supavisor,postgres-meta,realtime
    ;;
  stop) supabase stop --workdir "$WORK" ;;
  reset) prepare; supabase db reset --workdir "$WORK" ;;
  env)
    echo "RM_API_URL=http://127.0.0.1:55321"
    echo "RM_DB_URL=postgresql://postgres:postgres@127.0.0.1:55322/postgres"
    ;;
  *) echo "usage: $0 start|stop|reset|env" >&2; exit 2 ;;
esac
