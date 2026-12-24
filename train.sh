#!/usr/bin/env bash
# Train NCF + MLP, then draw figures. Logs go to ml/results/logs/.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv_linux/bin/python" ]; then
  echo "Missing .venv_linux, run ./setup.sh first" >&2
  exit 1
fi
mkdir -p ml/results/logs
# Only this project's training process sees the GPU; global CUDA config is untouched.
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
.venv_linux/bin/python -m ml.run_training 2>&1 | tee "ml/results/logs/train_$(date +%Y%m%d_%H%M%S).log"
