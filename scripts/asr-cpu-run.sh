#!/usr/bin/env bash
# Qwen3-ASR on llama.cpp CPU build (port 10995 fallback) — derived from the production launcher
# (sanitized paths and readiness check). The example wrapper uses this build
# if the GPU launcher cannot start the server.
#
# CPU build (same unslothai/llama.cpp commit as the GPU build):
#   cmake -B build-cpu -DGGML_CUDA=OFF && cmake --build build-cpu --target llama-server llama-mtmd-cli
# Pitfall (GB10, Nov 2026): the llama-server target can fail in llama-ui-assets codegen
# (missing bundle .css/.js); fix by reusing the GPU tree's cached UI bundle first:
#   cp -r build/tools/ui/{dist,dist.tar.gz,dist.tar.gz.sha256,.ui-stamp,.ui-embed.sha256} build-cpu/tools/ui/
# A GGML_CUDA=OFF rebuild is REQUIRED — the CUDA build hard-links libggml-cuda.so, so
# LD_LIBRARY_PATH tricks cannot turn it into a CPU-only run.
#
# Measured on DGX Spark (Dec 5 2026, same Q8_0 + BF16 weights as the GPU build):
#   25-s audio clip ~7.2 s warm; first request after the 300 s sleep-idle
#   reload took ~30 s. Long idle sleep is deliberate: it lets the resident CPU build unload.
# Note: -ngl 0 + -t 10 are the CPU-build flags; -t 10 = CPU thread count (tune to your box).
set -u
LLAMA="${ASR_LLAMA_CPU:-$HOME/llama.cpp-asr/build-cpu/bin/llama-server}"
MODEL="${ASR_MODEL:-$HOME/models/Qwen3-ASR-1.7B-text-Q8_0.gguf}"
MMPROJ="${ASR_MMPROJ:-$HOME/models/mmproj-Qwen3-ASR-1.7B-bf16.gguf}"
PIDF="${ASR_PID:-$HOME/strata/asr-cpu.pid}"
LOG="${ASR_LOG:-$HOME/strata/asr-cpu.log}"
mkdir -p "$(dirname "$PIDF")"

ready() { curl -fsS --max-time 3 http://127.0.0.1:10995/health 2>/dev/null | grep -q '"status":"ok"'; }
ready && { echo "server already up on 10995"; exit 0; }

[ -x "$LLAMA" ] || { echo "asr-cpu-run: CPU llama-server not found: $LLAMA (build it first, see header)" >&2; exit 1; }
[ -f "$MODEL" ] && [ -f "$MMPROJ" ] || { echo "asr-cpu-run: GGUF weights missing ($MODEL / $MMPROJ)" >&2; exit 1; }

nohup "$LLAMA" -m "$MODEL" --mmproj "$MMPROJ" \
  -c 4096 -ngl 0 -t 10 --jinja --media-path "$HOME/asr-media/" --port 10995 \
  --sleep-idle-seconds 300 \
  > "$LOG" 2>&1 &
echo $! > "$PIDF"

for i in $(seq 1 120); do
  ready && { echo "asr-cpu up after ${i}s"; exit 0; }
  kill -0 "$(cat "$PIDF")" 2>/dev/null || { echo "asr-cpu-run: server died during load; last log lines:" >&2; tail -5 "$LOG" >&2; exit 1; }
  sleep 1
done
echo "asr-cpu-run: not ready within 120 s; see $LOG" >&2
exit 1
