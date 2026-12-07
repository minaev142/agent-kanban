#!/usr/bin/env sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BOARD_PORT=${KANBAN_BOARD_PORT:-8766}
KIMI_PORT=${KANBAN_KIMI_PORT:-58627}
START_KIMI=${KANBAN_START_KIMI:-1}
WAIT_SECONDS=${KANBAN_WAIT_SECONDS:-60}
STATE_DIR=${KANBAN_STATE_DIR:-"$ROOT/.kanban"}
BOARD_URL="http://127.0.0.1:$BOARD_PORT"
KIMI_URL="http://127.0.0.1:$KIMI_PORT"
STARTED_BOARD=0
STARTED_KIMI=0
BOARD_PID=
KIMI_PID=
SUCCESS=0

python_works() {
    "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

PYTHON_BIN=
if [ -n "${PYTHON:-}" ]; then
    if python_works "$PYTHON"; then
        PYTHON_BIN=$PYTHON
    else
        echo "PYTHON does not point to a working Python 3.10+: $PYTHON" >&2
        exit 1
    fi
else
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            candidate_path=$(command -v "$candidate")
            if python_works "$candidate_path"; then
                PYTHON_BIN=$candidate_path
                break
            fi
        fi
    done
fi
if [ -z "$PYTHON_BIN" ]; then
    echo "A working Python 3.10+ was not found in PATH. Install Python 3 or set PYTHON." >&2
    exit 1
fi

health() {
    "$PYTHON_BIN" - "$1" "${2:-}" <<'PY'
import json
import sys
import urllib.request
url = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else ""
try:
    with urllib.request.urlopen(url, timeout=2) as response:
        if response.status != 200:
            raise SystemExit(1)
        if mode == "available":
            raise SystemExit(0 if json.load(response).get("available") else 1)
except Exception:
    raise SystemExit(1)
PY
}

board_online() {
    health "$BOARD_URL/api/notifications"
}

kimi_online() {
    if board_online; then
        health "$BOARD_URL/api/kimi/health" available
    else
        health "$KIMI_URL/api/v1/healthz"
    fi
}

pid_is_alive() {
    file=$1
    [ -f "$file" ] || return 1
    IFS= read -r pid < "$file" || return 1
    case $pid in
        *[!0-9]*|"") return 1 ;;
    esac
    kill -0 "$pid" 2>/dev/null
}

stop_owned_process() {
    owned_pid=$1
    [ -n "$owned_pid" ] || return 0
    kill -0 "$owned_pid" 2>/dev/null || return 0
    kill "$owned_pid" 2>/dev/null || true
    stop_wait=0
    while kill -0 "$owned_pid" 2>/dev/null && [ "$stop_wait" -lt 5 ]; do
        sleep 1
        stop_wait=$((stop_wait + 1))
    done
    if kill -0 "$owned_pid" 2>/dev/null; then
        kill -KILL "$owned_pid" 2>/dev/null || true
    fi
    wait "$owned_pid" 2>/dev/null || true
}

cleanup_failed_start() {
    status=$?
    trap - EXIT INT TERM
    if [ "$SUCCESS" -ne 1 ]; then
        if [ "$STARTED_KIMI" -eq 1 ] && [ -n "$KIMI_PID" ]; then
            stop_owned_process "$KIMI_PID"
        fi
        if [ "$STARTED_BOARD" -eq 1 ] && [ -n "$BOARD_PID" ]; then
            stop_owned_process "$BOARD_PID"
        fi
        if [ "$status" -eq 0 ]; then
            status=1
        fi
    fi
    exit "$status"
}
trap cleanup_failed_start EXIT INT TERM

mkdir -p "$STATE_DIR"

if ! board_online; then
    if pid_is_alive "$STATE_DIR/board.pid"; then
        IFS= read -r BOARD_PID < "$STATE_DIR/board.pid"
    else
        rm -f "$STATE_DIR/board.pid"
        nohup "$PYTHON_BIN" "$ROOT/kanban_server.py" --port "$BOARD_PORT" >> "$STATE_DIR/board.log" 2>&1 &
        BOARD_PID=$!
        STARTED_BOARD=1
        printf '%s\n' "$BOARD_PID" > "$STATE_DIR/board.pid"
    fi
fi

if [ "$START_KIMI" != 0 ]; then
    if ! kimi_online; then
        KIMI_BIN=$(command -v kimi || true)
        if [ -z "$KIMI_BIN" ]; then
            echo "Warning: Kimi CLI was not found. Starting the board without agent services." >&2
            START_KIMI=0
        elif pid_is_alive "$STATE_DIR/kimi.pid"; then
            IFS= read -r KIMI_PID < "$STATE_DIR/kimi.pid"
        else
            rm -f "$STATE_DIR/kimi.pid"
            nohup "$KIMI_BIN" web --no-open --port "$KIMI_PORT" >> "$STATE_DIR/kimi.log" 2>&1 &
            KIMI_PID=$!
            STARTED_KIMI=1
            printf '%s\n' "$KIMI_PID" > "$STATE_DIR/kimi.pid"
        fi
    fi
fi

elapsed=0
while [ "$elapsed" -lt "$WAIT_SECONDS" ]; do
    if board_online && { [ "$START_KIMI" = 0 ] || kimi_online; }; then
        SUCCESS=1
        printf '%s\n' "$BOARD_URL"
        exit 0
    fi
    if [ "$STARTED_BOARD" -eq 1 ] && ! kill -0 "$BOARD_PID" 2>/dev/null; then
        echo "Kanban server exited during startup. See $STATE_DIR/board.log" >&2
        exit 1
    fi
    if [ "$STARTED_KIMI" -eq 1 ] && ! kill -0 "$KIMI_PID" 2>/dev/null; then
        echo "Kimi Code API exited during startup. See $STATE_DIR/kimi.log" >&2
        exit 1
    fi
    sleep 1
    elapsed=$((elapsed + 1))
done

echo "Services did not become ready within $WAIT_SECONDS seconds. See $STATE_DIR/*.log" >&2
exit 1
