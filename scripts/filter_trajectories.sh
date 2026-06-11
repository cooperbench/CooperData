#!/bin/bash
# Filter trajectories in a CooperData/CooperTrain dataset using an LLM judge.
#
# Usage:
#   bash scripts/filter_trajectories.sh [DATASET_PATH] [SETTING] [JUDGE_MODEL] \
#       [PROTOCOL_CONFIG] [OUTPUT] [WORKERS]
#
# All arguments have defaults and can be overridden positionally or by editing
# the variables at the top of this script.

set -euo pipefail
cd "$(dirname "$0")/.."

DATASET="${1:-../CooperTrain/logs/qwen35-9b-git-coop}"
SETTING="${2:-coop}"
JUDGE_MODEL="${3:-gemini/gemini-3-flash-preview}"
PROTOCOL_CONFIG="${4:-}"
OUTPUT="${5:-approved_trajectories.json}"
WORKERS="${6:-4}"

# Load env (API keys, etc.) if .env exists
if [[ -f .env ]]; then
    set -a && source .env && set +a
fi

ARGS=(
    --dataset     "$DATASET"
    --setting     "$SETTING"
    --judge-model "$JUDGE_MODEL"
    --output      "$OUTPUT"
    --workers     "$WORKERS"
)
if [[ -n "$PROTOCOL_CONFIG" ]]; then
    ARGS+=(--protocol-config "$PROTOCOL_CONFIG")
fi

uv run python -m cooperdata.filter_trajectories "${ARGS[@]}"
