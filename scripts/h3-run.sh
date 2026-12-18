#!/usr/bin/env bash
# Persistent local queue. No secondary HTTP server or model copy.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
fv="$PWD/runtime/fastvideo"
python="$fv/.venv/bin/python"
if [[ ! -x "$python" || "$(git -C "$fv" rev-parse HEAD)" != da7e57344e8f2edc9f112c7c74ea7c89a3f674ec ]]; then
    echo 'Install the pinned FastVideo checkout and Python environment first.' >&2
    exit 1
fi
git -C "$fv" apply --reverse --check "$PWD/configs/h3/uma-offload.patch"
unset FASTVIDEO_H3_ADALN_DUMP FASTVIDEO_H3_ADALN_CACHE FASTVIDEO_H3_ADALN_TABLE
"$python" scripts/build-adaln.py --check
export PYTHONPATH="$fv"
export FASTVIDEO_ATTENTION_BACKEND=VIDEO_SPARSE_ATTN_H3
export FASTVIDEO_VSA_TRITON=1 FASTVIDEO_VSA_PTX_BLACKWELL=0 FASTVIDEO_FA4=0
export FASTVIDEO_H3_VSA_FINE_ATTENTION=emulator-bf16
export FASTVIDEO_H3_PINNED_SWAP=0 FASTVIDEO_UNIFIED_MEMORY_CAN_SWAP=1
export FASTVIDEO_LAYERWISE_RESIDENT_BLOCKS=0 FASTVIDEO_LAYERWISE_OFFLOAD_BUFFERS=1
export FASTVIDEO_H3_PARK_MODULES=vae,audio_vae
export FASTVIDEO_H3_GATE_CHUNK_ROWS=2048 FASTVIDEO_H3_FFN_CHUNK_TOKENS=4096
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export MAX_JOBS=2 FASTVIDEO_CUDA_MEMORY_CAP_GIB=22 FASTVIDEO_MEMORY_REPORT=1
export FASTVIDEO_H3_VAE_NVFP4_DECODER="$PWD/models/h3-omni/vae_decoder_nvfp4_fast/decoder-nvfp4.safetensors"
export FASTVIDEO_H3_ADALN_TABLE="$PWD/runtime/ref2va-adaln.pt"
exec "$python" -u scripts/h3-queue.py "$@"
