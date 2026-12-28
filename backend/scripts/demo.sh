#!/usr/bin/env bash
# One command for the demonstration (macOS/Linux): bash backend/scripts/demo.sh
#
# 1. points everything at a throwaway demo database and demo-only storage (never css_compass),
# 2. resets it with the guarded scripts.demo_reset (placeholder content, published), then loads
#    the content batches in backend/storage/content-batches, if any, and builds the search index,
# 3. starts the API, the marking worker (real MiniLM model on) and the frontend,
# 4. waits until they answer, prints the logins, and stops all three on Ctrl+C.
#
# Add "--no-reset" to start again on the data you already have (for example after a rehearsal you
# want to look at). Details: docs/runbooks/demo-setup.md.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# DEMO_DB_NAME is for rehearsals on a copy of the code that must not touch your real demo data.
DB_NAME="${DEMO_DB_NAME:-css_compass_a3_demo}"
LOG_DIR="$ROOT/backend/storage/a3-demo/logs"
mkdir -p "$LOG_DIR"

export MONGODB_URI="mongodb://localhost:27017/$DB_NAME"
export FILE_STORAGE_DIR="$ROOT/backend/storage/a3-demo/files"
export DELETION_LEDGER_COPY="$ROOT/backend/storage/a3-demo/deletion-ledger.jsonl"
export SEMANTIC_MODEL_ENABLED=true
# The trained news classifier (D39) is on for the demo only. It needs the model file in
# backend/storage/models (not in Git); without it the news is sorted by the keyword rules.
# An admin still approves every item.
export NEWS_CLASSIFIER_ENABLED=true

if ! (echo > /dev/tcp/127.0.0.1/27017) 2>/dev/null; then
  echo "MongoDB is not running. Start it first: brew services start mongodb-community" >&2
  exit 1
fi
for port in 8000 5173; do
  if (echo > /dev/tcp/127.0.0.1/$port) 2>/dev/null; then
    echo "Port $port is already in use. Stop what is using it, then run this again." >&2
    exit 1
  fi
done

cd "$ROOT/backend"
# The real MiniLM model lives in the "semantic" group; a plain `uv sync` would remove it.
uv sync --group semantic >/dev/null
if [[ "${1:-}" != "--no-reset" ]]; then
  uv run python -m scripts.demo_reset --confirm-reset "$DB_NAME"
  uv run python -m scripts.load_content
  uv run python -m scripts.index_resources
fi

pids=()
killtree() {
  for child in $(pgrep -P "$1" 2>/dev/null); do killtree "$child"; done
  kill "$1" 2>/dev/null || true
}
cleanup() {
  trap - EXIT INT TERM
  echo; echo "Stopping the demo processes..."
  for pid in "${pids[@]:-}"; do killtree "$pid"; done
}
trap cleanup EXIT INT TERM

uv run uvicorn app.main:app --port 8000 >"$LOG_DIR/api.log" 2>&1 & pids+=($!)
uv run python -m app.worker >"$LOG_DIR/worker.log" 2>&1 & pids+=($!)
(cd "$ROOT/frontend" && npm run dev >"$LOG_DIR/frontend.log" 2>&1) & pids+=($!)

echo "Waiting for the API and the frontend..."
for _ in $(seq 1 90); do
  if curl -fs http://localhost:8000/api/v1/health/live >/dev/null 2>&1 \
    && curl -fs http://localhost:5173 >/dev/null 2>&1; then
    echo
    echo "Demo ready: http://localhost:5173"
    echo "Sign in: student1@example.test  (password above)  |  admin@example.test for the admin screens"
    echo "Logs: $LOG_DIR   |   Ctrl+C stops everything."
    wait
    exit 0
  fi
  sleep 1
done
echo "The demo did not come up in 90 s. See the logs in $LOG_DIR" >&2
exit 1
