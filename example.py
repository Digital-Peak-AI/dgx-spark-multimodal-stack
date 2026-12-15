"""Ask the local model for a headline and optionally render the matching cover."""

import argparse
import base64
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import time


SCENE = "A rooftop vegetable garden above a city at sunrise, with dew on the tomato leaves."


def post(port, path, body, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    connection = HTTPConnection("127.0.0.1", port, timeout=900)
    start = time.monotonic()
    try:
        connection.request("POST", path, json.dumps(body), headers)
        response = connection.getresponse()
        if response.status != 200:
            raise SystemExit(f"Port {port} {path} returned HTTP {response.status}")
        result = json.load(response)
    finally:
        connection.close()
    print(f"Port {port} {path} took {time.monotonic() - start:.2f} s")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", action="store_true", help="Also create outputs/cover.png")
    parser.add_argument("--model", default="Qwen3.8-Flash-Next")
    args = parser.parse_args()
    output = Path("outputs/cover.png")
    if args.image and output.exists():
        raise SystemExit(f"Move the previous {output} before rendering another cover.")

    result = post(10994, "/v1/chat/completions", {
        "model": args.model,
        "messages": [{"role": "user", "content": "Write one short magazine headline for this scene. "
                      "Return only the headline. " + SCENE}],
        "temperature": 0,
        "max_tokens": 64,
        "enable_thinking": False,
        "stream": False,
    }, os.environ.get("VELO_API_KEY"))
    headline = result["choices"][0]["message"]["content"]
    if not isinstance(headline, str) or not headline.strip():
        raise SystemExit("The text service returned an empty headline.")
    print(headline.strip())

    if args.image:
        result = post(1234, "/v1/images/generations", {
            "prompt": SCENE + " Editorial photograph, natural light, no lettering.",
            "size": "1024x1024",
            "n": 1,
            "output_format": "png",
        })
        png = base64.b64decode(result["data"][0]["b64_json"], validate=True)
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise SystemExit("The image service did not return PNG data.")
        output.parent.mkdir(exist_ok=True)
        with output.open("xb") as stream:
            stream.write(png)
        print(f"Review {output} alongside the headline.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, HTTPException, KeyError, IndexError, TypeError, ValueError) as exc:
        raise SystemExit(f"Local example failed: {exc}") from exc
