#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Cowriter launcher. Starts (or restarts) the server in the background.
#
# Usage: COWRITER_PROJECT=/path/to/latex/project ./run.sh [--fg] [--share] [--stop] [--restart]
#                [--copilot|--vllm] [--port N] [--model M] [--base-url URL]
#                [--ssh-jump [USER@]HOST]
# Environment: see .env.example. Python: COWRITER_PYTHON (default: python3 on PATH).
#
# If the specified port is in use, automatically tries up to 5 random ports.
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REQUESTED_PROJECT="${COWRITER_PROJECT:-}"
if [[ -f "$DIR/.env" ]]; then set -a; . "$DIR/.env"; set +a; fi
if [[ -n "$REQUESTED_PROJECT" ]]; then
    export COWRITER_PROJECT="$REQUESTED_PROJECT"
else
    # A configured default is used only when there is no remembered project.
    export COWRITER_DEFAULT_PROJECT="${COWRITER_PROJECT:-${COWRITER_DEFAULT_PROJECT:-}}"
    unset COWRITER_PROJECT
fi
PORT="${COWRITER_PORT:-8765}"
DATA_HOME="${COWRITER_HOME:-$HOME/.cowriter}"
mkdir -p "$DATA_HOME"

# Ensure DESY Maxwell / HPC TeX Live is loaded for pdflatex and packages
if [ -f /etc/profile.d/modules.sh ]; then
    source /etc/profile.d/modules.sh
    module load maxwell texlive 2>/dev/null || module load texlive 2>/dev/null || true
fi
if [ -d "/opt/texlive/2022/bin/x86_64-linux" ] && [[ ":$PATH:" != *":/opt/texlive/2022/bin/x86_64-linux:"* ]]; then
    export PATH="/opt/texlive/2022/bin/x86_64-linux:$PATH"
fi

# Check if a port is available using bash's built-in /dev/tcp
port_available() {
    local port=$1
    # Try to connect to the port; if it fails, port is available
    (echo >/dev/tcp/127.0.0.1/$port) 2>/dev/null && return 1 || return 0
}

# Try to find an available port (original or up to 5 sequential attempts)
find_available_port() {
    local requested_port=$1
    local port=$requested_port
    
    # Try the requested port first
    if port_available "$port"; then
        echo "$port"
        return 0
    fi
    
    echo "Port $port in use, trying sequential ports..." >&2
    
    # Try up to 5 sequential ports (increment by 1)
    for attempt in $(seq 1 5); do
        port=$((requested_port + attempt))
        if port_available "$port"; then
            echo "Found available port: $port" >&2
            echo "$port"
            return 0
        fi
    done
    
    # If no port found after 5 attempts, give up
    echo "ERROR: Could not find an available port in range $requested_port-$((requested_port + 5))." >&2
    return 1
}

SERVER_ARGS=()
FG_MODE=0
STOP_ONLY=0
EXPLICIT_PORT=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --stop) STOP_ONLY=1; shift ;;
        --restart) shift ;;
        --copilot|--vscode) SERVER_ARGS+=(--provider vscode_bridge); shift ;;
        --vllm) SERVER_ARGS+=(--provider local_vllm); shift ;;
        --provider|--model|--base-url) SERVER_ARGS+=("$1" "${2:-}"); shift 2 ;;
        --port) PORT="${2:-$PORT}"; EXPLICIT_PORT=1; export COWRITER_PORT="$PORT"; SERVER_ARGS+=(--port "$PORT"); shift 2 ;;
        --fg) FG_MODE=1; shift ;;
        *) SERVER_ARGS+=("$1"); shift ;;
    esac
done

PID_FILE="$DATA_HOME/server-$PORT.pid"
LOG="$DATA_HOME/server-$PORT.log"

stop_server() {
    if [[ -f "$PID_FILE" ]]; then
        local pid
        pid="$(cat "$PID_FILE" 2>/dev/null || true)"
        if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
            kill -TERM "$pid" 2>/dev/null || true
            for _ in $(seq 1 25); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
            kill -KILL "$pid" 2>/dev/null || true
            echo "Stopped Cowriter (PID $pid)."
        fi
        rm -f "$PID_FILE"
    fi
}

if [[ "$STOP_ONLY" -eq 1 ]]; then stop_server; exit 0; fi

# Stop any previous Cowriter server on the requested port before checking availability
stop_server

# If port is still in use (by another process) and was not explicitly set, find a free one
if [[ "$EXPLICIT_PORT" -eq 0 ]]; then
    if ! port_available "$PORT"; then
        new_port=$(find_available_port "$PORT") || exit 1
        PORT="$new_port"
        PID_FILE="$DATA_HOME/server-$PORT.pid"
        LOG="$DATA_HOME/server-$PORT.log"
        # Update SERVER_ARGS to use the new port
        SERVER_ARGS=(--port "$PORT" "${SERVER_ARGS[@]}")
        export COWRITER_PORT="$PORT"
    fi
fi

PYTHON_BIN="${COWRITER_PYTHON:-$(command -v python3 || true)}"
if [[ -z "$PYTHON_BIN" || ! -x "$PYTHON_BIN" ]]; then
    echo "ERROR: python3 not found. Set COWRITER_PYTHON." >&2
    exit 1
fi

if [[ "$FG_MODE" -eq 1 ]]; then
    exec "$PYTHON_BIN" -u "$DIR/cowriter/server.py" "${SERVER_ARGS[@]}"
fi

nohup "$PYTHON_BIN" -u "$DIR/cowriter/server.py" "${SERVER_ARGS[@]}" > "$LOG" 2>&1 < /dev/null &
SERVER_PID=$!
echo "$SERVER_PID" > "$PID_FILE"
disown "$SERVER_PID" 2>/dev/null || true

# Python may take longer to import dependencies on a shared filesystem.
deadline=$((SECONDS + 30))
while kill -0 "$SERVER_PID" 2>/dev/null; do
    if grep -q '^  -> Active LLM Backend ' "$LOG"; then
        cat "$LOG"
        echo "  (Running in background, PID $SERVER_PID)"
        echo "  Log: $LOG"
        echo "  Stop: ./run.sh --stop --port $PORT"
        exit 0
    fi
    if (( SECONDS >= deadline )); then
        echo "ERROR: Cowriter did not finish starting within 30 seconds." >&2
        kill -TERM "$SERVER_PID" 2>/dev/null || true
        break
    fi
    sleep 0.2
done

echo "ERROR: Cowriter startup failed. Log: $LOG" >&2
cat "$LOG" >&2
rm -f "$PID_FILE"
exit 1
