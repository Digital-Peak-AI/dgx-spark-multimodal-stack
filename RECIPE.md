# Running a multimodal stack on one DGX Spark

[Overview](README.md) · [Benchmarks](BENCHMARKS.md) · [Hermes integration](docs/HERMES-INTEGRATION.md) · [Components](components.json) · [Sources and validation](PROVENANCE.md)

The core consists of a resident image server, a single language model and Hermes. Start with the two servers and a direct request to each. Add speech or schedule video only after you have a working baseline.

For the current [veloGB10 and FastH3 Omni setup](docs/VELO-H3.md), use the `llm-velo` and `h3-omni` groups. The Bash examples below cover the core services and optional speech paths. Review the [verification scope](PROVENANCE.md#december-18-2026-shared-profile) before building on a new machine.

## Check the host

| Item | Digital Peak's December 15, 2026 configuration |
| --- | --- |
| System | NVIDIA DGX Spark, GB10 Grace Blackwell, 20 CPU cores, aarch64 |
| Memory | 121.6 GiB unified LPDDR5x reported by `MemTotal` |
| OS | Ubuntu 24.04.4 LTS, kernel `6.17.0-1021-nvidia`, 4 KiB pages |
| GPU software | NVIDIA open driver 610.43.02, CUDA toolkit 13.3, architecture `sm_121` |
| Storage | 916 GB NVMe and an external SSD for additional models |
| Swap | 100 GiB file on the internal NVMe, zswap enabled |

CPU and GPU allocations share one pool. Check host availability and GPU allocations separately. Adding CUDA free memory to `MemAvailable` double counts capacity. Swap is a separate storage-backed resource. The recorded storage and swap sizes describe this installation.

The [December 15 snapshot](BENCHMARKS.md#unified-memory-snapshot) showed 6.0 GiB available with 41.8 GiB of swap in use. At that level the operator ruled out clearing swap with `swapoff`. The available-memory reading alone cannot establish whether another model will fit.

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
| `llm-velo` | Flash-Next 3.05 bpw EXL3 with the matching serving config and index | 86.07 GB |
| `h3-omni` | FastH3 Omni NVFP4 QAD Ref2VA with fast decoder | 67.52 GB |
| `llm` | Earlier Qwen3.8-Flash-Next EXL3, `3.05bpw_h5_ng5` | 85.14 GB |
| `asr` | Qwen3-ASR 1.7B Q8_0 and BF16 projector | 2.81 GB |
| `tts` | Qwen3-TTS 12Hz 1.7B Base Q8_0 and Q8_0 projector | 2.29 GB |
| `h3` | Earlier FastH3-QAD-v2 checkpoint files | 63.25 GB |

The image and `llm-velo` downloads total about **99.54 GB** on disk. Add `h3-omni` for a total of about **167 GB**. The older `llm` and `h3` groups remain available separately. Preview the core groups before downloading.

```bash
python3 models.py image
python3 models.py llm-velo
```

```bash
python3 models.py image --fetch
python3 models.py llm-velo --fetch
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

Keep each runtime and its matching model copy together. The public `llm-velo` group includes the same `config.json` and regenerated `model.safetensors.index.json` as the reference installation. The launcher checks both hashes and the executable before serving.

## Start the core

Start the image server first, followed by the language engine and one FastH3 queue. The Hermes gateway runs independently. The [optional systemd units](docs/VELO-H3.md#6-optional-user-services) implement this order. Start ASR separately if needed.

| Service | Usual state | During an H3 render |
| --- | --- | --- |
| Image, port 1234 | Loads first and stays resident | Remains loaded |
| Language engine, port 10994 | Resident, six serving lanes | Remains loaded |
| FastH3 Omni, local queue | Starts after the LLM. Leave the alternative HTTP server on port 8790 off. | Renders one clip at a time |
| Qwen3-ASR, port 10995 | Manually started on the observed boot. GPU model unloads after 120 s idle. | Coordinate ASR separately. The example queue does not control it. |
| Speech synthesis | Hermes uses Piper. Separate Qwen3-TTS on port 10996 starts on demand. | No concurrent speech-generation measurement is available. |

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
bash scripts/velo-run.sh
```

The [launcher](scripts/velo-run.sh) passes `--fit-floor-gb 5` and keeps a 5 GB host watchdog. The [settings guide](docs/VELO-H3.md#velogb10-memory-and-routing-settings) explains the observed watchdog override, KV spill, SSD-backed embeddings and dense weight residency. The [corrected language benchmark](BENCHMARKS.md#test-conditions) used medium reasoning. The headline client below sends `enable_thinking: false` for its own request.

### 3. Check the output

```bash
curl -fsS http://127.0.0.1:10994/health
python3 example.py
python3 example.py --image
```

[example.py](example.py) asks for a magazine headline about a rooftop garden. With `--image` it sends the same scene to the [image generation API](https://github.com/leejet/stable-diffusion.cpp/blob/bb5af6a8ae0eb55b76586a1b0874e11dfdd701b3/examples/server/api.md) and writes `outputs/cover.png`. Check that the headline fits the scene and the image shows a garden at sunrise without lettering. Move an existing cover before rerunning. The 1024 × 1024 example checks the workflow and uses the server's sampling defaults. It does not recreate the 40-step benchmark.

If the engine advertises a different model identifier, pass `--model` with that identifier. If it requires a bearer token, set `VELO_API_KEY` through your local environment. Only the text request receives this key. The example prints request wall times. It does not measure TTFT or steady decode speed.

### 4. Route Hermes to the local endpoint

The [integration guide](docs/HERMES-INTEGRATION.md) describes Hermes v0.21.7 at `71d34bad1045610252eda02ee79549436896e784`. Its gateway used installer-managed, free-threaded CPython 3.14.7. The [routing example](configs/hermes/config.yaml.example), [environment template](configs/hermes/.env.example) and [gateway reference unit](systemd/hermes-gateway.service) contain placeholders for local settings.

| Setting | Reported value |
| --- | --- |
| API base | `http://127.0.0.1:10994/v1` |
| Model | `Qwen3.8-Flash-Next` |
| Main chat | Inherits the engine default of thinking on at medium effort |
| Fallback and judge | Same local engine |
| Delegation | `reasoning_effort: 0`, up to ten child conversations sharing the engine's six lanes |
| Scheduled jobs | `reasoning_effort: none` set at creation, as shown in the [synthetic example](examples/hermes-scheduled-job.md) |
| Compression | `enable_thinking: false`, `reasoning_effort: none`, temperature 0.3, threshold 0.7, target 0.4 |
| Stale timeout | 1,800 s to accommodate loading |

All of these routes depend on the same endpoint. The scheduler recorded 77 job definitions. Its design target of 200 jobs gives no measure of simultaneous requests or successful completions.


## Add speech recognition

The operator started Qwen3-ASR 1.7B manually on port 10995. The production speech wrapper expects an existing server. The [public wrapper](scripts/asr-hermes-stt.sh) adds a readiness check and lock-guarded startup with GPU and CPU paths. That behavior has not been deployed in production or validated on a clean machine.

1. Inspect `python3 models.py asr`. Use `--fetch` to retrieve the Q8_0 text model and **BF16 projector**. The public filenames differ slightly from the local ones in the operator's notes.
2. The operator used [Unsloth llama.cpp](https://github.com/unslothai/llama.cpp) at `977c48a25ea5b0db649c018479fa5709a7863108` with built-in Qwen3-ASR support. No manual ASR patch was required. The [GPU launcher](scripts/asr-run.sh) documents the CUDA 13.3 build targeting `121a-real`. The [CPU launcher](scripts/asr-cpu-run.sh) uses a separate `-DGGML_CUDA=OFF` build.
3. The following example assumes a compatible GPU build with `llama-server` on your path. Use an isolated media directory. The CPU fallback uses the CPU executable and `-ngl 0`.

```bash
mkdir -p runtime/asr-media
llama-server --host 127.0.0.1 --port 10995 \
  -m models/asr/Qwen3-ASR-1.7B-Q8_0.gguf \
  --mmproj models/asr/mmproj-Qwen3-ASR-1.7B-BF16.gguf \
  -c 4096 -ngl 99 -t 4 --jinja --media-path "$PWD/runtime/asr-media" \
  --sleep-idle-seconds 120
```

The launchers and the foreground command above are alternative ways to supply the same local server. The [connector guide](docs/HERMES-INTEGRATION.md#file-placement-and-environment) maps `HERMES_LOCAL_STT_COMMAND` and `ASR_HOME` to the scripts and points `ASR_MODEL` and `ASR_MMPROJ` at the downloaded files.

The wrapper converts audio to 16 kHz mono WAV. The [Python client](scripts/asr-transcribe.py) reads a per-start `media_marker` from `GET /props` and sends an object prompt to `POST /completions`. The prompt contains the marker in `prompt_string` and base64 audio in `multimodal_data`. On the reported build the chat endpoint could return plausible text without processing the audio.

## Add speech synthesis

| Use | Reference path | Output or timing scope |
| --- | --- | --- |
| Live voice | Qwen3-TTS 12Hz 1.7B Base, Q8_0 GGUF and matching projector on a TTS-capable `llama-server`, port 10996 | Streaming 24 kHz mono signed 16-bit little-endian audio |
| Offline narration | Python 3.12 with `qwen-tts`, CUDA-enabled PyTorch, SoX, ONNX Runtime and einops | Use VoiceDesign for a new voice or reuse one Base voice prompt for consistent narration across chunks |
| Hermes default | Piper on CPU with `en_US-lessac-medium.onnx` | Piper has no separate timing in this ledger. |

The Qwen live process starts on demand with `-ngl 99 -c 4096`. The original direct synthesis notes describe `POST /tts` with `input`, `speaker_ref_b64`, `speaker_ref_text`, `response_format: "pcm16"` and `stream: true`. The Meet adapter separately uses `HERMES_MEET_TTS_URL` on port 10996 with `/v1/audio/speech`. Google Meet provides transport and captions. The custom meeting adapter, voice samples and exact server build are outside this package.

For the reference-conditioned path, use a recording you have permission to use and a matching verbatim transcript. An example narration line is “The first tomatoes ripened above the city this morning.” The reported [real-time factor](BENCHMARKS.md#speech-synthesis) applies only to live Qwen synthesis.

## Schedule H3 video

Use the [current FastH3 Omni guide](docs/VELO-H3.md) for the pinned checkpoint, FastVideo setup, queue worker, one AdaLN table, [sample YAML](configs/h3/ref2va.yaml) and boot order. Keep the language and image services resident. Coordinate ASR separately. Check [language request speeds during four Omni renders](BENCHMARKS.md#fasth3-omni-with-velogb10) when choosing a video window.

### Earlier FastH3-QAD-v2 runs

The [QAD-v2 queue timings](BENCHMARKS.md#earlier-fasth3-qad-v2) used the following earlier configuration. Digital Peak budgets **roughly three large renders per week**. This schedule provides no upper bound on hardware capacity. Some overnight configurations used about 30–40 GB of swap with roughly 20 MB/s of streaming I/O and no reported thrashing. The [December 4 and 7 render records](BENCHMARKS.md#model-loads-and-render-peaks) show how peak memory pressure varied across runs.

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
3. Keep the image and language servers resident. Pause ASR during the render window and defer the job if its working set will not fit. The example ASR wrapper is unaware of the video queue and could start ASR if a voice request arrives.
4. The earlier single-job entry point was `fastvideo generate --config "$JOB_YAML"`. Use the [persistent worker](docs/VELO-H3.md#5-submit-a-reference-video) with Omni. Record the input, seed, profile, actual wall time and playback duration.

## Check service state

The [read-only counter commands](BENCHMARKS.md#read-only-reference-commands) cover GPU allocations, host memory, swap, zswap and physical disk I/O. Use device counters for storage totals. Per-process reads can count shared data multiple times.

```bash
grep -E 'MemAvailable|SwapTotal|SwapFree' /proc/meminfo
nvidia-smi --query-compute-apps=pid,used_memory --format=csv
cat /proc/pressure/memory
```

| Symptom | Check or action |
| --- | --- |
| Service answers a probe but the example fails | Check the actual model ID, loaded files, service logs and response status. Repeat the smallest failing request. |
| Generation slows down | Check cache state, competing renders, active streams and thermal pacing before changing lane count. |
| GPU context creation fails | Check image-first startup and available memory. The CPU speech build avoids allocating a new CUDA context. |
| Weights appear missing after restart | Check external mounts and file integrity before starting another download. |

The foreground commands leave boot settings, swap and host policy unchanged. The [example user units](docs/VELO-H3.md#6-optional-user-services) add ordered startup and health checks.

A [reproduction report](.github/ISSUE_TEMPLATE/reproduction.md) can capture the startup order, active services, timing, errors and manual interventions for an observed issue.
