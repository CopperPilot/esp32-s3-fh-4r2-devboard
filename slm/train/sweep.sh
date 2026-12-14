#!/usr/bin/env bash
# usage: sweep.sh <gpu> <name> [train.py args...]   (runs in background, logs to runs/<name>/stdout.log)
ROOT=${SLM_ROOT:-/media/NG/copperpilot-slm}; D=${SLM_DATA:-$ROOT/data/ds_v1}
gpu=$1; name=$2; shift 2
V=512; for a in "$@"; do case $prev in --vocab-size) V=$a;; esac; prev=$a; done
mkdir -p $ROOT/runs/$name
cd "$(dirname "$0")"
CUDA_VISIBLE_DEVICES=$gpu nohup $ROOT/venv/bin/python train.py --dataset $D/dataset.json --tok $D/tok$V.bin \
  --golden ../eval/golden.yaml --out $ROOT/runs/$name "$@" > $ROOT/runs/$name/stdout.log 2>&1 &
echo "launched $name on gpu $gpu"
