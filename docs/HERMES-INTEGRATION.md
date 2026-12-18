# Hermes Agent on DGX Spark

[Reference recipe](../RECIPE.md) · [Scheduled job](../examples/hermes-scheduled-job.md) · [Benchmark tables](../BENCHMARKS.md) · [Evidence and limits](../PROVENANCE.md)

Digital Peak uses one local language model for chat, scheduled work, delegation and compression. Each route can choose a different reasoning setting. Speech recognition uses a separate local server, while Hermes speaks through Piper by default.

This guide describes the December 15, 2026 configuration and the sanitized v2 examples. **The package has not been validated on a clean machine.** In particular, the production speech wrapper expects a running server. The public wrapper adds an on-demand startup path.

## Hermes installation and profile

| Component | Reported setup |
| --- | --- |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | v0.21.7, upstream revision `71d34bad1045610252eda02ee79549436896e784` |
| Gateway runtime | Standalone free-threaded CPython 3.14.7 on arm64, isolated mode (`-I`), with installer-managed packages |
| Source checkout | `~/.hermes/hermes-agent` |
| Wrapper on the reference host | `~/.hermes/hermes-agent/.hermes/bin/hermes` |
| Profile | `~/.hermes` by default, overridable with `HERMES_HOME` |

The [upstream installer](https://hermes-agent.nousresearch.com/install.sh) tracks current releases. The reference revision above identifies the source used for these notes. The installer and wrapper determine the interpreter path. The Python 3.11+ requirement for [models.py](../models.py) is separate from the gateway runtime. The operator reported local changes for optional meeting, browser and skill integrations. None are required by the public example.

Use the examples as a starting point for a private profile. Merge settings into an existing profile carefully to preserve local routes and credentials.

| Included file | Purpose |
| --- | --- |
| [config.yaml.example](../configs/hermes/config.yaml.example) | Routing, timeouts, context compression, speech providers and an optional Discord platform |
| [.env.example](../configs/hermes/.env.example) | Local speech command, model paths and placeholders for optional integrations |
| [hermes-gateway.service](../systemd/hermes-gateway.service) | Reference systemd user unit showing the wrapper, environment and shutdown timing |
| [Synthetic scheduled job](../examples/hermes-scheduled-job.md) | A paused job with local delivery and an isolated execution record |

The YAML maps to `config.yaml` in the profile. The environment template maps to a private `.env` with mode `0600`. The local API key in the YAML is a nonempty placeholder. Keep real credentials and profile state outside Git. If you use Discord, supply your own bot token and allowed user IDs. The home channel is optional. Disable the Discord block for local-only use.

## Model routing

The endpoint is `http://127.0.0.1:10994/v1`. The `custom` provider calls Qwen3.8-Flash-Next EXL3 at 3.05 bits per weight through veloGB10 v0.8.4. The engine starts with `--thinking on --reasoning-effort medium`. See the [current engine and video profile](VELO-H3.md) for the model pack, launchers and boot sequence.

| Route | Settings and reported behavior |
| --- | --- |
| Main chat | No per-request override on the observed route. Chat inherits thinking on at medium effort. |
| Fallback | Shares the main local model and endpoint. |
| Compression | `context.engine: compressor` and `auxiliary.compression`. Thinking off via `chat_template_kwargs.enable_thinking: false` and `reasoning_effort: none`. Temperature 0.3, output limit 4,096 tokens, threshold 0.7 and target ratio 0.4. |
| Scheduled jobs | Stored per job with `--model Qwen3.8-Flash-Next --provider custom --reasoning-effort none`. |
| Delegation | Explicit local model and provider with `reasoning_effort: 0`, a 600 s child timeout and maximum spawn depth of one. |
| Mixture of Agents | One reference and the aggregator use the same model. Reference output is capped at 600 tokens. The recorded route emitted no separate thinking block. |

**Six serving lanes** come from `--max-batch 6` in the engine. **Ten delegated children** is the Hermes limit on concurrent subagent conversations. Requests from those conversations share the same six slots with other work. The [three-stream measurement](../BENCHMARKS.md#concurrency) is the only concurrent prose result in the ledger.

## Gateway and scheduler

The gateway runs independently of the model boot sequence. The operator used `hermes gateway install` to generate a systemd user unit with the local installation's actual wrapper and interpreter paths. The included reference uses `/home/YOURUSER` placeholders. Its 90-second `TimeoutStopSec` gives the agent's 60-second drain time room to finish. The operator used the Hermes CLI for graceful gateway restarts.

The scheduler runs inside the gateway. Its local `cron/jobs.json` contains private prompts and delivery targets. The reference profile had **77 defined jobs** and a design target of **200**. Enabled jobs, simultaneous work and completion counts are separate quantities. The [synthetic example](../examples/hermes-scheduled-job.md) uses local delivery only.

## Qwen3-ASR connector

### Production and example behavior

| State | Observed production setup | Public example |
| --- | --- | --- |
| After boot | Image server → LLM → FastH3 and queue. ASR was started manually on the observed boot. | The [optional units](VELO-H3.md#6-optional-user-services) leave ASR under separate control. |
| First speech request | The production wrapper expects ASR already running on port 10995. | The wrapper checks readiness, takes a startup lock if needed, rechecks and attempts GPU startup followed by CPU fallback. |
| Idle | The GPU model unloads after 120 s. | The GPU launcher uses the same timeout. The CPU launcher uses 300 s. |
| H3 render | ASR pauses while the image server and LLM stay loaded. | The wrapper has no queue integration. A new voice request could start ASR during a render. |

The production wrapper has **no autostart**. The new startup logic has not been deployed there. The examples require separate coordination with any video queue.

### Server and models

The operator identified the [Unsloth llama.cpp fork](https://github.com/unslothai/llama.cpp) at `977c48a25ea5b0db649c018479fa5709a7863108`. That tree provided `qwen3a` multimodal support without a manual ASR patch. The [ggml-org model pair](https://huggingface.co/ggml-org/Qwen3-ASR-1.7B-GGUF) matches the two reported local hashes despite different local filenames.

| Public file | Bytes | SHA-256 |
| --- | ---: | --- |
| `Qwen3-ASR-1.7B-Q8_0.gguf` | 2,165,035,232 | `cd5f5ce9d7c9c03ff47d54d7f2726e63a39e61e3001640c5d08b6e4d3aed1e6d` |
| `mmproj-Qwen3-ASR-1.7B-BF16.gguf` | 641,774,016 | `bcce9cc8214aa8b853e379df109f9c809d65857e2f20e26603d600a89f0e0ec2` |

The [manifest](../components.json) uses the upstream filenames. The reported build targets were `llama-server` and `llama-mtmd-cli`.

| Launcher | Build notes | Service settings |
| --- | --- | --- |
| [GPU](../scripts/asr-run.sh) | `-DGGML_CUDA=ON`, CUDA 13.3, architecture `121a-real` | `-ngl 99 -t 4 --sleep-idle-seconds 120` |
| [CPU](../scripts/asr-cpu-run.sh) | Separate build with `-DGGML_CUDA=OFF` | `-ngl 0 -t 10 --sleep-idle-seconds 300` |

Both launchers use a 4,096-token context, Jinja and port 10995. The CPU launcher header documents the cached UI bundle workaround encountered on GB10. The CUDA binary links to CUDA libraries even with zero layers offloaded, so the fallback needs a separate CPU build.

### File placement and environment

Keep the four executable files together under [scripts/](../scripts/). In the private environment, replace `/path/to/recipe` with the absolute checkout path. Hermes substitutes `{input_path}` and `{output_dir}` at request time. Preserve those two fields and their quoting.

| Setting | Meaning |
| --- | --- |
| `HERMES_LOCAL_STT_COMMAND` | Absolute path to [asr-hermes-stt.sh](../scripts/asr-hermes-stt.sh) with both Hermes arguments |
| `ASR_HOME` | Directory with the launchers and Python client. The template selects the checkout's `scripts/` directory. The wrapper otherwise looks in `~/strata`. |
| `ASR_MODEL` and `ASR_MMPROJ` | Absolute paths to the Q8_0 text file and BF16 projector in `models/asr/`. The supplied defaults use the operator's renamed files. |
| `ASR_LLAMA` and `ASR_LLAMA_CPU` | GPU and CPU server binaries. Defaults are under `~/llama.cpp-asr/build/bin/` and `~/llama.cpp-asr/build-cpu/bin/` respectively. |
| `ASR_LOCK`, `ASR_PID` and `ASR_LOG` | Optional startup lock, process ID and log paths. Defaults use `~/.cache` for the lock and `~/strata` for runtime files. |

The wrapper and its child processes need these settings in their environment, along with Bash, curl, flock, ffmpeg and Python 3. The launchers reference `~/asr-media/`. The wrapper prefers an executable `~/tools/ffmpeg` if present, otherwise it uses the version on `PATH`.

The supplied wrapper assumes a single-user machine. Its startup diagnostics use fixed filenames in `/tmp`. The background server may also inherit the startup lock, so the behavior of overlapping requests during startup or reload is unverified.

### How a voice note reaches the model

1. Hermes invokes the local command. The wrapper looks for a successful `/health` response containing `"status":"ok"`. A 503 while the server loads is insufficient. If both launchers fail, diagnostics go to standard error and the wrapper exits with an error.
2. ffmpeg converts the input to 16 kHz mono PCM WAV. The [transcription client](../scripts/asr-transcribe.py) reads `media_marker` from `GET /props` on each call because it changes when the server starts.
3. The client sends an object prompt to `POST /completions`. The `prompt_string` includes the marker and `multimodal_data` carries base64 audio. In the reported comparison, a chat-style request could return HTTP 200 with plausible text while ignoring the recording.
4. The client separates the language prefix from the transcript at `<asr_text>`. Empty string content is allowed for silence. If neither `content` nor the fallback `choices[0].text` is a string, the client reports an error.
5. The wrapper prints the transcript to standard output and writes `transcript.txt` when Hermes provides an output directory.

The [December 5 GPU and CPU measurements](../BENCHMARKS.md#speech-recognition) used the same 25-second clip on warm servers. The October 31 GPU reload observation came through the Hermes speech path.

## Speech synthesis

Hermes defaults to **Piper** on CPU with `en_US-lessac-medium.onnx` and its matching voice configuration. The separate Qwen3-TTS GGUF service on port 10996 starts for selected workflows. The Meet integration uses its own speech URL and depends on Google Meet for transport and captions. The [live Qwen speech measurements](../BENCHMARKS.md#speech-synthesis) apply only to that synthesizer. Piper and offline narration have no separate timings here.

## Evidence and limits

On December 15, Hermes reported an isolated `HERMES_HOME` text request that returned `TEXT-PATH-OK` in about two seconds with reasoning visible, a synthetic scheduled job that wrote local output, and a synthetic audio request through the connector to an already-running ASR server. These observations used the original machine. They establish neither cold startup nor transcription accuracy on real speech.

See [the evidence summary](../PROVENANCE.md#hermes-v2-evidence) for attribution, packaging changes and remaining gaps.
