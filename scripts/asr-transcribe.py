#!/usr/bin/env python3
"""Transcribe an audio file via Qwen3-ASR llama-server on :10995.
Usage: asr-transcribe.py <audio-file> [outfile]

Why /completions and not /v1/chat/completions:
llama.cpp's OpenAI-compatible chat endpoint mangles Qwen3-ASR's audio prompt —
this model family needs an OBJECT prompt with the server's randomized
`media_marker` placeholder ("audio_start<audio>audio_end"), which only the
native /completions surface accepts. The marker is randomized per server start,
so we fetch it from GET /props at call time. Response text arrives as
"language <lang><asr_text>..." — we split on <asr_text>.
"""
import base64, json, sys, urllib.request

AUDIO, OUT = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
BASE = "http://localhost:10995"

props = json.load(urllib.request.urlopen(BASE + "/props", timeout=10))
marker = props["media_marker"]

audio_b64 = base64.b64encode(open(AUDIO, "rb").read()).decode()
IM_START, IM_END = "<" + "|im_start|>", "<" + "|im_end|>"
prompt_string = IM_START + "user\n" + marker + IM_END + "\n" + IM_START + "assistant\n"

body = json.dumps({
    "prompt": {"prompt_string": prompt_string, "multimodal_data": [audio_b64]},
    "max_tokens": 512, "temperature": 0, "stop": [IM_END],
}).encode()
req = urllib.request.Request(BASE + "/completions", data=body,
                             headers={"Content-Type": "application/json"})
data = json.load(urllib.request.urlopen(req, timeout=120))
raw = data.get("content")
if not isinstance(raw, str):                    # absent content -> choices fallback
    ch = data.get("choices")
    raw = ch[0].get("text") if isinstance(ch, list) and ch else None
# NOTE: an EMPTY string content is a valid transcription (silent audio can also
# make the model hallucinate text — model behavior, not a protocol error).
# A missing/untyped content in both shapes is a server anomaly -> fail loudly.
if not isinstance(raw, str):
    sys.exit(f"unexpected response shape: keys={sorted(data.keys())}")
text = raw.split("<asr_text>", 1)[-1].strip() if "<asr_text>" in raw else raw.strip()
lang = raw.split("<asr_text>", 1)[0].strip() if "<asr_text>" in raw else "?"

print("lang:", lang)
print(text)
if OUT:
    open(OUT, "w").write(text + "\n")
    print("saved ->", OUT)
