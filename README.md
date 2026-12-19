# One Spark. An AI production studio.

Digital Peak runs agents, image generation, scheduled H3 video and local speech on one NVIDIA DGX Spark. This **reference recipe** documents how the services share memory and what each workload took on the operator's machine.

**[Read the recipe](RECIPE.md)** · **[veloGB10 + FastH3 Omni setup](docs/VELO-H3.md)** · **[Explore the benchmark tables](BENCHMARKS.md)** · [Hermes integration](docs/HERMES-INTEGRATION.md) · [Model manifest](components.json) · [Sources and validation](PROVENANCE.md)

**December 19, 2026 results** · [Four FastH3 Omni renders shared one Spark with Flash-Next](BENCHMARKS.md#fasth3-omni-with-velogb10). Repeat renders took **15m 00s and 17m 16s**. About one in three language requests finished below 10 tokens/s during rendering, compared with one in eighteen outside renders.

**December 18, 2026 setup** · [Run six veloGB10 lanes with Q8 KV cache alongside H3](docs/VELO-H3.md) with the matching Flash-Next pack, pinned FastVideo source, a local AdaLN table builder, a sample image-and-audio job and optional systemd units. The table reduces the estimated transformer payload by 25.28 GB. [See what that estimate covers](docs/VELO-H3.md#what-the-table-saves). The complete public setup still needs a clean-machine test.

## What one Spark delivered

| Workload | Operator-reported result |
| --- | ---: |
| [Prompt processing](BENCHMARKS.md#prompt-processing) · 1,536 and 6,096 tokens | 1,209 and 1,415 tokens/s |
| [Original prose](BENCHMARKS.md#single-stream) · 400 tokens, one stream | **68.7 and 71.0 tokens/s** |
| [Three concurrent streams](BENCHMARKS.md#concurrency) · aggregate including startup wait | 57.4 tokens/s (~1.15× single stream) |
| [Production language requests](BENCHMARKS.md#fasth3-omni-with-velogb10) · median wall rate per request | **81.5 tokens/s** outside renders (693 requests), **31.0** during renders (91) |
| [Warm image](BENCHMARKS.md#image-generation) · Qwen Image 2.1, 40 steps, resolution unrecorded | ~130 s (~2.2 min) |
| [Heavier image run](BENCHMARKS.md#image-generation) · reference-conditioned or larger generation | 394.8 s (~6.6 min) |
| [FastH3 Omni](BENCHMARKS.md#fasth3-omni-with-velogb10) · 480 × 832, 271 requested frames, 8 steps | 32m 11s and 33m 16s on first use, 15m 00s and 17m 16s on repeat |
| [Earlier H3 video, QAD-v2](BENCHMARKS.md#earlier-fasth3-qad-v2) · 832 × 480, 243 frames, ~10 s of playback | ~50 min best case, ~75–80 min overnight |
| [Transcription](BENCHMARKS.md#speech-recognition) · same 25-second clip, warm Qwen3-ASR 1.7B | ~2.2 s on GPU, ~7.2 s on CPU |
| [Live speech synthesis](BENCHMARKS.md#speech-synthesis) · Qwen3-TTS 1.7B GGUF | ~0.4 real-time factor (~2.5× playback speed), 24 kHz mono |

The December 15 text benchmark used Qwen3.8-Flash-Next EXL3 at 3.05 bits per weight on veloGB10 v0.8.4 with thinking enabled at medium effort. Image and transcription services were loaded but idle, no H3 render was running and the GPU was around 43–59 °C. Media timings come from separate runs.

Three prose requests together delivered 57.4 tokens/s versus about 50 tokens/s for one request, including startup wait. There was no six-stream benchmark. See the [corrected conditions and timing definitions](BENCHMARKS.md#test-conditions) or the [original December 15 snapshot](https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack/blob/877a1034422d49038613519da3fb589b79f30872/BENCHMARKS.md).

## How the services fit together

The services share **121.6 GiB of unified memory** on the reference machine. Hermes v0.21.7 routes chat, jobs, delegation, judging and compression to **one model with six serving lanes**. The 131,072-token maximum is a configuration setting. The longest measured prefill was 6,096 tokens.

| Capability | Operating behavior | What the repository includes |
| --- | --- | --- |
| Language | Flash-Next on port 10994, six serving lanes and a shared lazy Q8 KV pool. | [Launcher](scripts/velo-run.sh) and [settings](docs/VELO-H3.md#velogb10-memory-and-routing-settings). |
| Agents | Main chat inherits medium reasoning. Scheduled jobs, delegation and compression turn thinking off. | [Routing](configs/hermes/config.yaml.example), [environment template](configs/hermes/.env.example), [gateway unit](systemd/hermes-gateway.service) and [synthetic job](examples/hermes-scheduled-job.md). |
| Images | Qwen Image 2.1 loads first and stays resident. | [Build and launch settings](RECIPE.md#image-build), [user unit](systemd/dgx-image.service.example) and [text and image client](example.py). The exact production build is unknown. |
| Speech recognition | The operator started ASR manually. The GPU model unloads after 120 s idle and ASR pauses for video. | [GPU and CPU launchers, wrapper and client](docs/HERMES-INTEGRATION.md#qwen3-asr-connector). The example's automatic startup is new and has not been deployed in production. |
| Speech synthesis | Piper is the Hermes default. Qwen3-TTS runs on demand for selected workflows. | [Live voice and offline narration notes](RECIPE.md#add-speech-synthesis). Only the live Qwen path has measured synthesis times. |
| Scheduled H3 video | FastH3 Omni NVFP4 runs one persistent Ref2VA worker alongside the language and image services. | [Setup](docs/VELO-H3.md), [job YAML](configs/h3/ref2va.yaml), [table builder](scripts/build-adaln.py) and [queue](scripts/h3-queue.py). |

## Operating the shared machine

The recorded startup order is image server → language engine → FastH3 and its queue. The gateway starts independently. The production boot sequence excludes ASR.

- **Scheduling.** Hermes has 77 defined jobs and a design target of 200. Its limit of ten delegated conversations is separate from the six engine lanes. These settings do not measure successful completions.
- **Video.** Roughly three large renders per week is a scheduling choice. Earlier overnight configurations used 30–40 GB of swap with about 20 MB/s of streaming I/O.
- **Voice.** The Meet workflow uses external Google Meet transport and captions alongside local inference. Piper and offline narration were not timed separately.

### Memory and disk I/O

The December 15 production snapshot showed **6.0 GiB of available memory** and **41.8 GiB of swap in use** after rendering. Over about 82 hours since boot, including two renders, the internal NVMe recorded **93.3 GB of reads** and **114.5 GB of writes**.

During [one December 19 Omni render](BENCHMARKS.md#memory-during-an-omni-render), Linux reported **12.1 GiB available** while memory stalls occupied **42% of a 15-second sample**. Check memory pressure alongside available RAM when scheduling interactive work.

The operator identified shared memory headroom as the main steady-state constraint. The [memory and I/O tables](BENCHMARKS.md#memory-and-disk-io) break down each service's footprint, physical disk traffic, logical swap activity and earlier render peaks.

## Try it

With Python 3.11 or newer, preview the files and space required for the shared profile. These commands work offline and download nothing.

```bash
python3 models.py image
python3 models.py llm-velo
python3 models.py h3-omni
```

If you already run compatible services on local ports 10994 and 1234, try the rooftop garden example.

```bash
python3 example.py --image
```

It prints a headline and saves a cover to `outputs/cover.png`. Omit `--image` for text alone. See the [setup and checks](RECIPE.md) for the runtime, model selection, service probes and optional speech and video paths.

## Scope and credits

The text and image client was checked against simulated services. The [Hermes evidence summary](PROVENANCE.md#hermes-v2-evidence) describes separate checks on the operator's machine. Model weights, private jobs, credentials, voice recordings and the meeting adapter are excluded.

Digital Peak documented the service coordination, configuration and performance measurements. The [source notes](PROVENANCE.md) credit the model, runtime and framework authors and link to their terms. To share results or report a failure, [open a reproduction report](https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack/issues/new?template=reproduction.md).
