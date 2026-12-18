#!/usr/bin/env bash
# Single GB10. Keep the API on loopback and run from the checkout's paths.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
engine=runtime/velo-0.8.4/velogb10/gb10_inference
model=models/llm-velo
sha256sum --check --quiet <<'HASHES'
b137f3be4f44a46851f02d4810328fc67ece3f51b93c5f71838b2348547bac01  runtime/velo-0.8.4/velogb10/gb10_inference
00726a8cf521887d85129e1b1b623f78e16c6c163cc477991ea0fbc22023dc03  models/llm-velo/config.json
559dfa501832490acebec5045aca150481aaac5fc1a92e490dc3ad8a90dee28b  models/llm-velo/model.safetensors.index.json
HASHES

# The reference deployment uses 0. Keep the engine's 5 GB safeguard by default.
exec "$engine" --server --host 127.0.0.1 --port 10994 --model-dir "$model" \
    --max-batch 6 --max-seq-len 131072 --kv-cache q8 \
    --kv-pool lazy --kv-pool-gb 7 --prefix-ckpt-mem-gb 0 \
    --fit-floor-gb 5 --mem-watchdog-gb "${VELO_WATCHDOG_GB:-5}" \
    --thinking on --reasoning-effort medium --prefix-cache on --copy-span-lanes on \
    --kv-spill auto --ple-ram ssd --vision-embed-cache-mb 0
