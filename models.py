"""Inspect, fetch or verify a group of public reference files from components.json."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def verify(path, entry):
    if not path.is_file():
        raise SystemExit(f"Missing file: {path}")
    if path.stat().st_size != entry["bytes"]:
        raise SystemExit(f"Size mismatch: {path}")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != entry["sha256"]:
        raise SystemExit(f"SHA-256 mismatch: {path}")
    print(f"OK  {path}")


def main():
    manifest = json.loads(Path(__file__).with_name("components.json").read_text("utf-8"))
    groups = sorted({item["group"] for item in manifest["models"]})
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=groups)
    parser.add_argument("--root", type=Path, default=Path("models"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fetch", action="store_true", help="Download missing files with wget and verify")
    mode.add_argument("--verify", action="store_true", help="Check files on disk without downloading")
    args = parser.parse_args()

    packs = [item for item in manifest["models"] if item["group"] == args.group]
    size = sum(f["bytes"] for pack in packs for f in pack["files"])
    directory = args.root / args.group
    print(f"{args.group}: {size / 1e9:.2f} GB in {directory}", flush=True)
    for pack in packs:
        print(f"{pack['source']}/tree/{pack['revision']}", flush=True)
        for entry in pack["files"]:
            path = directory / entry["path"]
            if not (args.fetch or args.verify):
                print(f"  {entry['bytes']:>12,} bytes  {path}")
                continue
            if args.fetch and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                partial = path.with_name(path.name + ".part")
                url = f"{pack['source']}/resolve/{pack['revision']}/{entry['path']}"
                subprocess.run(["wget", "-c", "-O", str(partial), url], check=True)
                verify(partial, entry)
                partial.rename(path)
            else:
                verify(path, entry)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc
