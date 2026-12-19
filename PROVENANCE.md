# Sources and validation

[Overview](README.md) · [Operating recipe](RECIPE.md) · [Benchmarks](BENCHMARKS.md)

## Where the numbers come from

The [original December 15, 2026 performance ledger](https://github.com/Digital-Peak-AI/dgx-spark-multimodal-stack/blob/877a1034422d49038613519da3fb589b79f30872/BENCHMARKS.md) combines a live text run, service logs and production queue observations. The December 16 [benchmark tables](BENCHMARKS.md) incorporate the operator's corrected language-test conditions, speech timing details and video scheduling notes. The original commit is a historical snapshot. The [current module table](README.md#how-the-services-fit-together) describes what is available today.

The [December 15 memory and disk I/O tables](BENCHMARKS.md#memory-and-disk-io) use Digital Peak's addendum to the production ledger (`DGX-SPARK-MEMORY-IO.md`). The addendum reports a memory snapshot, roughly 82 hours of device counters, a separate 12-second idle sample and earlier December 4 and 7 render observations. The values retain the operator's units.

Digital Peak contributed the configuration, service coordination, scheduling practices and measurements. The original model helper and text/image client were written for this repository. The Hermes integration files come from the operator's sanitized v2 package. Private profile state, credentials, production job definitions, recordings, logs and internal review material are excluded.

## December 19, 2026 production measurements

The [Omni and Flash-Next results](BENCHMARKS.md#fasth3-omni-with-velogb10) come from existing production traffic on one Spark. The worker journal supplied elapsed seconds for four completed jobs. Their sampling settings matched. Two output files were available for frame-count and duration checks with `ffprobe`. No media quality comparison was performed.

The observation window ran from the first worker's warm-ready signal through the fourth completion. Each request counts once, by the second its veloGB10 completion was logged. Render windows include the first job settings line through the completion second. Three requests during a worker transition were excluded. Requests spanning a boundary can include time on both sides. Medians and inclusive 10th percentiles use individual logged wall rates pooled across requests. They give each request equal weight.

The [memory samples](BENCHMARKS.md#memory-during-an-omni-render) use Linux `MemAvailable`, swap counters, process `smaps`, systemd service peaks and veloGB10 metrics. For the fraction of time stalled, divide the change in `total` on the `full` line of `/proc/pressure/memory` by elapsed microseconds. Each percentage covers only its sampling interval.

## December 18, 2026 shared profile

The [new setup guide](docs/VELO-H3.md) records the observed serving arguments, FastVideo revision, queue overrides, offload behavior and Ref2VA schedule. The foreground launchers, user units and queue are portable examples. They use loopback, local paths, a synthetic prompt and independent job validation. The public launcher keeps the 5 GB memory watchdog enabled unless explicitly overridden.

| Component | Evidence |
| --- | --- |
| veloGB10 | The running executable matched the v0.8.4 release SHA-256. The public `llm-velo` configuration and regenerated tensor index match the deployed files by SHA-256. The [pinned option registry](https://github.com/sf-stav/veloGB10/blob/473207e9949c1ea35692c0a85ba81b832aa08c5c/src/opts_table.rs#L1307-L1312) includes `--fit-floor-gb`. |
| FastVideo | Checked the source revision, installed settings and model layout. The offload patch applies to the pinned upstream source. The `h3-omni` manifest selects the reference transformer and fast decoder. |
| AdaLN | On the reference Spark the CPU build reloaded and checked 1,200 projections. The first transformer load reported skipping 100 projection tensors and loading the table. The 25.28 GB figure is a payload estimate based on tensor and file sizes. |
| Downloads | The new groups pin 25 EXL3 files and 47 Omni files. The manifest uses public snapshot metadata for large-file digests and SHA-256 of corresponding small files. No weights or serialized table are distributed here. |
| Public examples | Checked all seven offline download plans, shell and Python syntax, local documentation links, table receipt checks and both video orientations with a simulated generator. The queue rejected mismatched profiles, unsafe inputs and previously used outputs. |

## December 16, 2026 package update

This update builds on commit `877a1034422d49038613519da3fb589b79f30872`. It adds the [Hermes guide](docs/HERMES-INTEGRATION.md), [routing and environment templates](configs/hermes/), [gateway reference](systemd/hermes-gateway.service), [synthetic job](examples/hermes-scheduled-job.md) and [four Qwen3-ASR helpers](scripts/). It also corrects startup order, speech defaults and the H3 scheduling policy. It is an untagged reference snapshot.

The December 15 source archive had SHA-256 `2c926e26d16379019d663b78fbb50a84217a90c8872836822f9580c6e88ad458`. The public copy adapts links, example paths, placeholders, comments and documentation for this checkout. The production ASR wrapper was unchanged. The package adds on-demand startup to the example only.

## Upstream projects and models

| Component | Source |
| --- | --- |
| Inference | [sf-stav/veloGB10 v0.8.4](https://github.com/sf-stav/veloGB10/releases/tag/v0.8.4) · [build provenance](https://github.com/sf-stav/veloGB10/releases/download/v0.8.4/PROVENANCE.txt) · [checksums](https://github.com/sf-stav/veloGB10/releases/download/v0.8.4/SHA256SUMS) |
| Language model | [Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) · [turboderp EXL3 3.05 bpw](https://huggingface.co/turboderp/Qwen3.8-Flash-Next-exl3/tree/3.05bpw_h5_ng5) · [serving pack](https://huggingface.co/doth4580/Qwen3.8-Flash-Next-EXL3-3.05bpw/tree/cf3741c1608fcee95ef78292ba179de4dcddefaa) |
| Agent framework | [Nous Research Hermes Agent](https://github.com/NousResearch/hermes-agent) v0.21.7, reported commit `71d34bad1045610252eda02ee79549436896e784` |
| Image runtime | [leejet/stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) · [server API](https://github.com/leejet/stable-diffusion.cpp/blob/bb5af6a8ae0eb55b76586a1b0874e11dfdd701b3/examples/server/api.md) |
| Image models | [Qwen Image 2.1](https://huggingface.co/Qwen/Qwen-Image-2.1) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen-Image-2.1-GGUF) · [Comfy-Org VAE](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) · [Unsloth Qwen3-VL encoder](https://huggingface.co/unsloth/Qwen3-VL-8B-Instruct-GGUF) |
| Transcription | [Unsloth fork](https://github.com/unslothai/llama.cpp) of [llama.cpp](https://github.com/ggml-org/llama.cpp), reported commit `977c48a25ea5b0db649c018479fa5709a7863108` · [ggml-org Qwen3-ASR 1.7B GGUF](https://huggingface.co/ggml-org/Qwen3-ASR-1.7B-GGUF) |
| Synthesis | [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) · [ggml-org Qwen3-TTS Base GGUF](https://huggingface.co/ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF) · [Piper](https://github.com/rhasspy/piper) |
| Video | [Hao AI Lab FastVideo](https://github.com/hao-ai-lab/FastVideo) · [FastH3-QAD-v2](https://huggingface.co/FastVideo/FastH3-QAD-v2) · [Omni NVFP4 QAD](https://huggingface.co/FastVideo/FastH3-Omni-NVFP4-QAD/tree/f01e6a23ac6066aa9eb622cf94b6259442e70ec2) · [FastVideo source pin](https://github.com/hao-ai-lab/FastVideo/tree/da7e57344e8f2edc9f112c7c74ea7c89a3f674ec) |

Review the terms on each linked repository and model card before use. The recipe distributes no third-party binaries, weights or media. Each upstream project retains its own license.

## Reading the manifest

[components.json](components.json) records the published runtime archive and a selection of public model files. The source and revision identify a snapshot. Each file's `path` is relative to that snapshot, and `bytes` and `sha256` describe the public file. The helper constructs a download URL as `source/resolve/revision/path` and stores the result under `models/group/path`.

The model revisions are public reference snapshots. For ASR, Hermes reported matching the two deployed file hashes to the [Q8_0 and BF16 pair](docs/HERMES-INTEGRATION.md#server-and-models) in the manifest. The operator reported no manual patch to the ASR server. The shared profile checks are listed above. Large model shards were not all rehashed on the running machine. Source links without revisions identify projects only.

## Checks performed on December 15, 2026

| Check | Result |
| --- | --- |
| Runtime | Resolved tag v0.8.4 to commit `473207e9949c1ea35692c0a85ba81b832aa08c5c`. Downloaded the 55,651,928-byte archive and verified both its SHA-256 and the enclosed executable's SHA-256 against the publisher's record. |
| Model references | Sampled all 72 download URLs. Computed hashes for 38 regular files and compared the 34 large-file SHA-256 values with repository metadata and response headers. The large weights were not downloaded in full. |
| Model helper | Ran all five offline plans. Tested download handling with a simulated transfer, plus missing files, file size and checksum failure cases. |
| Example | Tested against local mock HTTP services. Checked headline and PNG output, model override, key isolation, existing-file handling and HTTP failure reporting. |
| Documentation | Checked Bash syntax, table structure and local links. |

## Hermes v2 evidence

These are **previously reported checks from December 15, 2026** on the operator's DGX Spark. The December 16 packaging work involved no new service tests, benchmark runs or production changes.

| Evidence | What Hermes reported |
| --- | --- |
| Direct inspection | Identified the Hermes commit, gateway interpreter, route settings, running ASR files and startup sequence. ASR was manually started and absent from the boot script. |
| Static package review | Checked YAML and environment files, shell and Python syntax, executable modes and private strings in the source package. |
| Isolated text request | A separate `HERMES_HOME` used the existing engine and returned `TEXT-PATH-OK` in about two seconds with reasoning visible. |
| Isolated scheduled job | A paused synthetic job with explicit local routing ran on demand and wrote [output matching its script](examples/hermes-scheduled-job.md#december-15-2026-execution-record). |
| Speech connector | Synthetic audio reached the already-running ASR server and the wrapper returned text on standard output and in `transcript.txt`. Hermes also compared native and chat-style requests. |

An isolated profile still shared the operator's machine and running services. It establishes neither an independent installation nor the accuracy of a live voice note.

## What remains unverified

- **Hardware** — A complete build and inference run on a second Spark. The original benchmark script, raw traces and input samples are unavailable.
- **Core** — A fresh deployment of the public model pack, all deployed weight hashes, exact image server revision and the example units on a second system.
- **Hermes and ASR** — Clean installation and gateway setup, cold ASR autostart, simultaneous first-request locking, automatic CPU fallback startup and real voice-note accuracy. Earlier warm CPU timings are separate from the new startup behavior.
- **Speech synthesis and meetings** — The precise Qwen3-TTS serving build, offline environment, shareable voice references and custom meeting adapter.
- **Video** — End-to-end rendering with the packaged queue and freshly downloaded assets, GPU numerical equivalence, total peak RAM savings, output quality and controlled comparisons of concurrent language throughput with Omni.

[Report a test](.github/ISSUE_TEMPLATE/reproduction.md) with the recipe commit, component revisions, machine details and actual outcome. Keep any output-quality review separate from process completion.
