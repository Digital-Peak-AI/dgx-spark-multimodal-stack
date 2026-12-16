# One Spark. An AI production studio.

Digital Peak runs agents, image generation, scheduled H3 video and local speech on one NVIDIA DGX Spark. This **reference recipe** documents how the services share memory and what each workload took on the operator's machine.

**[Read the recipe](RECIPE.md)** · **[Explore the benchmark tables](BENCHMARKS.md)** · [Hermes integration](docs/HERMES-INTEGRATION.md) · [Model manifest](components.json) · [Sources and validation](PROVENANCE.md)

**December 16, 2026 update** · The repository now includes sanitized Hermes routing and environment templates, a gateway reference unit, a synthetic scheduled job and Qwen3-ASR connector scripts. The full stack has not been validated on a clean machine.

## What one Spark delivered

| Workload | Operator-reported result |
| --- | ---: |
| [Prompt processing](BENCHMARKS.md#prompt-processing) · 1,536 and 6,096 tokens | 1,209 and 1,415 tokens/s |
| [Original prose](BENCHMARKS.md#single-stream) · 400 tokens, one stream | **68.7 and 71.0 tokens/s** |
| [Three concurrent streams](BENCHMARKS.md#concurrency) · aggregate including startup wait | 57.4 tokens/s (~1.15× single stream) |
| [Warm image](BENCHMARKS.md#image-generation) · Qwen Image 2.1, 40 steps, resolution unrecorded | ~130 s (~2.2 min) |
| [Heavier image run](BENCHMARKS.md#image-generation) · reference-conditioned or larger generation | 394.8 s (~6.6 min) |
| [H3 video](BENCHMARKS.md#h3-video) · 832 × 480, 243 frames, ~10 s of playback | ~50 min best case, ~75–80 min overnight |
| [Transcription](BENCHMARKS.md#speech-recognition) · same 25-second clip, warm Qwen3-ASR 1.7B | ~2.2 s on GPU, ~7.2 s on CPU |
| [Live speech synthesis](BENCHMARKS.md#speech-synthesis) · Qwen3-TTS 1.7B GGUF | ~0.4 real-time factor (~2.5× playback speed), 24 kHz mono |

The December 15 text benchmark used Qwen3.8-Flash-Next EXL3 at 3.05 bits per weight on veloGB10 v0.8.4 with thinking enabled at medium effort. Image and transcription services were loaded but idle, no H3 render was running and the GPU was around 43–59 °C. Media timings come from separate runs.

Three prose requests together delivered 57.4 tokens/s versus about 50 tokens/s for one request, including startup wait. There was no six-stream benchmark. See the [corrected conditions and timing definitions](BENCHMARKS.md#test-conditions) or the [original December 15 snapshot](https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack/blob/877a1034422d49038613519da3fb589b79f30872/BENCHMARKS.md).

## How the services fit together

The services share **121.6 GiB of unified memory** on the reference machine. Hermes v0.21.7 routes chat, jobs, delegation, judging and compression to **one model with six serving lanes**. The 131,072-token maximum is a configuration setting. The longest measured prefill was 6,096 tokens.

| Capability | Operating behavior | What the repository includes |
| --- | --- | --- |
| Agents | Main chat inherits medium reasoning. Scheduled jobs, delegation and compression turn thinking off. | [Routing](configs/hermes/config.yaml.example), [environment template](configs/hermes/.env.example), [gateway unit](systemd/hermes-gateway.service) and [synthetic job](examples/hermes-scheduled-job.md). Local model edits and exact production launchers remain unavailable. |
| Images | Qwen Image 2.1 loads first and stays resident. | [Build and launch settings](RECIPE.md#image-build) and a [text and image client](example.py). The exact production build is unknown. |
| Speech recognition | The operator started ASR manually. The GPU model unloads after 120 s idle and ASR pauses for video. | [GPU and CPU launchers, wrapper and client](docs/HERMES-INTEGRATION.md#qwen3-asr-connector). The example's automatic startup is new and has not been deployed in production. |
| Speech synthesis | Piper is the Hermes default. Qwen3-TTS runs on demand for selected workflows. | [Live voice and offline narration notes](RECIPE.md#add-speech-synthesis). Only the live Qwen path has measured synthesis times. |
| Scheduled H3 video | FastVideo runs FastH3-QAD-v2 alongside the resident language and image services. | [Settings and queue timings](RECIPE.md#schedule-h3-video). The composed checkpoint, full job YAML and queue implementation remain unpublished. |

## Operating the shared machine

The recorded startup order is image server → language engine → FastH3 and its queue. The gateway starts independently. The production boot sequence excludes ASR.

- **Scheduling.** Hermes has 77 defined jobs and a design target of 200. Its limit of ten delegated conversations is separate from the six engine lanes. These settings do not measure successful completions.
- **Video.** The operator reports the earlier allocation issue is resolved. Roughly three large renders per week is a scheduling choice. Some overnight configurations used 30–40 GB of swap with about 20 MB/s of streaming I/O.
- **Voice.** The Meet workflow uses external Google Meet transport and captions alongside local inference. Piper and offline narration were not timed separately.

### Memory and disk I/O

The December 15 production snapshot showed **6.0 GiB of available memory** and **41.8 GiB of swap in use** after rendering. Over about 82 hours since boot, including two renders and recovery, the internal NVMe recorded **93.3 GB of reads** and **114.5 GB of writes**.

The operator identified shared memory headroom as the main steady-state constraint. The [memory and I/O tables](BENCHMARKS.md#memory-and-disk-io) break down each service's footprint, physical disk traffic, logical swap activity and earlier render peaks.

## Try it

With Python 3.11 or newer, preview the files and space required for the core models. These commands work offline and download nothing.

```bash
python3 models.py image
python3 models.py llm
```

If you already run compatible services on local ports 10994 and 1234, try the rooftop garden example.

```bash
python3 example.py --image
```

It prints a headline and saves a cover to `outputs/cover.png`. Omit `--image` for text alone. See the [setup and checks](RECIPE.md) for the runtime, model selection, service probes and optional speech and video paths.

## Scope and credits

The text and image client was checked against simulated services. The [Hermes evidence summary](PROVENANCE.md#hermes-v2-evidence) describes separate checks on the operator's machine. Model weights, private jobs, credentials, voice recordings and the meeting adapter are excluded.

Digital Peak documented the service coordination, configuration and performance measurements. The [source notes](PROVENANCE.md) credit the model, runtime and framework authors and link to their terms. To share results or report a failure, [open a reproduction report](https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack/issues/new?template=reproduction.md).
