#!/usr/bin/env bash
# Start (or reuse) the Qwen3-ASR llama-server on 127.0.0.1:10995 — GPU build.
# Derived from the production launcher (sanitized paths + strict readiness).
#
# Provenance of the served artifacts (verified live 2026-12-15; local sha256 == HF LFS oid):
#   text    : Qwen3-ASR-1.7B-Q8_0.gguf 2,165,035,232 B  cd5f5ce9d7c9c03ff47d54d7f2726e63a39e61e3001640c5d08b6e4d3aed1e6d
#   mmproj  : mmproj-Qwen3-ASR-1.7B-BF16.gguf 641,774,016 B  bcce9cc8214aa8b853e379df109f9c809d65857e2f20e26603d600a89f0e0ec2
#   source  : https://huggingface.co/ggml-org/Qwen3-ASR-1.7B-GGUF  (files downloaded under their HF names;
#             local filenames above are the on-disk names on the reference box — keep whichever you use, the
#             paths are variables below)
#   server  : unslothai/llama.cpp @ 977c48a25ea5b0db649c018479fa5709a7863108 — the qwen3a (Qwen3-ASR) mtmd
#             support is in this fork's tree; no manual patch required
#   build   : cmake -B build -DGGML_CUDA=ON (CUDA arch 121a-real on DGX Spark; nvcc from CUDA 13.3),
#             cmake --build build --target llama-server llama-mtmd-cli
#
# Memory behavior: --sleep-idle-seconds 120 fully unloads model+KV after 2 min idle; the next
# request blocks ~3 s for reload (measured via the full Hermes pipeline, 2026-10-31). /health and
# /props probes do NOT wake it. While reloading, llama-server answers HTTP 503 "Loading model" to
# ALL requests — the strict readiness probe below treats any non-200-or-non-ok body as NOT ready.
#
# On the reference host the image server and LLM start before FastH3.
# Production ASR was started manually. The example wrapper can try the CPU
# build if a new GPU context is unavailable.
set -u
LLAMA="${ASR_LLAMA:-$HOME/llama.cpp-asr/build/bin/llama-server}"
MODEL="${ASR_MODEL:-$HOME/models/Qwen3-ASR-1.7B-text-Q8_0.gguf}"
MMPROJ="${ASR_MMPROJ:-$HOME/models/mmproj-Qwen3-ASR-1.7B-bf16.gguf}"
PIDF="${ASR_PID:-$HOME/strata/asr.pid}"
LOG="${ASR_LOG:-$HOME/strata/asr.log}"
mkdir -p "$(dirname "$PIDF")"

ready() { curl -fsS --max-time 3 http://127.0.0.1:10995/health 2>/dev/null | grep -q '"status":"ok"'; }
ready && { echo "asr already up"; exit 0; }

[ -x "$LLAMA" ] || { echo "asr-run: llama-server not found: $LLAMA" >&2; exit 1; }
[ -f "$MODEL" ] && [ -f "$MMPROJ" ] || { echo "asr-run: GGUF weights missing ($MODEL / $MMPROJ)" >&2; exit 1; }

nohup "$LLAMA" -m "$MODEL" --mmproj "$MMPROJ" \
  -c 4096 -ngl 99 --jinja --media-path "$HOME/asr-media/" --port 10995 -t 4 \
  --sleep-idle-seconds 120 \
  > "$LOG" 2>&1 &
echo $! > "$PIDF"

for i in $(seq 1 120); do
  ready && { echo "asr up after ${i}s"; exit 0; }
  kill -0 "$(cat "$PIDF")" 2>/dev/null || { echo "asr-run: server died during load; last log lines:" >&2; tail -5 "$LOG" >&2; exit 1; }
  sleep 1
done
echo "asr-run: not ready within 120 s; see $LOG" >&2
exit 1
