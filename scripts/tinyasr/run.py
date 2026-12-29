#!/usr/bin/env python3
"""Second transcript of each recording with TinyASR, to check GigaAM against. Never a digest source.

    python3 scripts/tinyasr/setup.py     once
    python3 scripts/tinyasr/run.py       works through queue.txt; run it again to continue

Writes .cache_whisper/tinyasr/<vid>.tsv (start, end, joins-previous flag, word) and .json (settings),
and tinyasr-results.zip beside them at the end. Audio already in .cache_whisper/audio is used and
kept; anything else is downloaded and removed once its transcript is written.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = ROOT / ".cache_whisper"
TINY = CACHE / "tinyasr-tool"
RUNNER = TINY / "build" / "release" / ("tinyasr-run.exe" if os.name == "nt" else "tinyasr-run")
MODEL = "TelegramMessenger/TinyASR en-ru-uk int4"
AUDIO_DIR = CACHE / "audio"
OUT_DIR = CACHE / "tinyasr"
PAUSE_SECONDS = 10  # between downloads: YouTube refuses rapid ones
DOWNLOAD_TRIES = 3


def download(vid: str, folder: str) -> Path:
    for attempt in range(1, DOWNLOAD_TRIES + 1):
        done = subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", "bestaudio", "-o", f"{folder}/%(id)s.%(ext)s",
                               f"https://www.youtube.com/watch?v={vid}"], capture_output=True, text=True)
        found = [p for p in Path(folder).iterdir() if p.stem == vid]
        if done.returncode == 0 and found:
            return found[0]
        if attempt < DOWNLOAD_TRIES:
            time.sleep(PAUSE_SECONDS * attempt)
    raise RuntimeError("download failed: " + (done.stderr.strip().splitlines() or ["no reason given"])[-1])


def transcribe(vid: str, audio: Path, threads: int) -> str:
    part = OUT_DIR / f"{vid}.part"
    started = time.time()
    models = [str(TINY / "models" / m) for m in ("en-ru-uk.tzf", "silero_vad.onnx", "tinypar.tpar")]
    with part.open("wb") as out:
        pcm = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-i", str(audio), "-ac", "1", "-ar", "16000",
                                "-f", "f32le", "-"], stdout=subprocess.PIPE)
        asr = subprocess.run([str(RUNNER), *models, str(threads)], stdin=pcm.stdout, stdout=out,
                             stderr=subprocess.PIPE)
        pcm.stdout.close()
        if pcm.wait() or asr.returncode:
            raise RuntimeError(f"ffmpeg rc={pcm.returncode}, tinyasr rc={asr.returncode}: {asr.stderr[-200:]!r}")
    seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(audio)], check=True, capture_output=True, text=True).stdout)
    with part.open(encoding="utf-8") as f:
        words = sum(1 for _ in f)
    wall = time.time() - started
    (OUT_DIR / f"{vid}.json").write_text(json.dumps({
        "engine": "tinyasr", "model": MODEL, "audio_file": audio.name, "audio_seconds": round(seconds),
        "wall_seconds": round(wall), "words": words, "created": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=1),
        encoding="utf-8")
    part.replace(OUT_DIR / f"{vid}.tsv")
    return f"{seconds / 60:.0f} min in {wall:.0f}s, {words} words"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("vids", nargs="*", help="video ids; default: everything in queue.txt")
    ap.add_argument("--threads", type=int, default=4, help="fast processor cores to use (default 4)")
    args = ap.parse_args()
    if not RUNNER.exists():
        print("run scripts/tinyasr/setup.py first")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    vids = args.vids or (HERE / "queue.txt").read_text(encoding="utf-8").split()
    here = {p.stem: p for p in AUDIO_DIR.iterdir()} if AUDIO_DIR.is_dir() else {}
    failed = []
    for i, vid in enumerate(vids, 1):
        if (OUT_DIR / f"{vid}.tsv").exists():
            continue
        try:
            with tempfile.TemporaryDirectory() as folder:
                audio = here.get(vid) or download(vid, folder)
                print(f"[{i}/{len(vids)}] {vid}: {transcribe(vid, audio, args.threads)}", flush=True)
        except Exception as e:  # one bad recording must not stop the rest
            failed.append(vid)
            print(f"!! [{i}/{len(vids)}] {vid}: {type(e).__name__}: {str(e)[:200]}", flush=True)
        if vid not in here:
            time.sleep(PAUSE_SECONDS)
    archive = CACHE / "tinyasr-results.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT_DIR.iterdir()):
            if p.suffix in (".tsv", ".json"):
                z.write(p, p.name)
    print(f"done, {len(failed)} failed {' '.join(failed)}\nresults: {archive}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
