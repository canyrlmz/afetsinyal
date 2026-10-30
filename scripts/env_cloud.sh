#!/usr/bin/env bash
# HumAID bulut GPU ortamı (Linux). Kullanım:  source humaid_agent/scripts/env_cloud.sh [KÖK]
# KÖK: humaid_agent, results/baseline_v2 ve experiments klasörlerini içeren dizin (ör. /workspace/HumAID).
HUMAID_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
export HUMAID_ROOT
export HUMAID_RESULTS_DIR="$HUMAID_ROOT/results/baseline_v2"
export HUMAID_RUNS_DIR="$HUMAID_ROOT/experiments"
export HF_HOME="$HUMAID_ROOT/cache"
export HF_HUB_DISABLE_TELEMETRY=1 PYTHONUTF8=1 TOKENIZERS_PARALLELISM=false
mkdir -p "$HUMAID_RUNS_DIR" "$HF_HOME"
echo "HumAID kök: $HUMAID_ROOT | HF_HOME: $HF_HOME | deneyler: $HUMAID_RUNS_DIR"
