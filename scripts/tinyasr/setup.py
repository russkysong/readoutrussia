#!/usr/bin/env python3
"""Fetch TinyASR into .cache_whisper/tinyasr-tool and build the runner. Safe to run again.

Needs git, curl, cargo (Rust 1.85 or newer), ffmpeg and yt-dlp.
"""
from __future__ import annotations

import gzip
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TINY = HERE.parents[1] / ".cache_whisper" / "tinyasr-tool"
SOURCE = "https://github.com/dkaraush/tinyasr.git"
COMMIT = "c2e03f26442ab2e4b9e14c3919a85eede2f86d84"
MODELS = "https://huggingface.co/TelegramMessenger/TinyASR/resolve/main/models/"
OLDEST_YT_DLP = "2026.10.26"  # 2026.07.04 gets "HTTP Error 403" on every download
# sha256 of each .gz, as tested on 2026-12-30
SHA256 = {
    "en-ru-uk.tzf": "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53",
    "silero_vad.onnx": "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
    "tinypar.tpar": "cc84c450dd4e4fd84932e09f1e4154cced22ce2026a2e949d26ceeca072a4d50",
}


def main() -> int:
    missing = [t for t in ("git", "curl", "cargo", "ffmpeg", "ffprobe", "yt-dlp") if not shutil.which(t)]
    if missing:
        print("Install first:", ", ".join(missing))
        return 1
    version = subprocess.run(["yt-dlp", "--version"], check=True, capture_output=True, text=True).stdout.strip()
    if version < OLDEST_YT_DLP:
        print(f"yt-dlp {version} is too old, YouTube refuses it: update to {OLDEST_YT_DLP} or newer")
        return 1
    src = TINY / "src-repo"
    if not (src / "src").is_dir():
        TINY.mkdir(parents=True, exist_ok=True)
        # the repository also carries 1.3 GB of models for other languages: take the code only
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", SOURCE, str(src)], check=True)
        subprocess.run(["git", "-C", str(src), "sparse-checkout", "set", "src", "include"], check=True)
        subprocess.run(["git", "-C", str(src), "switch", "-q", "--detach", COMMIT], check=True)
    (TINY / "models").mkdir(parents=True, exist_ok=True)
    for name, want in SHA256.items():
        dest = TINY / "models" / name
        if dest.exists():
            continue
        print("downloading", name, flush=True)
        data = subprocess.run(["curl", "-sfL", "--retry", "3", MODELS + name + ".gz"],
                              check=True, capture_output=True).stdout
        if hashlib.sha256(data).hexdigest() != want:
            print(f"{name}: the file on the server is not the one that was tested; stopping")
            return 1
        dest.write_bytes(gzip.decompress(data))
    subprocess.run(["cargo", "build", "--release", "--target-dir", str(TINY / "build")],
                   cwd=HERE / "runner", check=True)
    print("ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
