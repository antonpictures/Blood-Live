#!/usr/bin/env python3
"""winamp_prep.py — prepare the Winamp MP3 player playlist.

Reads `winamp.txt` (`Name|source file`, one per line; `#` comments skipped) and
decodes each full song to 48 kHz mono s16 WAV in `winamp_clips/`, then writes
`winamp_clips/playlist.txt` as `Name|wav path`.

The Winamp panel (`winamp.blood`) loads that playlist; audio is mixed into the
show when the owner or ICEMAN plays a track. The panel window itself is owner-
only and never rendered into the broadcast stage.
"""
import argparse
import os
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'winamp.txt'
OUT_DIR = ROOT / 'winamp_clips'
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


def parse_winamp(raw):
    out = []
    for line in raw.splitlines():
        l = line.strip()
        if not l or l.startswith('#'):
            continue
        parts = [p.strip() for p in l.split('|')]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            continue
        out.append({'name': parts[0], 'source': parts[1]})
    return out


def decode_to_wav(src, dst):
    tmp = dst.with_suffix('.tmp.wav')
    proc = subprocess.run(
        ['ffmpeg', '-y', '-v', 'error', '-i', str(src), '-ac', '1',
         '-ar', str(SAMPLE_RATE), '-c:a', 'pcm_s16le', str(tmp)],
        capture_output=True,
    )
    if proc.returncode != 0 or not tmp.exists() or tmp.stat().st_size <= 44:
        try:
            tmp.unlink()
        except OSError:
            pass
        return False
    tmp.replace(dst)
    return True


def main():
    ap = argparse.ArgumentParser(description='Prepare the Winamp player playlist from winamp.txt')
    ap.add_argument('--config', default=str(CONFIG))
    ap.add_argument('--out-dir', default=str(OUT_DIR))
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    cfg_path = Path(args.config)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not cfg_path.exists():
        log(f'winamp_prep: no {cfg_path} — nothing to do')
        return 0
    entries = parse_winamp(cfg_path.read_text(errors='replace'))
    playlist_lines = []
    for e in entries:
        src = Path(e['source']) if os.path.isabs(e['source']) else (ROOT / e['source'])
        if not src.exists():
            log(f'winamp_prep: MISSING source {src}')
            continue
        out_wav = out_dir / f"{slug(e['name'])}.wav"
        if not args.force and out_wav.exists() and out_wav.stat().st_mtime >= src.stat().st_mtime:
            log(f'winamp_prep: cached {out_wav.name} ({e["name"]})')
        elif not decode_to_wav(src, out_wav):
            log(f'winamp_prep: decode failed for {src}')
            continue
        else:
            log(f'winamp_prep: decoded {out_wav.name} ({e["name"]})')
        playlist_lines.append(f"{e['name']}|winamp_clips/{out_wav.name}")
    PLAYLIST.write_text('\n'.join(playlist_lines) + ('\n' if playlist_lines else ''))
    log(f'winamp_prep: wrote {len(playlist_lines)} track(s) to {PLAYLIST}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
