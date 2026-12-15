#!/usr/bin/env bash
# usage: rl_launch.sh <gpu> <name> <init.pt> [rl.py args...]
ROOT=${SLM_ROOT:-/media/NG/copperpilot-slm}; D=${SLM_DATA:-$ROOT/data/ds_v2}; V=${SLM_VOCAB:-2048}
gpu=$1; name=$2; init=$3; shift 3
mkdir -p $ROOT/runs/$name; cd "$(dirname "$0")"
CUDA_VISIBLE_DEVICES=$gpu nohup $ROOT/venv/bin/python rl.py --init $init --dataset $D/dataset.json --tok $D/tok$V.bin \
  --golden ../eval/golden.yaml --categories ../datagen/categories.yaml --out $ROOT/runs/$name "$@" > $ROOT/runs/$name/stdout.log 2>&1 &
echo "launched $name on gpu $gpu"
