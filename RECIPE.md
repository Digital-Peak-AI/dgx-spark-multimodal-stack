# Running a multimodal stack on one DGX Spark

[Overview](README.md) · [Benchmarks](BENCHMARKS.md) · [Components](components.json) · [Sources and validation](PROVENANCE.md)

The core consists of a resident image server, a single language model and Hermes. Start with the two servers and a direct request to each. Add speech or schedule video only after you have a working baseline.

These Bash examples reconstruct the reported settings for a fresh test directory. The [known differences](PROVENANCE.md#what-remains-unverified) include local changes to the LLM files and missing production launchers. No clean-machine run has confirmed that the public weights and example commands reproduce the operator's setup.

## Check the host

| Item | Digital Peak's December 15, 2026 configuration |
| --- | --- |
| System | NVIDIA DGX Spark, GB10 Grace Blackwell, 20 CPU cores, aarch64 |
| Memory | 121 GB reported unified LPDDR5x |
| OS | Ubuntu 24.04.4 LTS, kernel `6.17.0-1021-nvidia`, 4 KiB pages |
| GPU software | NVIDIA open driver 610.43.02, CUDA toolkit 13.3, architecture `sm_121` |
| Storage | 916 GB NVMe and an external SSD for additional models |
| Swap | 100 GB on the reference machine |

CPU and GPU allocations share one pool. Check host availability and GPU allocations separately. Adding CUDA free memory to `MemAvailable` double counts capacity. Swap is a separate storage-backed resource. The recorded storage and swap sizes describe this installation.

```bash
uname -mrv
getconf PAGESIZE
nvcc --version
nvidia-smi
grep -E 'MemAvailable|SwapTotal|SwapFree' /proc/meminfo
df -h .
```

Use a fresh checkout on a volume with room for the models, build tree and outputs. You need Python 3.11+, Git, GNU Wget, curl, tar, sha256sum, CMake, a C++ compiler and the CUDA toolkit. Run each block from the checkout root. Keep the two servers in separate terminals so their logs remain visible.

```bash
git clone https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack.git
cd dgx-spark-multimodal-stack
```

## Select the model files

[models.py](models.py) reads [components.json](components.json). Running it with just a group prints the pinned sources, paths and sizes offline. Review each provider's terms before downloading.

| Group | Reference files | Approximate disk space |
| --- | --- | ---: |
| `image` | Qwen Image 2.1 Q8_0, matching BF16 VAE, Qwen3-VL-8B UD-Q4_K_XL | 13.47 GB |
| `llm` | Qwen3.8-Flash-Next EXL3, `3.05bpw_h5_ng5` | 85.14 GB |
| `asr` | Qwen3-ASR 1.7B Q8_0 and BF16 projector | 2.81 GB |
| `tts` | Qwen3-TTS 12Hz 1.7B Base Q8_0 and Q8_0 projector | 2.29 GB |
| `h3` | Public FastH3-QAD-v2 checkpoint files | 63.25 GB |

The core downloads total about **98.60 GB**. This is disk space, separate from runtime memory. For the two core groups, inspect the plan, then opt in to each download.

```bash
python3 models.py image
python3 models.py llm
```

```bash
python3 models.py image --fetch
python3 models.py llm --fetch
```

The helper uses `wget -c` and stores incomplete transfers as `.part` files. It checks byte counts and SHA-256 before renaming each file. A rerun checks existing files and resumes missing downloads. If a checksum fails, inspect and set aside the affected file before retrying. Use `--verify` to check an existing directory offline. Use `--root /path/to/storage` to place group directories elsewhere and update the paths in the commands below.

## Prepare the servers

### Image build

This [stable-diffusion.cpp revision](https://github.com/leejet/stable-diffusion.cpp/tree/bb5af6a8ae0eb55b76586a1b0874e11dfdd701b3) is a public reference selected for its [Qwen Image 2.1 support](https://github.com/leejet/stable-diffusion.cpp/blob/bb5af6a8ae0eb55b76586a1b0874e11dfdd701b3/docs/models/qwen_image_2.1.md). The operator's exact commit is unknown. The example builds the HTTP server without the optional web frontend.

```bash
(
  set -e
  mkdir -p runtime
  git clone https://github.com/leejet/stable-diffusion.cpp.git runtime/sd
  git -C runtime/sd checkout --detach bb5af6a8ae0eb55b76586a1b0874e11dfdd701b3
  git -C runtime/sd submodule update --init --recursive
  cmake -S runtime/sd -B runtime/sd/build -DCMAKE_BUILD_TYPE=Release \
    -DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=121 \
    -DSD_BUILD_EXAMPLES=ON -DSD_SERVER_BUILD_FRONTEND=OFF
  cmake --build runtime/sd/build --target sd-server --parallel 4
)
```

### Language engine

Use the [GB10 v0.8.4 release](https://github.com/sf-stav/veloGB10/releases/tag/v0.8.4) for this snapshot. The following block checks the archive against the recorded digest before extraction. Use an empty destination for a new installation.

```bash
(
  set -e
  mkdir -p runtime
  cd runtime
  archive=velogb10-v0.8.4-gb10-sm121.tar.gz
  wget -c "https://github.com/sf-stav/veloGB10/releases/download/v0.8.4/$archive"
  echo "f0fdd6b1bce0ab4d6329bd5e775a039408ba8e5503b30817410a34594554ba6b  $archive" | sha256sum -c -
  mkdir velo-0.8.4
  tar -xzf "$archive" -C velo-0.8.4
  echo "b137f3be4f44a46851f02d4810328fc67ece3f51b93c5f71838b2348547bac01  velo-0.8.4/velogb10/gb10_inference" | sha256sum -c -
)
```

Keep each version in its own directory so you can switch back to an earlier binary while preserving the matching model copy. The operator used a vLLM-compatible `config.json` and regenerated some model files. The transformations are unavailable. Preserve the original download for comparison and record any local edits separately.

## Start the core

### 1. Load the image service first

On the reference machine, starting the image server after a large LLM allocation sometimes prevented CUDA context creation. Start the image server first. This observation applies to the reported build and memory state.

```bash
runtime/sd/build/bin/sd-server \
  --diffusion-model models/image/qwen-image-2.1-Q8_0.gguf \
  --vae models/image/vae/qwen_image_2.1_vae_bf16.safetensors \
  --llm models/image/Qwen3-VL-8B-Instruct-UD-Q4_K_XL.gguf \
  --diffusion-fa --mmap --cfg-scale 4.0 \
  --listen-ip 127.0.0.1 --listen-port 1234
```

Wait for the weights to load. Check the model list from another terminal. This server uses `/v1/models` for the probe.

```bash
curl -fsS http://127.0.0.1:1234/v1/models
```

### 2. Start one language model

The example binds to loopback, sets six serving lanes and uses a lazy KV cache. The sequence length is a configured ceiling. The [measured prefill runs](BENCHMARKS.md#prompt-processing) used much shorter prompts.

```bash
runtime/velo-0.8.4/velogb10/gb10_inference \
  --server --host 127.0.0.1 --port 10994 --model-dir models/llm \
  --max-batch 6 --max-seq-len 131072 \
  --kv-pool lazy --kv-pool-gb 7 --prefix-ckpt-mem-gb 0 \
  --thinking on --reasoning-effort medium \
  --prefix-cache on --copy-span-lanes on \
  --kv-spill auto --ple-ram ssd --vision-embed-cache-mb 0
```

The example keeps the runtime's default memory watchdog. The operator reported `--mem-watchdog-gb 0` and `--fit-floor-gb 5`. We could not confirm the second option in the tagged source or published executable, so the example omits both overrides. The measured clients suppressed thinking per request.

### 3. Check the output

```bash
curl -fsS http://127.0.0.1:10994/health
python3 example.py
python3 example.py --image
```

[example.py](example.py) asks for a magazine headline about a rooftop garden. With `--image` it sends the same scene to the [image generation API](https://github.com/leejet/stable-diffusion.cpp/blob/bb5af6a8ae0eb55b76586a1b0874e11dfdd701b3/examples/server/api.md) and writes `outputs/cover.png`. Check that the headline fits the scene and the image shows a garden at sunrise without lettering. Move an existing cover before rerunning. The 1024 × 1024 example checks the workflow and uses the server's sampling defaults. It does not recreate the 40-step benchmark.

If the engine advertises a different model identifier, pass `--model` with that identifier. If it requires a bearer token, set `VELO_API_KEY` through your local environment. Only the text request receives this key. The example prints request wall times. It does not measure TTFT or steady decode speed.

### 4. Route Hermes to the local endpoint

Configure [Hermes Agent](https://github.com/NousResearch/hermes-agent) with its OpenAI-compatible provider. Use these as routing values in the configuration supported by your installed Hermes version.

| Setting | Reported value |
| --- | --- |
| API base | `http://127.0.0.1:10994/v1` |
| Model | `Qwen3.8-Flash-Next` |
| Main, fallback, delegation, judge and compression | Same local engine |
| Compression | `enable_thinking: false`, temperature 0.3, threshold 0.7, target 0.4 |
| Stale timeout | 1,800 s to accommodate loading |

Ask Hermes for another headline and check that the local server recorded the request. Routing every role to one engine means a failure there affects every role, including the fallback.


## Add speech recognition

The reference machine ran Qwen3-ASR 1.7B on port 10995. The boot overview places ASR after the LLM, while the ASR notes put it before the LLM. **Image first is the only confirmed dependency.** Test ASR placement separately and record which order succeeds. Keep a CPU build available for a failed GPU allocation.

1. Inspect `python3 models.py asr`. Use `--fetch` to retrieve the Q8_0 text model and **BF16 projector**. The public filenames differ slightly from the local ones in the operator's notes.
2. Use an [Unsloth llama.cpp](https://github.com/unslothai/llama.cpp) revision with Qwen3-ASR multimodal support. The recorded GPU build targeted `121a-real` with CUDA 13.3. The second build used `-DGGML_CUDA=OFF`. The exact source revision is unknown.
3. The following example assumes a compatible GPU build with `llama-server` on your path. Use an isolated media directory. The CPU fallback uses the CPU executable and `-ngl 0`.

```bash
mkdir -p runtime/asr-media
llama-server --host 127.0.0.1 --port 10995 \
  -m models/asr/Qwen3-ASR-1.7B-Q8_0.gguf \
  --mmproj models/asr/mmproj-Qwen3-ASR-1.7B-BF16.gguf \
  -c 4096 -ngl 99 -t 4 --jinja --media-path "$PWD/runtime/asr-media" \
  --sleep-idle-seconds 120
```

The reported wrapper converted OGG/Opus to WAV, read the session's `media_marker` from `GET /props` and sent an object prompt to `POST /completions`. The prompt contained the marker in `prompt_string` and base64 audio in `multimodal_data`. The chat completions endpoint failed on this build. The original wrapper and exact prompt formatting remain unavailable.

For Hermes, the reported provider was `local_command` with `HERMES_LOCAL_STT_COMMAND` pointing to the operator's wrapper. To validate your integration, transcribe a recording you can share, wait more than 120 seconds and repeat. Compare the transcripts, response codes and reload delay. Repeat with the CPU build.

## Add speech synthesis

| Use | Reference path | How to check it |
| --- | --- | --- |
| Live voice | Qwen3-TTS 12Hz 1.7B Base, Q8_0 GGUF and matching projector on a TTS-capable `llama-server`, port 10996 | Confirm 24 kHz mono signed 16-bit little-endian audio and listen to the result |
| Offline narration | Python 3.12 with `qwen-tts`, CUDA-enabled PyTorch, SoX, ONNX Runtime and einops | Use VoiceDesign for a new voice or reuse one Base voice prompt for consistent narration across chunks |
| Chat fallback | Piper with `en_US-lessac-medium.onnx` | Check the selected provider before attributing a timing to Qwen |

The live process starts on demand with `-ngl 99 -c 4096`. The reported `POST /tts` accepts `input`, `speaker_ref_b64`, `speaker_ref_text`, `response_format: "pcm16"` and `stream: true`. The service needs a matching reference recording and verbatim transcript. Use a recording you have permission to use. The exact server build and offline environment are unconfirmed.

Try the sentence “The first tomatoes ripened above the city this morning.” Record generation time and playable audio duration separately. Listen for missing words before comparing the [real-time factor](BENCHMARKS.md#speech-synthesis).

## Schedule H3 video

The operator queued image-to-video jobs with FastVideo and FastH3-QAD-v2 NVFP4. The queue held one render session open and kept the LLM resident. The public checkpoint files alone cannot recreate the composed checkpoint or queue.

| Setting | Recorded value |
| --- | --- |
| Profile | `h3_dit_vsa`, reference-conditioned `ref2va` |
| Output | 832 × 480, 243 frames, about 10 seconds playback |
| Denoising | 8 steps, fixed seed for comparisons. The seed value was unavailable. |
| Memory | `FASTVIDEO_LAYERWISE_RESIDENT_BLOCKS=0`, `FASTVIDEO_CUDA_MEMORY_CAP_GIB` around 22–26 |
| Offload | `pin_cpu_memory=false`, VAE offload on, layerwise DiT offload on |
| Chunk sizes | Gate 2,048 rows, FFN 4,096 rows |

1. Queue a clean original reference image for each segment. The operator ran the longest segment first and avoided conditioning on the previous segment's last frame.
2. Inspect host availability, swap and GPU process allocations with the commands below. The operator used a 1 GB available-memory floor alongside a separate check of resident GPU allocations. The complete admission calculation is unavailable. Crossing that floor alone does not establish that a render will fit.
3. Keep the image and language servers resident. Pause ASR during the render window and defer the job if its working set will not fit. The operator reported allocator problems after roughly two large renders per boot.
4. With a complete checkpoint and job configuration, the reported entry point was `fastvideo generate --config "$JOB_YAML"`. Record the input, seed, profile, actual wall time and output duration. The [queue timings](BENCHMARKS.md#h3-video) give a planning range.
5. After completion or failure, confirm that ASR is back and transcribe a short test clip before accepting new voice jobs. The original queue's automatic failure handling is unverified.

## Check service state and recover

```bash
grep -E 'MemAvailable|SwapTotal|SwapFree' /proc/meminfo
nvidia-smi --query-compute-apps=pid,used_memory --format=csv
journalctl -k -b --no-pager | grep -Ei 'Xid|out of memory|No memory available'
```

| Symptom | Check or action |
| --- | --- |
| Service answers a probe but the example fails | Check the actual model ID, loaded files, service logs and response status. Repeat the smallest failing request. |
| Generation slows down | Check cache state, competing renders, active streams and thermal pacing before changing lane count. |
| Engine exits with code 70 or the kernel logs Xid 31 | Record the fault and allocation state. Pause new work. Check whether the supervisor restored service and run a real request before reopening the queue. |
| GPU context creation fails | Verify image-first startup and available memory. Try the CPU speech build. |
| Repeated large renders stop fitting | Defer further jobs. The operator sometimes needed a planned reboot. Do not assume an automatic restart will recover the GPU. |
| Weights appear missing after restart | Check external mounts and file integrity before starting another download. |

The original machine used a user-level boot service to start its components in order. The standalone LLM unit was under that service's control. The foreground examples above install no background services and make no changes to host policy, swap or boot settings.

For a new test, record your own startup order, active services, timing, errors and manual interventions in a [reproduction report](.github/ISSUE_TEMPLATE/reproduction.md).
