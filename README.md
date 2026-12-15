# One Spark. An AI production studio.

Digital Peak runs agents, image generation, scheduled H3 video and local speech on one NVIDIA DGX Spark. This repository documents how the services share memory and what each workload took on the operator's machine.

**[Read the recipe](RECIPE.md)** · **[Explore the benchmark tables](BENCHMARKS.md)** · [Check the model manifest](components.json) · [See what was verified](PROVENANCE.md)

## What one Spark delivered

| Workload | Operator-reported result |
| --- | ---: |
| [Prompt processing](BENCHMARKS.md#prompt-processing) · 1,536 and 6,096 tokens | 1,209 and 1,415 tokens/s |
| [Original prose](BENCHMARKS.md#single-stream) · 400 tokens, one stream | **68.7 and 71.0 tokens/s** |
| [Three concurrent streams](BENCHMARKS.md#concurrency) · aggregate including startup wait | 57.4 tokens/s (~1.15× single stream) |
| [Warm image](BENCHMARKS.md#image-generation) · Qwen Image 2.1, 40 steps | ~130 s |
| [H3 video](BENCHMARKS.md#h3-video) · 832 × 480, 243 frames, ~10 s of playback | ~50 min best case, ~75–80 min overnight |
| [Transcription](BENCHMARKS.md#speech-recognition) · Qwen3-ASR 1.7B | ~2.2 s/chunk on GPU, ~7.2 s/chunk on CPU |
| [Speech synthesis](BENCHMARKS.md#speech-synthesis) · Qwen3-TTS 1.7B | ~0.4 real-time factor, 24 kHz mono |

The December 15, 2026 text run used Qwen3.8-Flash-Next EXL3 at 3.05 bits per weight on veloGB10 v0.8.4. Image and transcription services were idle, and no video render was running. Media timings come from separate runs. [Full conditions and timing definitions](BENCHMARKS.md#test-conditions) explain which results can be compared.

## How the services fit together

Hermes sends main, delegated, judging and compression requests to **one model with six serving lanes**. The image server loads first and stays resident. The video queue waits for a window with enough memory and pauses speech recognition while it renders. Speech synthesis starts on demand.

| Capability | In this repository | Still needed to reproduce the operator's system |
| --- | --- | --- |
| Agents and images | Runtime checksums, model references, launch settings, routing and a [text and image example](example.py) | Local model adjustments, exact image build, service launchers and a hardware test |
| Speech recognition | GPU and CPU settings, model pair and request format | Wrapper, confirmed startup order and sample recording |
| Speech synthesis | Live and offline paths, GGUF references and output format | Exact serving build and a reusable reference voice |
| Scheduled H3 video | Checkpoint reference, queue policy and render settings | Composed checkpoint, full YAML, queue scripts and test media |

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

This is a reference recipe. The client was checked against simulated services. A clean DGX Spark rebuild remains unverified. The repository excludes model weights, private jobs, credentials, voice recordings and meeting integrations.

Digital Peak documented the service coordination, configuration and performance measurements. The [source notes](PROVENANCE.md) credit the model, runtime and framework authors and link to their terms. To share results or report a failure, [open a reproduction report](https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack/issues/new?template=reproduction.md).
