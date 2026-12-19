# DGX Spark benchmarks

[Overview](README.md) · [Omni and Flash-Next together](#fasth3-omni-with-velogb10) · [Memory and disk I/O](#memory-and-disk-io) · [Operating recipe](RECIPE.md) · [Sources and validation](PROVENANCE.md)

Digital Peak recorded these results on **one NVIDIA DGX Spark (GB10)**. The [December 19, 2026 measurements](#fasth3-omni-with-velogb10) pair four completed FastH3 Omni renders with 784 language requests. The December 15 ledger combines a separate live text benchmark with production logs and queue timings. Its original prompts, per-request traces, sample counts and failure counts were unavailable for independent analysis.

**December 16 correction.** The operator clarified the language test's reasoning setting and temperature range, identified the ASR clip and updated the H3 scheduling notes. The [original December 15 ledger](https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack/blob/877a1034422d49038613519da3fb589b79f30872/BENCHMARKS.md) preserves the earlier account. The correction used existing runs.

## Test conditions

| Setting | Live text benchmark |
| --- | --- |
| Time | December 15, 2026, around 20:33 CST, as recorded |
| Model | Qwen3.8-Flash-Next, EXL3 at 3.05 bits per weight |
| Engine | veloGB10 v0.8.4, `--max-batch 6`, maximum sequence length 131,072 tokens |
| Requests | Thinking enabled at medium effort per request. Sampling temperatures of 0 and 0.8 across the tests. |
| Other services | Image server and speech recognition loaded but idle, no H3 render |
| GPU | About 43–59 °C. The operator observed slower runs during sustained heat around 85 °C and during renders. |

The [Hermes routing table](docs/HERMES-INTEGRATION.md#model-routing) describes which everyday requests disable thinking. The headline example also disables it. Neither describes the settings for this language benchmark.

## Text generation

### Prompt processing

Prefill processes the input before generation begins. The server can skip work when a prompt starts with an already cached prefix.

| Input | Prefill time | Processing rate |
| --- | ---: | ---: |
| 1,536 tokens, cold cache | 1.27 s | 1,209 tokens/s |
| 6,096 tokens | 4.31 s | 1,415 tokens/s |

### Single stream

For interactive writing, use the two **400-token prose runs** as the reference. The historical ledger also records a repetitive counting exercise. Its speculative acceptance rate makes it unsuitable for estimating writing speed.

| Workload | Tokens/s | Timing window |
| --- | ---: | --- |
| Original prose, 400 output tokens | **68.7 and 71.0** | Steady generation, two reported values |
| About 6,100 input tokens → 112 output tokens | 56.2 | Steady generation |
| Agent requests in production logs | 62.5–63.7 | Wall time including prompt processing |

The production request rates include prompt processing. They provide no count of accepted outputs, retries or completed business workflows.

### Time to first token

Time to first token (TTFT) includes the wait before the first generated token reaches the client. Cache state, prompt length and other active requests all affect it.

| Request | TTFT |
| --- | ---: |
| Warm prefix cache | 0.03 s |
| Cold prompt, about 2,000 tokens | 0.86–2.2 s |
| Prompt of about 6,000 tokens | ~4.8 s |
| Three concurrent streams | ~5.5 s each |

### Concurrency

| Active prose streams | Steady decode per stream | Aggregate end-to-end rate | Relative throughput |
| ---: | ---: | ---: | ---: |
| 1 | 68.7 and 71.0 tokens/s | ~50 tokens/s | 1× |
| 3 | 32.5–36.9 tokens/s | 57.4 tokens/s | ~1.15× |

The ledger reports 57.4 tokens/s across the full three-request run. Each stream's steady rate covers only its active decode window. **Do not add those rates.** The like-for-like comparison is 57.4 ÷ ~50, including the wait for the first token. Six configured lanes let several requests share one engine. The ledger provides no six-stream measurement.

### Planning estimates

These are the operator's estimates based on observed rates. The live prefill tests reached 6,096 tokens.

| Scenario | Estimated wall time |
| --- | ---: |
| Cold fill of a 128k-token context, extrapolated | ~1.5–1.8 min |
| Summary, 6k input and 500 output tokens | ~11–12 s |
| Hermes turn, 30k warm context and 600 output tokens | ~10–11 s |

## Image generation

The resident `sd-server` used Qwen Image 2.1 with a Q8 diffusion transformer. Production sizes included 1328 × 1328 for square images and about 1664 × 936 before upscaling to 1080p. The resolution of the timed 40-step run is unknown.

| Warm image stage | Elapsed |
| --- | ---: |
| Qwen3-VL-8B text encoding | 2.3 s |
| Sampling, 40 steps | 125.9 s (~3.1 s/step) |
| VAE decode | 2.35 s |
| **Reported warm total** | **~130 s (~2.2 min)** |

| Separate observation | Elapsed |
| --- | ---: |
| First sampling step with a cold allocator | 15.7 s |
| Heavier reference-conditioned or larger generation | 394.8 s (~6.6 min) |
| Tensor load with memory-mapped files already cached | 1.8–6.6 s |

Sampling accounted for nearly all of the warm image time. The separate cold-start and reference-image measurements should be kept out of that total.

## H3 video

### FastH3 Omni with veloGB10

On December 19, 2026, the first render on each worker took **32–33 minutes**. Two repeat renders took **15m 00s and 17m 16s**. Flash-Next completed requests during all four runs, with substantial variation in response speed.

All four production jobs ran FastH3 Omni NVFP4 with Ref2VA, a precomputed AdaLN table and heads-first attention enabled. Each requested **480 × 832, 271 frames at 24 fps, eight steps and guidance 1.0**. Two inspected MP4s contained 277 frames each, or **11.54 seconds** at 24 fps. The [public example](configs/h3/ref2va.yaml) requests 239 frames. See the [profile differences](docs/VELO-H3.md#how-h3-shares-the-machine) before comparing runs.

| Render | Worker state | Render time | LLM requests completed | Median tokens/s per request | Below 10 tokens/s |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | First transformer load | 32m 11s | 44 | 45.35 | 9 |
| 2 | Same worker, repeat | 15m 00s | 11 | 34.2 | 4 |
| 3 | Same worker, repeat | 17m 16s | 19 | 7.0 | 11 |
| 4 | First transformer load on another worker | 33m 16s | 17 | 31.6 | 6 |

Times cover the worker's completed run, excluding queue wait. Repeat jobs reused the transformer and reloaded the text encoder. Inputs and concurrent work varied. Four production runs cannot isolate the effect of AdaLN, heads-first attention or worker reuse.

**Language performance.** Qwen3.8-Flash-Next EXL3 at 3.05 bits per weight ran on veloGB10 v0.8.4 with six configured lanes, a 131,072-token ceiling, a shared 7 GB lazy Q8 KV pool and automatic SSD spill. The engine logged each request's output tokens per second over its wall time, including prompt processing. These rates differ from [steady prose decode](#single-stream) and [aggregate throughput](#concurrency).

| When the request finished | Requests | Output tokens | Median tokens/s | 10th percentile | Below 10 tokens/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Outside renders | 693 | 269,002 | **81.5** | 32.3 | 38 (5.5%) |
| During the four renders | 91 | 21,697 | **31.0** | 1.0 | 30 (33.0%) |

The difference persisted for tool calls with 100–499 output tokens. Median speed was **89.5 tokens/s** outside renders (447 requests) and **39.6** during renders (49). Prompt length, cache reuse and concurrency still varied. For latency-sensitive jobs, schedule video away from busy language periods. See [how requests were counted](PROVENANCE.md#december-19-2026-production-measurements) and [memory during render 3](#memory-during-an-omni-render).

### Earlier FastH3 QAD-v2

The earlier queue ran MiniMax H3 through FastVideo with FastH3-QAD-v2 NVFP4. For this workload the LLM and image services stayed resident and ASR paused. The checkpoint, frame count and orientation differ from the Omni runs above.

| Production queue profile | Output | Wall time per clip |
| --- | --- | ---: |
| Best case | 832 × 480, 243 frames, 8 steps | ~50 min |
| Overnight settings | 832 × 480, 243 frames, 8 steps | ~75–80 min |

**Playback lasts about 10 seconds.** Digital Peak currently schedules **roughly three large renders per week**. Maximum render capacity was not measured.

Some overnight configurations used about 30–40 GB of swap with roughly 20 MB/s of streaming I/O. The operator observed no thrashing in those runs. See [video scheduling](RECIPE.md#schedule-h3-video) for the service states and [historical render peaks](#model-loads-and-render-peaks) for observations from other dates.

| December 5 production log | Observation |
| --- | ---: |
| Checkpoint load, four shards | 14 s |
| Cached load, six more shards | 0.1 s |
| Conditioning | 15.0 s |
| Latent preparation | 14.0 s |
| Denoising configuration | 8 steps, 8 fused PDD blocks over 32 intervals, VSA-H3 sparse attention |

The December 5 log covers selected stages only. Full wall times come from the production queue.

## Speech recognition

The December 5 comparison used **the same 25-second recording** on warm GPU and CPU servers. Both used Qwen3-ASR 1.7B Q8_0 text weights and a BF16 projector. See [server and model provenance](docs/HERMES-INTEGRATION.md#server-and-models).

| Date in 2026 | Path and state | Elapsed time |
| --- | --- | ---: |
| Dec 5 | Warm GPU, `-ngl 99 -t 4`, 25 s clip | ~2.2 s |
| Dec 5 | Warm CPU fallback, `-ngl 0 -t 10`, same 25 s clip | ~7.2 s |
| Dec 5 | CPU first request after 300 s idle unload | ~30 s |
| Oct 31 | GPU reload after 120 s idle unload, observed through Hermes speech recognition | ~3 s |
| Date unavailable | Separate Hermes voice note, OGG → WAV → transcript | ~1.7 s |

The voice note's duration is unknown. Its timing is independent of the warm clip comparison and the later connector check with synthetic audio. None of these figures measures a complete voice interaction or establishes word accuracy.

## Speech synthesis

| Qwen3-TTS 1.7B GGUF via `llama-server` | Observed result |
| --- | --- |
| Real-time factor (synthesis time ÷ audio duration) | ~0.4, or ~2.5 seconds of audio per second of synthesis |
| Streaming output | 24 kHz, mono, signed 16-bit little-endian PCM |
| Cold model load | ~3.1 s |
| Live voice loop | ~10 s for the LLM turn plus ~2–4 s of synthesis per utterance |

The real-time factor applies to the on-demand Qwen GGUF synthesizer. The live loop row covers only the reported LLM and synthesis stages. Google Meet transport and captions are external, and full meeting latency was not measured. **Piper is the default Hermes voice.** Neither Piper nor offline Python narration was timed separately.

## Memory and disk I/O

On **December 15, 2026**, after about **3 days 10 hours of uptime**, the production Spark had **6.0 GiB available** in its 121.6 GiB shared memory pool. The operator identified limited memory headroom as the main constraint in steady operation. Average NVMe traffic was low over the full interval, which included bursts of activity during startup and video rendering.

The tables separate a point-in-time memory snapshot, device totals since boot, a short idle sample and earlier render peaks. These observations describe one installation. They do not establish minimum hardware requirements or simultaneous peak performance. The tables retain the ledger's `G` notation where it did not specify GB or GiB.

### Unified memory snapshot

The GB10 CPU and GPU share DRAM. **Do not add these rows to estimate free memory.** GPU process allocations, host proportional set size (PSS), resident set size (RSS), `MemAvailable` and CUDA free memory can overlap. A process with a small host RSS can still hold a large GPU allocation.

| Service or counter | Observed value | What it covers |
| --- | ---: | --- |
| Host `MemTotal` | **121.6 GiB** | Shared CPU and GPU memory |
| Qwen3.8-Flash-Next via veloGB10, port 10994 | **76.0 G** GPU-side | EXL3 3.05 bpw weights, KV pool and buffers |
| H3 queue daemon (`tk-rq`) | **6.3 G** GPU-side | Host PSS was 16.8 G. The two views overlap. |
| Idle image server (`sd-server`), port 1234 | **1.7 G** GPU-side | Resident CUDA context. The page cache may supply model weights. |
| Sleeping Qwen3-ASR, port 10995 | **0.2 G** GPU-side | After the 120 s idle unload |
| Driver and context accounting gap | ~7–8 G | Estimated difference when reconciling GPU process allocations with reported CUDA free memory |
| Host `MemAvailable` | **6.0 GiB** | Estimated host headroom at capture time |
| Host `Cached` | 5.7 GiB | Page cache at capture time |
| Swap used | **41.8 GiB of 100 GiB** | Post-render occupancy. The usual lower baseline was about 11 G. |

The 6.0 GiB reading alone cannot establish that another large GPU allocation will fit. With 41.8 GiB swapped out and so little available memory, the operator explicitly ruled out using `swapoff` to clear swap.

### Physical disk I/O

The device counters cover **about 82 hours since boot**, including two video renders.

| Device | Physical reads | Physical writes |
| --- | ---: | ---: |
| Internal NVMe `nvme0n1` (root filesystem and `/swap.img`) | **93.3 GB** | **114.5 GB** |
| External T7 USB drive | 1.5 GB | ~0 GB |

The NVMe averaged **1.1 GB/hour read** and **1.4 GB/hour written** over that interval. A separate **12-second idle sample** showed about 0–128 KB/s of swap-in and swap-out activity in `vmstat`, negligible changes in block-device counters and about 99% idle CPU. Neither window measures peak render bandwidth.

### Logical swap traffic

The host used a **100 GiB swap file with zswap enabled**. Swap occupancy describes how much space was in use at one instant. The following figures accumulate page traffic over time.

| Counter or event | Cumulative logical volume |
| --- | ---: |
| Pages swapped out (`pswpout`) | ~942.6 G |
| Pages swapped in (`pswpin`) | ~889.6 G |
| Page data compressed through zswap | ~115 G |
| Page data read back from zswap | ~57.6 G |

The 115 G figure spans many compression events. It does not represent RAM held at once. Logical page traffic cannot establish physical SSD writes or wear. Summing `/proc/<pid>/io` reads can also count shared memory-mapped files and readahead more than once. Use the [device totals](#physical-disk-io) for physical I/O.

### Model loads and render peaks

| Workload or event | Separate field observation |
| --- | --- |
| Cold stack start | About 90 G of model weights read in a concentrated burst, including about 80 G for Flash-Next |
| ASR wake | About 2.8 G reloaded in 2.2–3 s, largely from page cache. The [warm transcription timings](#speech-recognition) measure a different operation. |
| FastH3 alongside resident Flash-Next | About 30 G of offloaded weights reread per forward pass, with eight passes in the recorded clip. This describes model streaming. Physical NVMe reads were not isolated for this clip. |
| December 4 render | Swap peaked at 32 G and host `MemAvailable` reached zero |
| December 7 overnight render | Swap peaked at 52 G and host `MemAvailable` reached zero |

Both renders predate the 82-hour device-counter window. The [queue policy](RECIPE.md#schedule-h3-video) keeps the language and image services resident while speech recognition pauses.

### Memory during an Omni render

On December 19, the Spark still had **12.1 GiB available** during denoising, even as Linux reported substantial memory stalls. Two short samples from [render 3](#fasth3-omni-with-velogb10) show why available memory alone can be misleading.

| Host measurement | Before the job | During denoising |
| --- | ---: | ---: |
| Sample duration | 12 s | 15 s |
| Available memory at sample end | 15.9 GiB | 12.1 GiB |
| Swap occupied at sample end | 17.0 GiB | 28.9 GiB |
| Time all active tasks stalled on memory (Linux PSI `full`) | <0.01% | **42.1%** |

During text-encoder reload, the host paged out **2.55 GiB in about 11 seconds**. That is logical swap traffic. Physical SSD writes can differ with zswap. The later denoising sample showed 10.64 GiB in swap across 50 equal-sized H3 memory mappings that had occupied 11.10 GiB of RAM before the job. Their sizes match the offloaded transformer blocks. The mapping data alone cannot identify tensor contents.

The lazy KV pool also released pages. Mapped memory fell from **6.60 to 6.13 GB**, rose to **6.90 GB** and fell to **6.27 GB** across successive observations. The engine's KV wait and forced length termination counters stayed at zero.

### H3 worker memory peaks

The systemd journal recorded these peaks across three successive worker lifetimes on December 18–19. The last row covers the worker that processed renders 1–3 above. Each column peaks independently. The worker's memory accounting covers only part of the Spark's shared memory use.

| H3 worker settings | Memory peak | Swap peak |
| --- | ---: | ---: |
| Before precomputing AdaLN | 41.5 GiB | 42.7 GiB |
| Precomputed AdaLN | 28.4 GiB | 17.4 GiB |
| Precomputed AdaLN and heads-first attention | 28.0 GiB | 17.1 GiB |

Workloads differed across these periods. The small difference between the last two rows cannot establish the effect of heads-first attention. The [25.28 GB AdaLN saving](docs/VELO-H3.md#what-the-table-saves) estimates transformer payload only.

### Read-only reference commands

These Linux commands show the counters on a reader's machine. Identify the device that holds the filesystem and swap before interpreting `/proc/diskstats`. Compare readings over a known interval to separate short bursts from totals since boot.

```bash
# GPU allocations and the shared host pool
nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader
grep -E '^(MemTotal|MemAvailable|Cached|SwapTotal|SwapFree):' /proc/meminfo

# Short activity sample
cat /proc/pressure/memory
vmstat 1 12
cat /proc/pressure/memory

# Physical storage counters
cat /proc/diskstats

# Logical swap counters and zswap status
grep -E '^(pswpin|pswpout|zswp)' /proc/vmstat
cat /sys/module/zswap/parameters/enabled
```

The [source notes](PROVENANCE.md#where-the-numbers-come-from) identify the operator's December 15 memory and I/O ledger.

## Historical context

The previous v0.8.2 notes mixed rates in shorthand with no comparable timing window. The December 15 text tables supersede those figures.

| Other configuration | Historical observation | Disposition |
| --- | --- | --- |
| Qwen3.5-9B NVFP4 compressor | ~2,100 tokens/s prefill, ~48 tokens/s decode | Retired. The ASR service now uses its port. |
| Qwen3.8-27B NVFP4 | No rate recorded here | Retired December 9, 2026 |
| DeepSeek-V4.1-Flash GSQ offload | ~26 tokens/s | Evaluated and set aside |

## Compare a new run

Record the model and runtime revisions, cache state, input and output token counts, request temperature, reasoning setting, active streams, other services, GPU temperature and errors. Time from submission to first token and from submission to completion separately. For a concurrent run, divide all completed output tokens by the interval from first submission to last completion. Include retries and failed requests in the report.

For media, keep the exact input, seed, dimensions, step count, audio or clip duration and elapsed wall time together. Record whether the result passed human review. Use the [reproduction report](.github/ISSUE_TEMPLATE/reproduction.md) to share a comparison.
