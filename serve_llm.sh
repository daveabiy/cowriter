#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Optional: start a local vLLM server (OpenAI-compatible) for Cowriter.
# Requires a Python environment with vLLM installed (VLLM_PYTHON, default: python3 on PATH).
#
# Usage: MODEL=<hf-model-id> [TP=1] [GPU=0] ./serve_llm.sh [--models-dir DIR] [--share] [--list|--fg|--status|--stop]
# All settings can also be placed in .env (see .env.example).
#
# Sharing on a cluster/LAN: pass --share (or set VLLM_HOST=0.0.0.0 and VLLM_API_KEY=...).
# --share binds 0.0.0.0 and generates/reuses a private 0600 key at $COWRITER_HOME/vllm_api_key.
#
# Local models: point --models-dir (or MODELS_DIR / VLLM_MODELS_DIR) at a folder of already-downloaded
# models. Two layouts are auto-detected: a Hugging Face cache (models--Org--Name/...) or plain model
# folders (each with a config.json). `--list` shows what is available.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "$DIR/.env" ]]; then set -a; . "$DIR/.env"; set +a; fi

DATA_HOME="${COWRITER_HOME:-$HOME/.cowriter}"
mkdir -p "$DATA_HOME"
LOG_FILE="$DATA_HOME/vllm.log"
PID_FILE="$DATA_HOME/vllm.pid"
KEY_FILE="$DATA_HOME/vllm_api_key"

PORT="${VLLM_PORT:-8001}"
HOST="${VLLM_HOST:-127.0.0.1}"
API_KEY="${VLLM_API_KEY:-}"
SHARE=0
MODEL="${MODEL:-${LLM_MODEL:-}}"
TP="${TP:-${VLLM_TP:-1}}"
GPU="${GPU:-${VLLM_GPU:-0}}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-${VLLM_MAX_MODEL_LEN:-32768}}"
MAX_NUM_SEQS="${VLLM_MAX_NUM_SEQS:-16}"
GPU_MEM_UTIL="${GPU_MEM_UTIL:-${VLLM_GPU_MEM_UTIL:-0.85}}"
PYTHON_BIN="${VLLM_PYTHON:-$(command -v python3 || true)}"
# Optional default models folder configured via environment (never hardcoded to an institutional path).
DEFAULT_MODELS_DIR="${COWRITER_DEFAULT_MODELS_DIR:-}"
MODELS_DIR="${MODELS_DIR:-${VLLM_MODELS_DIR:-}}"
MODE="bg"

while (( $# )); do
    case "$1" in
        --stop) MODE="stop" ;;
        --status) MODE="status" ;;
        --list) MODE="list" ;;
        --fg|--foreground) MODE="fg" ;;
        --share) SHARE=1; HOST="0.0.0.0" ;;
        --models-dir)
            [[ $# -ge 2 ]] || { echo "ERROR: --models-dir needs a path." >&2; exit 2; }
            MODELS_DIR="$2"; shift ;;
        --models-dir=*) MODELS_DIR="${1#*=}" ;;
        -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
        *) echo "ERROR: Unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

probe_vllm() {
    local k="${API_KEY:-}"
    if [[ -z "$k" && -r "$KEY_FILE" ]]; then k="$(tr -d '\r\n' < "$KEY_FILE")"; fi
    if [[ -n "$k" ]]; then
        curl -sf -H "Authorization: Bearer ${k}" "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1
    else
        curl -sf "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1
    fi
}

# --- Locate the models folder and detect its layout (hf = Hugging Face cache, plain = model folders) ---
MODELS_ROOT=""; MODELS_LAYOUT=""
if [[ -z "$MODELS_DIR" && -n "${VLLM_HF_HOME:-}" ]]; then MODELS_DIR="$VLLM_HF_HOME"; fi
if [[ -z "$MODELS_DIR" && -d "$DEFAULT_MODELS_DIR" ]]; then MODELS_DIR="$DEFAULT_MODELS_DIR"; fi
has_hf_entries() { compgen -G "$1/models--*" >/dev/null 2>&1; }
if [[ -n "$MODELS_DIR" ]]; then
    if [[ ! -d "$MODELS_DIR" || ! -r "$MODELS_DIR" ]]; then
        echo "ERROR: models directory is missing or not readable: $MODELS_DIR" >&2
        echo "       (shared folder? try: chmod -R g+rX \"$MODELS_DIR\")" >&2
        exit 1
    fi
    if has_hf_entries "$MODELS_DIR"; then MODELS_ROOT="$MODELS_DIR"; MODELS_LAYOUT="hf"
    elif has_hf_entries "$MODELS_DIR/hub"; then MODELS_ROOT="$MODELS_DIR/hub"; MODELS_LAYOUT="hf"
    else MODELS_ROOT="$MODELS_DIR"; MODELS_LAYOUT="plain"; fi
fi

list_models() {
    if [[ "$MODELS_LAYOUT" == "hf" ]]; then
        local d n
        for d in "$MODELS_ROOT"/models--*; do
            [[ -d "$d/snapshots" ]] || continue
            n="$(basename "$d")"; n="${n#models--}"; echo "${n/--//}"
        done
    elif [[ "$MODELS_LAYOUT" == "plain" ]]; then
        local c
        for c in "$MODELS_ROOT"/*/config.json "$MODELS_ROOT"/*/*/config.json; do
            [[ -f "$c" ]] || continue
            c="$(dirname "$c")"; echo "${c#"$MODELS_ROOT"/}"
        done
    fi
}

if [[ "$MODE" == "list" ]]; then
    if [[ -z "$MODELS_ROOT" ]]; then
        echo "No models directory configured. Use --models-dir DIR or set MODELS_DIR." >&2; exit 1
    fi
    echo "Models in $MODELS_ROOT ($MODELS_LAYOUT layout):"
    list_models | sort | sed 's/^/  /'
    exit 0
fi

if [[ "$MODE" == "stop" ]]; then
    if [[ -f "$PID_FILE" ]]; then
        PID="$(cat "$PID_FILE" 2>/dev/null || true)"
        if [[ "$PID" =~ ^[0-9]+$ ]] && kill -0 "$PID" 2>/dev/null; then
            kill "$PID" && echo "Sent stop signal to vLLM (PID $PID)."
        fi
        rm -f "$PID_FILE"
    fi
    exit 0
fi

if [[ "$MODE" == "status" ]]; then
    if probe_vllm; then
        echo "vLLM ONLINE at http://localhost:${PORT}/v1"
    else
        echo "vLLM not responding on port ${PORT}."
        if [[ -f "$LOG_FILE" ]]; then tail -n 15 "$LOG_FILE"; fi
    fi
    exit 0
fi

if [[ -z "$MODEL" ]]; then
    echo "ERROR: set MODEL (or LLM_MODEL in .env) to a Hugging Face model id." >&2
    exit 1
fi
if [[ -z "$PYTHON_BIN" ]] || ! "$PYTHON_BIN" -c 'import vllm' >/dev/null 2>&1; then
    echo "ERROR: vLLM is not importable. Install it or set VLLM_PYTHON." >&2
    exit 1
fi
if probe_vllm; then
    echo "A vLLM server is already responding at http://localhost:${PORT}/v1 (stop: $0 --stop)"
    exit 0
fi

# Non-loopback binding requires an API key. --share generates/reuses a 0600 key outside the repo.
if [[ "$HOST" != "127.0.0.1" && "$HOST" != "localhost" && "$HOST" != "::1" ]]; then
    if [[ -z "$API_KEY" && "$SHARE" == "1" ]]; then
        if [[ -s "$KEY_FILE" ]]; then
            API_KEY="$(tr -d '\r\n' < "$KEY_FILE")"
        else
            API_KEY="$("$PYTHON_BIN" -c 'import secrets; print(secrets.token_urlsafe(32))')"
            (umask 077; printf '%s\n' "$API_KEY" > "$KEY_FILE")
            chmod 600 "$KEY_FILE"
        fi
    fi
    if [[ -z "$API_KEY" ]]; then
        echo "ERROR: refusing to bind vLLM to ${HOST} without an API key." >&2
        echo "       Pass --share (auto-generates a 0600 key in $KEY_FILE) or set VLLM_API_KEY." >&2
        exit 1
    fi
fi

# Resolve the model against the models folder; stay offline unless VLLM_OFFLINE=0.
SERVE_MODEL_PATH="$MODEL"
if [[ -n "$MODELS_ROOT" ]]; then
    if [[ "$MODELS_LAYOUT" == "hf" ]]; then
        if [[ ! -d "$MODELS_ROOT/models--${MODEL//\//--}/snapshots" ]]; then
            echo "ERROR: model '$MODEL' not found in $MODELS_ROOT. Available:" >&2
            list_models | sort | sed 's/^/  /' >&2
            exit 1
        fi
        export HF_HUB_CACHE="$MODELS_ROOT"
    else
        if [[ -f "$MODELS_ROOT/$MODEL/config.json" ]]; then SERVE_MODEL_PATH="$MODELS_ROOT/$MODEL"
        elif [[ -f "$MODELS_ROOT/${MODEL##*/}/config.json" ]]; then SERVE_MODEL_PATH="$MODELS_ROOT/${MODEL##*/}"
        else
            echo "ERROR: model '$MODEL' not found in $MODELS_ROOT. Available:" >&2
            list_models | sort | sed 's/^/  /' >&2
            exit 1
        fi
    fi
    if [[ "${VLLM_OFFLINE:-1}" != "0" ]]; then
        export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
    fi
fi
export CUDA_VISIBLE_DEVICES="$GPU"

GPU_COUNT="$(awk -F, '{print NF}' <<< "$GPU")"
if (( GPU_COUNT != TP )); then
    echo "ERROR: TP=$TP but GPU list has $GPU_COUNT device(s): $GPU" >&2
    exit 1
fi

args=(
    --model "$SERVE_MODEL_PATH" --served-model-name "$MODEL"
    --host "$HOST" --port "$PORT"
    --tensor-parallel-size "$TP"
    --max-model-len "$MAX_MODEL_LEN" --max-num-seqs "$MAX_NUM_SEQS"
    --gpu-memory-utilization "$GPU_MEM_UTIL"
)
if [[ -n "$API_KEY" ]]; then
    # Export via env rather than --api-key on argv so other users cannot read it via ps.
    export VLLM_API_KEY="$API_KEY"
fi
if [[ -n "${VLLM_EXTRA_ARGS:-}" ]]; then
    # shellcheck disable=SC2206
    args+=($VLLM_EXTRA_ARGS)
fi

echo "Starting vLLM: $MODEL on http://${HOST}:${PORT}/v1 (GPUs: $GPU, TP=$TP). Log: $LOG_FILE"
if [[ "$HOST" != "127.0.0.1" && "$HOST" != "localhost" && "$HOST" != "::1" ]]; then
    NODE_FQDN="$(hostname -f 2>/dev/null || hostname)"
    echo "Shared cluster endpoint: http://${NODE_FQDN}:${PORT}/v1"
    if [[ -f "$KEY_FILE" ]]; then
        echo "API key stored in (0600): $KEY_FILE"
    else
        echo "API key: taken from VLLM_API_KEY environment variable."
    fi
fi
if [[ "$MODE" == "fg" ]]; then
    exec "$PYTHON_BIN" -m vllm.entrypoints.openai.api_server "${args[@]}"
fi
nohup "$PYTHON_BIN" -m vllm.entrypoints.openai.api_server "${args[@]}" > "$LOG_FILE" 2>&1 < /dev/null &
echo $! > "$PID_FILE"
echo "Started PID $(cat "$PID_FILE"). Check: $0 --status"
