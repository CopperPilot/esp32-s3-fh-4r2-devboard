#!/usr/bin/env bash
# Rebuild all HTML reports from the run directories.
set -euo pipefail
ROOT=${SLM_ROOT:-/media/NG/copperpilot-slm}; R=$ROOT/runs; PY=$ROOT/venv/bin/python; cd "$(dirname "$0")"
$PY make_dataset_report.py $ROOT/data/gen_v2 $ROOT/data/ds_v2 01_dataset.html
$PY make_training_report.py $R 02_training.html
G1="Round 1: plain RL (no guided exploration)"; G2="Round 2: fallback injected as a group member"
G3="Round 3: fallback as a clipped advantage-weighted term"; G4="Round 4: plus rollouts on hand-written questions"
$PY make_rl_report.py $R 03_rubric_rl.html r3_v2048_seedp_reg rl4_awr_judge_seed \
  "$G1:rl1_grpo=GRPO" "$G1:rl1_dpo=DPO" "$G1:rl1_grpo_judge=GRPO + judge" \
  "$G2:rl2_grpo_fb=GRPO + fallback (unclipped)" "$G2:rl2_dpo_fb=DPO + fallback" \
  "$G3:rl3_grpo_awr=GRPO + clipped fallback" "$G3:rl3_grpo_awr_judge=same + judge" \
  "$G4:rl4_grpo_seed_only=GRPO, seed rollouts only" "$G4:rl4_awr_seed=clipped fallback + seeds" \
  "$G4:rl4_awr_judge_seed=clipped fallback + seeds + judge (final)"
$PY make_summary.py $R $ROOT/data/ds_v2 r3_v2048_seedp_reg rl4_awr_judge_seed 00_summary.html
