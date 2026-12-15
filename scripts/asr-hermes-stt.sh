#!/usr/bin/env bash
# Hermes local-command STT wrapper for Qwen3-ASR llama-server (:10995).
# Hermes invokes via .env:
#   HERMES_LOCAL_STT_COMMAND=/path/to/asr-hermes-stt.sh '{input_path}' '{output_dir}'
# Contract: prints transcript text to stdout AND writes {output_dir}/transcript.txt.
# stdout is reserved for the transcript — all diagnostics go to stderr.
#
# Hermes may hand us ogg/opus (voice memos) or wav. ffmpeg converts to 16k mono wav.
# NOTE: ffmpeg must be on PATH. On the reference DGX Spark we ship a static ffmpeg
# binary in ~/tools/ and prefer it when present — keep that line if you use it.
#
# Production vs this public variant: the production wrapper assumes the ASR server is
# already running (nothing auto-starts it after a reboot) and discards all launcher and
# transcriber stderr. This example adds the following behavior:
#   - strict readiness: HTTP success AND {"status":"ok"} body. A 503 "Loading model"
#     reload response is explicitly NOT readiness (curl -s alone would accept error pages).
#   - a shared startup lock (flock) so simultaneous first voice requests cannot launch
#     competing servers (static risk; no production incident observed).
#   - GPU -> CPU startup fallback; if BOTH fail, clear stderr diagnostics + exit 1.
#   - transcriber stderr no longer swallowed (only its stdout is the transcript).
set -euo pipefail
IN="$1"; OUTDIR="${2:-}"
ASR_HOME="${ASR_HOME:-$HOME/strata}"     # dir containing asr-run.sh, asr-cpu-run.sh, asr-transcribe.py
LOCKFILE="${ASR_LOCK:-$HOME/.cache/asr-start.lock}"
FFMPEG="$(command -v ffmpeg || true)"
[ -x "$HOME/tools/ffmpeg" ] && FFMPEG="$HOME/tools/ffmpeg"
[ -n "$FFMPEG" ] || { echo "asr-hermes-stt: ffmpeg not found on PATH" >&2; exit 2; }
mkdir -p "$(dirname "$LOCKFILE")"

ready() { curl -fsS --max-time 3 http://127.0.0.1:10995/health 2>/dev/null | grep -q '"status":"ok"'; }

if ! ready; then
  (
    flock -w 180 9 || { echo "asr-hermes-stt: another ASR startup holds $LOCKFILE too long" >&2; exit 1; }
    ready && exit 0                     # someone else finished starting it while we waited
    bash "$ASR_HOME/asr-run.sh" >/dev/null 2>/tmp/asr-gpu-start.err \
      || bash "$ASR_HOME/asr-cpu-run.sh" >/dev/null 2>/tmp/asr-cpu-start.err \
      || { echo "asr-hermes-stt: ASR server could not start on GPU or CPU." >&2
           echo "--- GPU launcher stderr:" >&2;  cat /tmp/asr-gpu-start.err >&2 2>/dev/null || true
           echo "--- CPU launcher stderr:" >&2;  cat /tmp/asr-cpu-start.err >&2 2>/dev/null || true
           exit 1; }
  ) 9>"$LOCKFILE"
fi

WAV="$(mktemp "${TMPDIR:-/tmp}/asr-XXXXXX.wav")"
trap 'rm -f "$WAV"' EXIT
"$FFMPEG" -hide_banner -loglevel error -y -i "$IN" -ar 16000 -ac 1 -c:a pcm_s16le "$WAV"

# asr-transcribe.py prints "lang: <x>" on line 1 then the transcript; strip line 1.
# stderr passes through to the caller (diagnostics); stdout is the transcript only.
TXT="$(python3 "$ASR_HOME/asr-transcribe.py" "$WAV" | sed '1{/^lang:/d}')" || { echo "asr-hermes-stt: transcription failed" >&2; exit 3; }
echo "$TXT"
if [ -n "$OUTDIR" ]; then
  mkdir -p "$OUTDIR"
  printf '%s\n' "$TXT" > "$OUTDIR/transcript.txt"
fi
