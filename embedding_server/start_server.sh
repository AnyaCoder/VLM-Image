#!/bin/bash

set -euo pipefail

if [ -z "${CUDA_VISIBLE_DEVICES:-}" ]; then
    CUDA_VISIBLE_DEVICES="7"
fi

if [ -z "${EMBEDDING_MODEL_NAME:-}" ]; then
    EMBEDDING_MODEL_NAME="Qwen/Qwen3-Embedding-0.6B"
fi

IFS=',' read -ra GPUS <<< "$CUDA_VISIBLE_DEVICES"

cd "$(dirname "$0")"

for gpu in "${GPUS[@]}"; do
    port=$((8300 + gpu))
    echo "Starting embedding server on GPU $gpu port $port model $EMBEDDING_MODEL_NAME"
    CUDA_VISIBLE_DEVICES=$gpu python embedding_service.py --port "$port" --model-name "$EMBEDDING_MODEL_NAME" &
done

wait
