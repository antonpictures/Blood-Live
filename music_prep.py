#!/usr/bin/env python3
"""music_prep.py — prepare the Blood Live music playlist.

Reads `music.txt` (name|source file|clip seconds|start seconds) and writes:
  music_clips/<slug>.wav    48 kHz mono s16 WAV clip (30s by default)
  music_clips/playlist.txt  name|wav path   (one per line, read by Blood Live)

`start seconds` = 0 means auto: pick the loudest `clip seconds` window of the song
(RMS over 1s windows, ending at least 2s before the end) so the go-live bed gets
the chorus/hook, not a quiet intro.

Source music is local only (MUSIC/ is gitignored). Uses ffmpeg (external tool) for
decoding/encoding, Python stdlib + numpy for the RMS window choice.
"""
import argparse
import os
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'music.txt'
OUT_DIR = ROOT / 'music_clips'
PLAYLIST = OUT_DIR / 'playlist.txt'
SAMPLE_RATE = 48000


def log(msg):
    print(msg, flush=True)


def slug(name):
    out = []
    for ch in name.lower().strip():
        if ch.isalnum():
            out.append(ch)
        elif ch in (' ', '_', '-', '.'):
            if out and out[-1] != '_':
                out.append('_')
    return ''.join(out).strip('_') or 'track'


def parse_music(raw):
    """Returns list of dicts: name, source, clip_sec, start_sec."""
    out = []
    for line in raw.splitlines():
        l = line.strip()
        if not l or l.startswith('#'):
            continue
        parts = [p.strip() for p in l.split('|')]
        if len(parts) < 3:
            continue
        name = parts[0]
        src = parts[1]
        try:
            clip_sec = float(parts[2]) if parts[2] else 30.0
        except ValueError:
            clip_sec = 30.0
        try:
            start = float(parts[3]) if len(parts) >= 4 and parts[3] else 0.0
        except ValueError:
            start = 0.0
        if clip_sec <= 0:
            clip_sec = 30.0
        out.append({'name': name, 'source': src, 'clip_sec': clip_sec, 'start_sec': start})
    return out


def decode_pcm(path, sample_rate=SAMPLE_RATE):
    proc = subprocess.run(
        ['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(sample_rate),
         '-f', 's16le', '-'],
        capture_output=True,
    )
    if proc.returncode != 0 or not proc.stdout:
        return None
    return proc.stdout


def pick_start(pcm_bytes, clip_sec, sample_rate=SAMPLE_RATE):
    """Pick the loudest clip_sec window start (seconds). 0 when the song is short."""
    try:
        import numpy as np
        a = np.frombuffer(pcm_bytes, dtype='<i2').astype(np.float32)
    except Exception:
        return 0.0
    total = len(a) / float(sample_rate)
    if total <= clip_sec + 2.0:
        return 0.0
    step = sample_rate  # 1 second
    n = len(a) // step
    rms = []
    for i in range(n):
        seg = a[i * step:(i + 1) * step]
        rms.append(float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0)
    win = max(1, int(round(clip_sec)))
    best_i = 0
    best_score = -1.0
    max_i = max(0, n - win - 2)  # stay 2s before the end (fade-outs)
    for i in range(0, max_i + 1):
        seg = rms[i:i + win]
        score = sum(seg) / len(seg)
        if score > best_score:
            best_score = score
            best_i = i
    return float(best_i)


def write_wav(path, pcm_bytes, sample_rate=SAMPLE_RATE):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm_bytes)


def main():
    ap = argparse.ArgumentParser(description='Prepare Blood Live music playlist from music.txt')
    ap.add_argument('--config', default=str(CONFIG))
    ap.add_argument('--out-dir', default=str(OUT_DIR))
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    cfg_path = Path(args.config)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not cfg_path.exists():
        log(f'music_prep: no {cfg_path} — nothing to do')
        return 0
    entries = parse_music(cfg_path.read_text(errors='replace'))
    playlist_lines = []
    ok_count = 0
    for e in entries:
        src = (ROOT / e['source']) if not os.path.isabs(e['source']) else Path(e['source'])
        if not src.exists():
            log(f"music_prep: MISSING source {src}")
            continue
        out_wav = out_dir / f"{slug(e['name'])}.wav"
        meta = out_dir / f"{slug(e['name'])}.meta"
        want_meta = f"{e['source']}|{e['clip_sec']}|{e['start_sec']}"
        if not args.force and out_wav.exists() and meta.exists() and meta.read_text().strip() == want_meta and out_wav.stat().st_mtime >= src.stat().st_mtime:
            log(f"music_prep: cached {out_wav.name} ({e['name']})")
            playlist_lines.append(f"{e['name']}|music_clips/{out_wav.name}")
            ok_count += 1
            continue
        pcm = decode_pcm(src)
        if not pcm:
            log(f"music_prep: decode failed for {src}")
            continue
        start = e['start_sec']
        if start <= 0:
            start = pick_start(pcm, e['clip_sec'])
        start_b = int(start * SAMPLE_RATE) * 2
        len_b = int(e['clip_sec'] * SAMPLE_RATE) * 2
        clip = pcm[start_b:start_b + len_b]
        if len(clip) < SAMPLE_RATE:  # < 0.5s
            log(f"music_prep: clip too short for {src}")
            continue
        write_wav(out_wav, clip)
        meta.write_text(want_meta)
        log(f"music_prep: ok {out_wav.name} ({e['name']}) from {start:.1f}s for {e['clip_sec']:.0f}s")
        playlist_lines.append(f"{e['name']}|music_clips/{out_wav.name}")
        ok_count += 1
    (out_dir / 'playlist.txt').write_text('\n'.join(playlist_lines) + ('\n' if playlist_lines else ''))
    log(f'music_prep: {ok_count} track(s) ready in {out_dir}')
    return 0 if ok_count > 0 else 1


if __name__ == '__main__':
    sys.exit(main())
