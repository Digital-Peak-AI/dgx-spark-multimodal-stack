# Share a DGX Spark between veloGB10 and FastH3 Omni

**December 18, 2026 reference profile** · [Main recipe](../RECIPE.md) · [Verification scope](../PROVENANCE.md#december-18-2026-shared-profile)

Run Qwen Image first, Qwen3.8-Flash-Next second and one persistent FastVideo worker last. Scheduled language requests have priority. Leave both servers loaded during video work. The worker handles one reference image and one audio clip per job. It needs no second H3 server on port 8790.

| Process | Interface | Main settings |
| --- | --- | --- |
| Qwen Image 2.1 | Loopback 1234 | Q8_0 diffusion model, BF16 VAE, Q4_K_XL vision-language encoder, memory mapping |
| [veloGB10 v0.8.4](../scripts/velo-run.sh) | Loopback 10994 | EXL3 3.05 bpw, six lanes, 131,072-token ceiling, Q8 KV, lazy 7 GB pool |
| [FastH3 Omni](../scripts/h3-run.sh) | Local directory `queue/` | Ref2VA, NVFP4, 8 forwards, one precomputed AdaLN table, 22 GiB PyTorch allocator setting |
| Speech and agents | [Hermes guide](HERMES-INTEGRATION.md) | Gateway independent. ASR and extra voices outside the three-service boot sequence |

The [December 19 production timings](../BENCHMARKS.md#fasth3-omni-with-velogb10) cover four Omni renders alongside Flash-Next. The [earlier video timings](../BENCHMARKS.md#earlier-fasth3-qad-v2) used FastH3-QAD-v2. The two sets used different workloads and provide no controlled speed or quality comparison.

## 1. Prepare a fresh checkout

Use the [host checks](../RECIPE.md#check-the-host). The reference Spark has 121.6 GiB of shared memory, a 4 KiB page size, local NVMe, 100 GiB of swap with zswap enabled and a CUDA 13 toolchain. Review swap capacity and free space before enabling pageable offload. The examples leave host memory policy alone. Use a local Linux filesystem with direct I/O support for the model files. Install the [FastVideo Spark prerequisites](https://github.com/hao-ai-lab/FastVideo/blob/da7e57344e8f2edc9f112c7c74ea7c89a3f674ec/docs/getting_started/installation/spark.md), including `uv`, and FFmpeg with `ffprobe`.

Use this path for the supplied systemd examples. Run all subsequent blocks from the checkout root.

```bash
git clone https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack.git "$HOME/dgx-spark-multimodal-stack"
cd "$HOME/dgx-spark-multimodal-stack"
umask 077
mkdir -p runtime inputs outputs queue
swapon --show
df -h .
python3 models.py image
python3 models.py llm-velo
python3 models.py h3-omni
```

The three plans need **about 167 GB on disk** plus build trees, the generated table, swap and output files. Review the [upstream terms](../PROVENANCE.md#upstream-projects-and-models) before fetching. The downloader checks each file against [the manifest](../components.json). Use the two groups below in place of the older `llm` and `h3` downloads for this profile.

```bash
python3 models.py image --fetch
python3 models.py llm-velo --fetch
python3 models.py h3-omni --fetch
```

- [Flash-Next EXL3](https://huggingface.co/doth4580/Qwen3.8-Flash-Next-EXL3-3.05bpw/tree/cf3741c1608fcee95ef78292ba179de4dcddefaa) includes the matching serving configuration, regenerated tensor index, vision tower, n-gram embeddings and MTP files. Keep the supplied file names. The launcher checks the active `config.json` and index. Leave any `.native` copies alone.
- [FastH3 Omni NVFP4 QAD](https://huggingface.co/FastVideo/FastH3-Omni-NVFP4-QAD/tree/f01e6a23ac6066aa9eb622cf94b6259442e70ec2) supplies `transformer_ref/`, the text encoder and processor, tokenizer, video and audio VAEs, both schedulers, pipeline metadata and the fast eight-layer NVFP4 decoder. This subset excludes the alternative transformer and larger decoder. Keep the full video VAE for encoding.

Follow the [image build](../RECIPE.md#image-build) and [language runtime extraction](../RECIPE.md#language-engine) once. They create `runtime/sd/build/bin/sd-server` and `runtime/velo-0.8.4/velogb10/gb10_inference`. Finish the build steps below before starting services on a new host.

## 2. Install the pinned FastVideo source

The [small patch](../configs/h3/uma-offload.patch) lets the launcher retain the configured layerwise and VAE offload on GB10 by setting `FASTVIDEO_UNIFIED_MEMORY_CAN_SWAP=1`. FastVideo otherwise disables offload on unified memory. Use this opt-in with working swap and pageable buffers. It changes the offload decision only. FastVideo already implements the [AdaLN table loader](https://github.com/hao-ai-lab/FastVideo/blob/da7e57344e8f2edc9f112c7c74ea7c89a3f674ec/fastvideo/models/dits/minimax_h3.py#L721-L772).

```bash
(
  set -e
  git clone https://github.com/hao-ai-lab/FastVideo.git runtime/fastvideo
  git -C runtime/fastvideo checkout --detach da7e57344e8f2edc9f112c7c74ea7c89a3f674ec
  git -C runtime/fastvideo apply --check "$PWD/configs/h3/uma-offload.patch"
  git -C runtime/fastvideo apply "$PWD/configs/h3/uma-offload.patch"
  cd runtime/fastvideo
  uv venv --python 3.12 --python-preference only-managed
  . .venv/bin/activate
  git submodule update --init --recursive fastvideo-kernel/include/cutlass fastvideo-kernel/include/tk
  MAX_JOBS=2 CMAKE_BUILD_PARALLEL_LEVEL=2 UV_TORCH_BACKEND=cu130 uv pip install -e .
  python -c 'import fastvideo, fastvideo_kernel, torch, yaml; print(torch.__version__, torch.cuda.get_device_capability())'
)
```

Build with the GB10 visible. The expected compute capability is `(12, 1)`. The source revision is pinned. The Python dependency resolver may choose different versions. Compare your environment with the versions observed on the Spark.

| Packages | Reference versions |
| --- | --- |
| Python, FastVideo, fastvideo-kernel | 3.12, 0.2.1, 0.3.5 |
| torch, torchvision, torchaudio | 2.12.0+cu130, 0.27.0+cu130, 2.11.0+cu130 |
| Triton, flashinfer-python, nvidia-cudnn-cu13 | 3.7.0, 0.7.6.post1, 9.20.0.48 |
| Diffusers, Transformers, Accelerate, safetensors | 0.43.0, 5.15.1, 1.0.1, 0.8.0 |
| NumPy, Pydantic, PyYAML | 2.5.4, 2.14.4, 6.0.4 |

Save your resolved environment locally with `uv pip freeze --python runtime/fastvideo/.venv/bin/python > runtime/fastvideo-freeze.txt`.

## 3. Generate one AdaLN table

Run this once on an idle machine. Leave the three `FASTVIDEO_H3_ADALN_*` variables unset in the build shell. This reads the checkpoint, verifies all files and runs the projections on CPU. It needs no reference media or video render.

```bash
PYTHONPATH="$PWD/runtime/fastvideo" runtime/fastvideo/.venv/bin/python -u scripts/build-adaln.py
runtime/fastvideo/.venv/bin/python scripts/build-adaln.py --check
```

[The builder](../scripts/build-adaln.py) uses FastVideo's schedulers, timestep embedding and adaptive layer normalization (AdaLN) projection code. It hides CUDA and replaces an unused GPU-only attention extension with a process-local stub that raises if called. It reads BF16 projection weights in tiles with Linux direct I/O, checks each output against the CPU cache path, then reloads the table through FastVideo with the original projection weights absent. Expect **50 blocks × 24 keys = 1,200 verified projections** and `CUDA initialized: False`. These are CPU consistency checks. Video quality and bitwise agreement with full GPU inference require separate comparisons.

Keep both `runtime/ref2va-adaln.pt` and `runtime/ref2va-adaln.json` private to this installation. The launcher checks the table's SHA-256, model revision, file sizes and modification times before importing FastVideo. Run `python3 models.py h3-omni --verify` for full weight integrity. Use only locally built, trusted tables. To rebuild, stop the worker while idle and move both files aside first. Review the schedule and builder before changing any upstream pin.

### What the table saves

The eight-step PDD schedule visits indices 0 through 32 in strides of four. The table stores projected timestep embeddings for paired image/audio, image-only and audio-only reference layouts. The public worker accepts **paired** references. The builder compares the paired timestep vectors with the digest from the reference CUDA scheduler. Prompt, media contents, seed and portrait versus landscape orientation leave these timestep keys unchanged. A different checkpoint, pipeline, scheduler, precision or step count can change them. With projection weights skipped, a missing key cannot be computed from those weights. Keep such jobs separate.

| Transformer payload | Decimal GB |
| --- | ---: |
| Original reference transformer | 39.68 |
| BF16 AdaLN projection tensors skipped | −26.02 |
| Locally generated table added | +0.75 |
| Estimated remaining transformer plus table | **14.40** |

The reference table was 745,559,079 bytes. The estimated reduction is **25.28 GB** from the original byte counts. This accounts for transformer data only. The warm text encoder, decoder, VAEs, activations, workspaces, CPU buffers and allocator reservations also use shared RAM. The table takes effect when the transformer loads. A warm encoder alone cannot demonstrate this saving.

## 4. Start and check each service

Use separate terminals for foreground runs. Use the [systemd examples](#6-optional-user-services) instead when you want unattended starts. Avoid duplicate processes.

1. Run the [image launch command](../RECIPE.md#1-load-the-image-service-first) and wait for its model list.
2. Start the [language launcher](../scripts/velo-run.sh) with `bash scripts/velo-run.sh`. Check the endpoints and run a small request from another terminal.
3. Start the [queue launcher](../scripts/h3-run.sh) with `bash scripts/h3-run.sh`. Wait for `RQ-LOADED-WARM` before submitting the first job.

```bash
curl -fsS http://127.0.0.1:1234/v1/models
curl -fsS http://127.0.0.1:10994/health
curl -fsS http://127.0.0.1:10994/v1/models
python3 example.py
```

Use the advertised model ID with `example.py --model` and in [Hermes routing](HERMES-INTEGRATION.md#model-routing) if it differs from `Qwen3.8-Flash-Next`. The public examples bind to loopback and omit the reference host's privileged system-wide file cache flush.

### veloGB10 memory and routing settings

| v0.8.4 setting | Effect |
| --- | --- |
| `--max-batch 6 --max-seq-len 131072 --kv-cache q8` | Six serving lanes. The ceiling applies to a sequence. Six simultaneous full windows are not guaranteed. |
| `--kv-pool lazy --kv-pool-gb 7` | Map KV pages on demand from one 7 GB shared pool. Idle lane pages can be reused. A busy lane can reach its length limit when the pool is full. |
| `--prefix-cache on --copy-span-lanes on --prefix-ckpt-mem-gb 0` | Retain prefix reuse and cross-lane copying with the separate prefix checkpoint memory budget set to zero. |
| `--kv-spill auto --ple-ram ssd` | Save replaced conversations' prompt state and read n-gram rows through the OS page cache. Spill occurs on lane replacement. It cannot continuously shrink active contexts. |
| `--fit-floor-gb 5 --vision-embed-cache-mb 0` | Plan for 5 GB free at startup and disable the separate image embedding cache. Other workloads can consume that headroom later. |
| `--thinking on --reasoning-effort medium` | Default for chat. Scheduled requests can override reasoning per job. |
| Default `--exl3-dense-resident` behavior | Flash-Next can keep decoded dense matrices for subsequent prefill passes when space permits. This trades memory for avoiding repeated work. |

The [v0.8.4 options](https://github.com/sf-stav/veloGB10/blob/473207e9949c1ea35692c0a85ba81b832aa08c5c/src/opts_table.rs) distinguish the fit floor from the host memory watchdog. The launcher keeps the **5 GB watchdog** by default. The reference deployment disabled it with `VELO_WATCHDOG_GB=0 bash scripts/velo-run.sh` (equivalent to `--mem-watchdog-gb 0`). This removes a runtime safeguard. Review that choice before reproducing it.

Treat spill data as sensitive prompt state. Check `findmnt -T /tmp` because `auto` uses `/tmp/gb10_kv_spill`. A tmpfs consumes memory. For a dedicated SSD directory, use a private directory and supply its absolute path in place of `auto`.

### How H3 shares the machine

[The YAML](../configs/h3/ref2va.yaml) selects the Ref2VA modular pipeline, one GPU, TP/SP 1, no FSDP, NVFP4 `h3_dit_vsa`, layerwise DiT offload, VAE offload, unpinned memory and sequential loading. Warm startup loads the encoder. On demand the pipeline moves through encoding, transformer inference and decoding. H3's `lazy_module_load: false` is independent of veloGB10's lazy KV pool.

[The launcher](../scripts/h3-run.sh) selects Triton VSA with BF16 fine attention, disables FP4 attention, FA4, PTX Blackwell attention and pinned swap, parks the video and audio VAEs, keeps zero extra transformer blocks resident and uses one offload buffer. It chunks the gate at 2,048 rows and the FFN at 4,096 tokens. The **22 GiB** setting limits the PyTorch CUDA allocator. Total process and system memory can exceed it.

The [timed production jobs](../BENCHMARKS.md#fasth3-omni-with-velogb10) requested **271 frames** with heads-first attention enabled via `FASTVIDEO_H3_VSA_HEADS_FIRST_TILE=1`. The public queue validates **239 frames** and the launcher inherits that environment variable if set. To enable the same attention setting for a foreground worker, start it with `FASTVIDEO_H3_VSA_HEADS_FIRST_TILE=1 bash scripts/h3-run.sh` at step 3 above. The example retains its 239-frame schedule.

## 5. Submit a reference video

Keep the checked-in warm template unchanged. Use your own local garden image and a short audio recording you have permission to use. For example, copy the resulting `outputs/cover.png` from `python3 example.py --image` to `inputs/garden.png` and place a WAV file at `inputs/ambience.wav`. The template uses a synthetic prompt and seed 42.

```bash
(
  set -e
  test ! -e queue/garden.yaml
  test ! -e inputs/garden.yaml
  cp configs/h3/ref2va.yaml inputs/garden.yaml
  bash scripts/h3-run.sh --check inputs/garden.yaml
  mv inputs/garden.yaml queue/garden.yaml
)
```

The check validates the table, patch and job locally without starting a second generator. Keep `inputs/` and `queue/` on the same filesystem for an atomic rename. Submit only trusted local YAML. [The worker](../scripts/h3-queue.py) takes an exclusive lock, polls every 20 seconds and handles jobs in filename order. It moves completed YAML to `queue/done/` after finding a nonempty MP4. Inspect `queue/rejected/` and the worker log if a job needs correction. Keep input files, prompts, logs and outputs local.

For each new job, copy the template to `inputs/<name>.yaml`. Use letters, digits, underscores and hyphens. Change the prompt, the two input paths under `inputs/`, seed and orientation as needed. Set the output to `outputs/<name>.mp4` and use a fresh name each time. The worker accepts **480 × 832** or **832 × 480**, 239 requested frames, 24 fps, eight steps, guidance 1.0 and no batched CFG. FastVideo can align the frame count internally. Use postprocessing for a 1080p export.

On the first render, look for both `Skipping 100 AdaLN projection tensors` and `AdaLN modulation: precomputed tables from`. Confirm the output dimensions, duration and audio, then inspect playback.

```bash
ffprobe -v error -show_entries stream=codec_type,width,height,avg_frame_rate,nb_frames:format=duration outputs/garden.mp4
```

## 6. Optional user services

Use this on a fresh installation after testing in the foreground. Stop the foreground copies first. The examples use the checkout under `%h/dgx-spark-multimodal-stack`. Review existing service names and paths before installation. The image and language units wait for their HTTP probes. The queue starts after the language endpoint is ready. Its warm log is the model readiness signal.

```bash
(
  set -e
  dest="$HOME/.config/systemd/user"
  mkdir -p "$dest"
  for unit in dgx-image velo-engine-10994 tk-rq; do
    test ! -e "$dest/$unit.service"
    install -m 0644 "systemd/$unit.service.example" "$dest/$unit.service"
  done
  systemctl --user daemon-reload
  systemctl --user enable --now dgx-image.service velo-engine-10994.service tk-rq.service
)
systemctl --user status dgx-image velo-engine-10994 tk-rq
journalctl --user -u tk-rq.service -b --no-pager | grep -E 'RQ-LOADED-WARM|Skipping .*AdaLN|AdaLN modulation'
```

For boot before login, check `loginctl show-user "$USER" -p Linger`. If appropriate for the host, enable it with `loginctl enable-linger "$USER"`. Ensure any model volumes are mounted first. A boot script that already starts these services should start the same user units once. The H3 launcher exports the table path on every start. There is no table rebuild or separate H3 HTTP service at boot.

## 7. Schedule around language work

Before submitting video, check scheduled language demand, available memory and sustained swap traffic. The worker serializes video only. It does not reserve memory for other processes or control ASR. Defer heavy image generation, GPU ASR and additional voice model loads when they overlap with video peaks. The [CPU ASR option](HERMES-INTEGRATION.md#qwen3-asr-connector) still uses shared RAM.

```bash
free -h
cat /proc/pressure/memory
vmstat 2 5
nvidia-smi --query-compute-apps=pid,used_memory --format=csv
systemctl --user show tk-rq -p MemoryCurrent -p MemoryPeak -p MemorySwapCurrent
```

Track language latency under the actual job mix. Compare equivalent runs before drawing conclusions about speed or memory. GB10 CPU and GPU allocations overlap. Adding their free-memory counters double counts capacity. See [memory measurements and commands](../BENCHMARKS.md#memory-and-disk-io).
