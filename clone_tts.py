#!/usr/bin/env python3
"""Clone-voice TTS bridge for Blood Live (Chatterbox via Imperial Daily local API).

Usage: clone_tts.py --profile <voice-profile-id> --text-file <txt> --out <wav>

POSTs the text to the local Imperial Daily voice API, receives raw Float32 mono PCM
(24 kHz), converts it to a 48 kHz mono 16-bit WAV with ffmpeg, and exits 0 on success.
On any failure exits non-zero so Blood Live can fall back to macOS `say`.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

ENDPOINTS = [
    "http://127.0.0.1:3000/api/voice/tts",
    "http://127.0.0.1:3001/api/voice/tts",
]
LOG = "/tmp/blood-live-clone.log"
FFMPEG = "/opt/homebrew/bin/ffmpeg"


def log(msg):
    try:
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    try:
        os.remove(args.out)
    except Exception:
        pass
    try:
        text = open(args.text_file, encoding="utf-8").read().strip()
    except Exception as e:
        log(f"text read err {e}")
        return 2
    if not text:
        return 2
    payload = json.dumps({"text": text, "profileId": args.profile, "speed": 1}).encode("utf-8")
    raw = None
    rate = 24000
    # One request at a time, wait for the answer (do NOT abandon early: an abandoned
    # request keeps running on the single clone worker and piles up a queue that makes
    # every later call time out). Try 3000, then 3001 if 3000 is unreachable.
    for url in ENDPOINTS:
        try:
            req = urllib.request.Request(url, data=payload, method="POST",
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as r:
                if r.status != 200:
                    continue
                data = r.read()
                if len(data) < 4000:
                    continue
                rate = int(r.headers.get("x-sample-rate") or 24000)
                raw = data
                break
        except Exception as e:
            log(f"{url} err {type(e).__name__}: {str(e)[:120]}")
            continue
    if raw is None:
        log("no endpoint produced audio")
        return 3
    tmp_raw = args.out + ".f32"
    try:
        with open(tmp_raw, "wb") as f:
            f.write(raw)
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", tmp_raw,
               "-ar", "48000", "-ac", "1", "-sample_fmt", "s16", args.out]
        subprocess.run(cmd, check=True, timeout=20)
    except Exception as e:
        log(f"convert err {type(e).__name__}: {str(e)[:120]}")
        return 4
    finally:
        try:
            os.remove(tmp_raw)
        except Exception:
            pass
    log(f"ok {len(text)} chars -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
