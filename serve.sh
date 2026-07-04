#!/usr/bin/env bash
# Start the local completion server manually (the plugin normally does this
# itself). Mirrors the defaults in LineCompletion.sublime-settings.
set -eu
cd "$(dirname "$0")"

export LD_LIBRARY_PATH="$PWD/bin-vulkan${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec bin-vulkan/llama-server \
    -m models/qwen2.5-coder-1.5b-q4_k_m.gguf \
    --port 8012 \
    --ctx-size 4096 \
    --cache-reuse 256 \
    -ngl 99
