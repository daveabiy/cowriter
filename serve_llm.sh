#!/usr/bin/env bash
# Optional: start a local vLLM server (OpenAI-compatible) for Cowriter.
# Requires a Python environment with vLLM installed (VLLM_PYTHON, default: python3 on PATH).
#
# Usage: MODEL=<hf-model-id> [TP=1] [GPU=0] ./serve_llm.sh [--fg|--status|--stop]
# All settings can also be placed in .env (see .env.example).
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "$DIR/.env" ]]; then set -a; . "$DIR/.env"; set +a; fi

DATA_HOME="${COWRITER_HOME:-$HOME/.cowriter}"
mkdir -p "$DATA_HOME"
LOG_FILE="$DATA_HOME/vllm.log"
PID_FILE="$DATA_HOME/vllm.pid"

PORT="${VLLM_PORT:-8001}"
HOST="${VLLM_HOST:-127.0.0.1}"
MODEL="${MODEL:-${LLM_MODEL:-}}"
TP="${TP:-${VLLM_TP:-1}}"
GPU="${GPU:-${VLLM_GPU:-0}}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-${VLLM_MAX_MODEL_LEN:-32768}}"
MAX_NUM_SEQS="${VLLM_MAX_NUM_SEQS:-16}"
GPU_MEM_UTIL="${GPU_MEM_UTIL:-${VLLM_GPU_MEM_UTIL:-0.85}}"
PYTHON_BIN="${VLLM_PYTHON:-$(command -v python3 || true)}"
MODE="bg"

for arg in "$@"; do
    case "$arg" in
        --stop) MODE="stop" ;;
        --status) MODE="status" ;;
        --fg|--foreground) MODE="fg" ;;
        -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
        *) echo "ERROR: Unknown argument: $arg" >&2; exit 2 ;;
    esac
done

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
    if curl -sf "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1; then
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
if curl -sf "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1; then
    echo "A vLLM server is already responding at http://localhost:${PORT}/v1 (stop: $0 --stop)"
    exit 0
fi

# Optional model cache location (default: Hugging Face default).
if [[ -n "${VLLM_HF_HOME:-}" ]]; then export HF_HOME="$VLLM_HF_HOME"; fi
export CUDA_VISIBLE_DEVICES="$GPU"

GPU_COUNT="$(awk -F, '{print NF}' <<< "$GPU")"
if (( GPU_COUNT != TP )); then
    echo "ERROR: TP=$TP but GPU list has $GPU_COUNT device(s): $GPU" >&2
    exit 1
fi

args=(
    --model "$MODEL" --served-model-name "$MODEL"
    --host "$HOST" --port "$PORT"
    --tensor-parallel-size "$TP"
    --max-model-len "$MAX_MODEL_LEN" --max-num-seqs "$MAX_NUM_SEQS"
    --gpu-memory-utilization "$GPU_MEM_UTIL"
)
if [[ -n "${VLLM_EXTRA_ARGS:-}" ]]; then
    # shellcheck disable=SC2206
    args+=($VLLM_EXTRA_ARGS)
fi

echo "Starting vLLM: $MODEL on http://${HOST}:${PORT}/v1 (GPUs: $GPU, TP=$TP). Log: $LOG_FILE"
if [[ "$MODE" == "fg" ]]; then
    exec "$PYTHON_BIN" -m vllm.entrypoints.openai.api_server "${args[@]}"
fi
nohup "$PYTHON_BIN" -m vllm.entrypoints.openai.api_server "${args[@]}" > "$LOG_FILE" 2>&1 < /dev/null &
echo $! > "$PID_FILE"
echo "Started PID $(cat "$PID_FILE"). Check: $0 --status"
