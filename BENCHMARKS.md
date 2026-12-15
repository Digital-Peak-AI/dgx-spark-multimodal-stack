# DGX Spark benchmarks

[Overview](README.md) · [Operating recipe](RECIPE.md) · [Sources and validation](PROVENANCE.md)

Digital Peak recorded these results on **one NVIDIA DGX Spark (GB10)**. The December 15, 2026 performance ledger combines a live text benchmark with production logs and queue timings. The measurements describe different runs. The original prompts, per-request traces, sample counts and failure counts were unavailable for independent analysis.

## Test conditions

| Setting | Live text benchmark |
| --- | --- |
| Time | December 15, 2026, around 20:33 CST, as recorded |
| Model | Qwen3.8-Flash-Next, EXL3 at 3.05 bits per weight |
| Engine | veloGB10 v0.8.4, `--max-batch 6`, maximum sequence length 131,072 tokens |
| Requests | `enable_thinking: false`, temperatures 0 and 0.8 across the tests |
| Other services | Image server and speech recognition loaded but idle, no H3 render |
| GPU | About 43 °C during the test. The operator observed slower runs during sustained heat around 85 °C and during renders. |

## Text generation

### Prompt processing

Prefill processes the input before generation begins. The server can skip work when a prompt starts with an already cached prefix.

| Input | Prefill time | Processing rate |
| --- | ---: | ---: |
| 1,536 tokens, cold cache | 1.27 s | 1,209 tokens/s |
| 6,096 tokens | 4.31 s | 1,415 tokens/s |

### Single stream

For interactive writing, use the two **400-token prose runs** as the reference. Repetitive sequences make speculative tokens easier to accept, which explains why counting gives a much higher rate.

| Workload | Tokens/s | Timing window |
| --- | ---: | --- |
| Original prose, 400 output tokens | **68.7 and 71.0** | Steady generation, two reported values |
| About 6,100 input tokens → 112 output tokens | 56.2 | Steady generation |
| Agent requests in production logs | 62.5–63.7 | Wall time including prompt processing |
| Repetitive counting | 179–183 | Generation with full speculative acceptance, a synthetic ceiling |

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

The resident `sd-server` used Qwen Image 2.1 with a Q8 diffusion transformer. Production sizes included 1328 × 1328 for square images and about 1664 × 936 before upscaling to 1080p. The log summary does not specify a resolution for every timed run.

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

The queue ran MiniMax H3 through FastVideo with FastH3-QAD-v2 NVFP4. For this workload the LLM and image services stayed resident and ASR paused.

| Production queue profile | Output | Wall time per clip |
| --- | --- | ---: |
| Best case | 832 × 480, 243 frames, 8 steps | ~50 min |
| Overnight settings | 832 × 480, 243 frames, 8 steps | ~75–80 min |

**Playback lasts about 10 seconds.** The operator budgeted roughly two large renders per boot after seeing allocator problems. See [video scheduling](RECIPE.md#schedule-h3-video) for the operating limits.

| December 5 production log | Observation |
| --- | ---: |
| Checkpoint load, four shards | 14 s |
| Cached load, six more shards | 0.1 s |
| Conditioning | 15.0 s |
| Latent preparation | 14.0 s |
| Denoising configuration | 8 steps, 8 fused PDD blocks over 32 intervals, VSA-H3 sparse attention |

The December 5 log covers selected stages only. Full wall times come from the production queue.

## Speech recognition

| Qwen3-ASR 1.7B path | Observed time |
| --- | ---: |
| GPU, `-ngl 99` | ~2.2 s per chunk, ~0.2× audio duration |
| CPU fallback | ~7.2 s per chunk |
| Reload after 120 s idle unload | ~3 s |
| Hermes voice note, OGG → WAV → transcript | ~1.7 s end to end |

The ledger omits the chunk lengths. The voice note was a separate test, so a direct comparison with the chunk timings would be misleading.

## Speech synthesis

| Qwen3-TTS 1.7B GGUF via `llama-server` | Observed result |
| --- | --- |
| Real-time factor (synthesis time ÷ audio duration) | ~0.4, or ~2.5 seconds of audio per second of synthesis |
| Streaming output | 24 kHz, mono, signed 16-bit little-endian PCM |
| Cold model load | ~3.1 s |
| Live voice loop | ~10 s for the LLM turn plus ~2–4 s of synthesis per utterance |

These figures apply to the live GGUF path. The ledger supplies no separate timings for the offline Python synthesizer or Piper.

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
