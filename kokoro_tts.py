#!/usr/bin/env python3
"""Kokoro TTS client for Blood Live (local Kokoro server -> 48 kHz mono WAV).

Usage: kokoro_tts.py --voice bm_george --text-file <txt> --out <wav>
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

URL = "http://127.0.0.1:8765/tts"
LOG = "/tmp/blood-live-kokoro.log"
FFMPEG = "/opt/homebrew/bin/ffmpeg"


def log(msg):
    try:
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="bm_george")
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
    payload = json.dumps({"text": text, "voice": args.voice}).encode("utf-8")
    try:
        req = urllib.request.Request(URL, data=payload, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status != 200:
                log(f"http {r.status}")
                return 3
            raw = r.read()
            rate = int(r.headers.get("x-sample-rate") or 24000)
    except Exception as e:
        log(f"request err {type(e).__name__}: {str(e)[:120]}")
        return 3
    if len(raw) < 4000:
        log("empty audio")
        return 3
    tmp_raw = args.out + ".f32"
    try:
        open(tmp_raw, "wb").write(raw)
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", tmp_raw,
                        "-ar", "48000", "-ac", "1", "-sample_fmt", "s16", args.out],
                       check=True, timeout=20)
    except Exception as e:
        log(f"convert err {type(e).__name__}: {str(e)[:120]}")
        return 4
    finally:
        try:
            os.remove(tmp_raw)
        except Exception:
            pass
    log(f"ok voice={args.voice} {len(text)} chars -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
