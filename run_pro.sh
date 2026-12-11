#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export MUJOCO_GL=${MUJOCO_GL:-egl}
export LIBERO_TYPE=${LIBERO_TYPE:-pro}
export LIBERO_PRO_ASSET_PATH=${LIBERO_PRO_ASSET_PATH:-/root/autodl-tmp/libero_pro_assets}
PY=${PY:-python}
SHARDS=${SHARDS:-3}
ARMS=${ARMS:-vla,scripted,harness}
mkdir -p results

for i in ${SHARD_IDS:-$(seq 0 $((SHARDS - 1)))}; do
  LOG="results/pro_eval_s${i}.log"
  nohup setsid "$PY" experiments/eval_pro.py \
    --suites "${SUITES:-libero_object_swap,libero_10_task}" \
    --tasks 0,1,2,3,4,5,6,7,8,9 \
    --episodes-per-task "${EP:-1}" --seed-start 1000 \
    --arms "$ARMS" \
    --shard-index "$i" --shard-count "$SHARDS" \
    --planner api --model openai-chat:deepseek-flash \
    --base-url https://api.deepseek.com/v1 \
    --am-checkpoint "${AM_CHECKPOINT:-/root/autodl-tmp/models/pi05_libero_conv}" \
    --memory-profile local \
    --episode-budget 520 --max-turns 100 --planner-timeout-s 1800 \
    --output-dir results/pro_eval \
    >> "$LOG" 2>&1 &
  echo "shard $i pid $! log $(pwd)/$LOG"
done
