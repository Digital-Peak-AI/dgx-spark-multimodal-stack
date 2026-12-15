# Sources and validation

[Overview](README.md) · [Operating recipe](RECIPE.md) · [Benchmarks](BENCHMARKS.md)

## Where the numbers come from

Digital Peak supplied the operating recipe and performance ledger dated **December 15, 2026**. The ledger combines a live text run, service logs and production queue observations. It supersedes older shorthand for the LLM. The [benchmark tables](BENCHMARKS.md) separate prompt processing, steady generation, end-to-end requests and estimates. No new performance measurements were taken for this repository.

Digital Peak's contribution is the configuration, coordination of the services, scheduling practice and measurements. The Python tools are examples written for this repository. The original private scripts, account state, business jobs, voice recordings and production logs are excluded.

## Upstream projects and models

| Component | Source |
| --- | --- |
| Inference | [sf-stav/veloGB10 v0.8.4](https://github.com/sf-stav/veloGB10/releases/tag/v0.8.4) · [build provenance](https://github.com/sf-stav/veloGB10/releases/download/v0.8.4/PROVENANCE.txt) · [checksums](https://github.com/sf-stav/veloGB10/releases/download/v0.8.4/SHA256SUMS) |
| Language model | [Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) · [turboderp EXL3 3.05 bpw](https://huggingface.co/turboderp/Qwen3.8-Flash-Next-exl3/tree/3.05bpw_h5_ng5) |
| Agent framework | [Nous Research Hermes Agent](https://github.com/NousResearch/hermes-agent) |
| Image runtime | [leejet/stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) · [server API](https://github.com/leejet/stable-diffusion.cpp/blob/bb5af6a8ae0eb55b76586a1b0874e11dfdd701b3/examples/server/api.md) |
| Image models | [Qwen Image 2.1](https://huggingface.co/Qwen/Qwen-Image-2.1) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen-Image-2.1-GGUF) · [Comfy-Org VAE](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) · [Unsloth Qwen3-VL encoder](https://huggingface.co/unsloth/Qwen3-VL-8B-Instruct-GGUF) |
| Transcription | [Unsloth llama.cpp](https://github.com/unslothai/llama.cpp) · [ggml-org Qwen3-ASR 1.7B GGUF](https://huggingface.co/ggml-org/Qwen3-ASR-1.7B-GGUF) |
| Synthesis | [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) · [ggml-org Qwen3-TTS Base GGUF](https://huggingface.co/ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF) · [Piper](https://github.com/rhasspy/piper) |
| Video | [Hao AI Lab FastVideo](https://github.com/hao-ai-lab/FastVideo) · [FastH3-QAD-v2](https://huggingface.co/FastVideo/FastH3-QAD-v2) |

Review the terms on each linked repository and model card before use. The recipe distributes no third-party binaries, weights or media. Each upstream project retains its own license.

## Reading the manifest

[components.json](components.json) records the published runtime archive and a selection of public model files. The source and revision identify a snapshot. Each file's `path` is relative to that snapshot, and `bytes` and `sha256` describe the public file. The helper constructs a download URL as `source/resolve/revision/path` and stores the result under `models/group/path`.

The recorded model revisions are reference choices for this recipe. Matching a public filename or checksum does not establish which bytes the operator used. The operator's LLM directory included local edits. Source links without revisions identify projects only.

## Checks performed on December 15, 2026

| Check | Result |
| --- | --- |
| Runtime | Resolved tag v0.8.4 to commit `473207e9949c1ea35692c0a85ba81b832aa08c5c`. Downloaded the 55,651,928-byte archive and verified both its SHA-256 and the enclosed executable's SHA-256 against the publisher's record. |
| Model references | Sampled all 72 download URLs. Computed hashes for 38 regular files and compared the 34 large-file SHA-256 values with repository metadata and response headers. The large weights were not downloaded in full. |
| Model helper | Ran all five offline plans. Tested download handling with a simulated transfer, plus missing files, file size and checksum failure cases. |
| Example | Tested against local mock HTTP services. Checked headline and PNG output, model override, key isolation, existing-file handling and HTTP failure reporting. |
| Documentation | Checked Bash syntax, table structure and local links. |

## What remains unverified

- **Hardware** — A complete build and inference run on a second Spark. The original benchmark script, raw traces and input samples are unavailable.
- **Core** — The deployed model hashes, local `config.json` changes, file regeneration procedure, image server revision, startup units and Hermes configuration. The option `--fit-floor-gb` in the operating notes could not be located in the published veloGB10 v0.8.4 source or binary.
- **Speech** — The ASR build and wrapper, startup order relative to the LLM, TTS server build, offline package versions and shareable test recordings.
- **Video** — The exact FastVideo environment, composed checkpoint layout, complete job YAML, seed, reference input, queue implementation and restoration of ASR after an error.

[Report a test](.github/ISSUE_TEMPLATE/reproduction.md) with the recipe commit, component revisions, machine details and actual outcome. Keep any output-quality review separate from process completion.
