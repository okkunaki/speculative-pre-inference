#!/bin/sh
# Start llama-server with the settings the experiments rely on.
#   usage: scripts/serve.sh [huggingface-repo:quant]
exec llama-server -hf "${1:-Qwen/Qwen3-8B-GGUF:Q4_K_M}" --no-mmproj \
    --host 127.0.0.1 --port "${SPI_PORT:-8089}" \
    -c "${SPI_CTX:-32768}" -np 1 -b 256 --jinja --reasoning off --metrics -cram 0
