#!/usr/bin/env bash
# Start N ollama servers per GPU (ports 11434, 11435, ...), each pinned to one GPU.
# qwen3.5 (hybrid recurrent arch) does not support parallel requests inside one
# server, so throughput comes from running several single-stream servers.
# Vulkan is disabled: otherwise ollama also sees the other GPU through Vulkan
# and both servers can land on the same card.
#
# usage: ollama_cluster.sh start [per_gpu=3] [ctx=4096] | stop | hosts
set -euo pipefail
ROOT=${SLM_ROOT:-/media/NG/copperpilot-slm}
export OLLAMA_MODELS=$ROOT/ollama-models
NGPU=$(nvidia-smi -L | wc -l)
cmd=${1:-start}; PER=${2:-3}; CTX=${3:-4096}

case $cmd in
  start)
    port=11434
    for ((g=0; g<NGPU; g++)); do
      for ((k=0; k<PER; k++)); do
        CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$g OLLAMA_VULKAN=0 \
        OLLAMA_HOST=127.0.0.1:$port OLLAMA_NUM_PARALLEL=1 OLLAMA_KEEP_ALIVE=-1 \
        OLLAMA_CONTEXT_LENGTH=$CTX OLLAMA_FLASH_ATTENTION=1 \
          nohup ollama serve > "$ROOT/logs/ollama-$port.log" 2>&1 &
        port=$((port+1))
      done
    done
    sleep 3; echo "started $((NGPU*PER)) servers" ;;
  stop)
    pkill -f "ollama serve" || true; sleep 2; echo stopped ;;
  hosts)
    n=$((NGPU*PER)); out=""
    for ((i=0; i<n; i++)); do out+="http://127.0.0.1:$((11434+i)),"; done
    echo "${out%,}" ;;
esac
