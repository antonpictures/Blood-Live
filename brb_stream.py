#!/usr/bin/env python3
"""BRB standby stream: keeps the networks alive with the "WILL BE RIGHT BACK" board.

Use this while Blood Live is restarting or between shows. It pushes the static board
(`assets/brb_board.png`) plus silent audio to whichever targets are configured, using
one ffmpeg tee encode. It is intentionally opt-in: never run it at the same time as
Blood Live (two publishers on the same target will fight).

  python3 brb_stream.py                  # all configured targets, until stopped
  python3 brb_stream.py --test out.flv 3 # 3-second local test, no network

Targets come from the same files Blood Live uses:
  stream_url.txt            (TikTok, last captured URL)
  stream_url_youtube.txt
  stream_url_kick.txt
  stream_url_twitch.txt
"""
import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOARD = ROOT / 'assets' / 'brb_board.png'
LOG = Path('/tmp/blood-live-brb.log')
TARGET_FILES = [
    ('tiktok', 'stream_url.txt'),
    ('youtube', 'stream_url_youtube.txt'),
    ('kick', 'stream_url_kick.txt'),
    ('twitch', 'stream_url_twitch.txt'),
]
FFMPEG = '/opt/homebrew/bin/ffmpeg'


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def read_target(name, filename):
    p = ROOT / filename
    try:
        text = p.read_text(errors='replace').strip()
    except Exception:
        return ''
    if not text:
        return ''
    if name == 'twitch' and '://' not in text:
        text = 'rtmps://live.twitch.tv:443/app/' + text
    return text if text.startswith(('rtmp://', 'rtmps://')) else ''


def collect_targets():
    out = []
    for name, filename in TARGET_FILES:
        url = read_target(name, filename)
        if url and url not in out:
            out.append(url)
            log(f'target {name}: {url.split("?")[0][:55]}…')
    return out


def build_cmd(targets, test_path='', seconds=0):
    cmd = [FFMPEG, '-hide_banner', '-nostats', '-loglevel', 'error', '-y',
           '-loop', '1', '-framerate', '30', '-i', str(BOARD),
           '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono']
    if seconds:
        cmd += ['-t', str(seconds)]
    cmd += ['-c:v', 'h264_videotoolbox', '-pix_fmt', 'yuv420p',
            '-b:v', '2500k', '-maxrate', '3000k', '-bufsize', '5000k', '-g', '60',
            '-c:a', 'aac', '-b:a', '96k', '-ar', '48000']
    if test_path:
        cmd += ['-f', 'flv', test_path]
    else:
        spec = '|'.join(f'[f=flv:onfail=ignore]{u}' for u in targets)
        cmd += ['-f', 'tee', spec]
    return cmd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--test', metavar='OUT.flv', default='')
    ap.add_argument('seconds', nargs='?', type=int, default=0)
    args = ap.parse_args()

    if not BOARD.exists():
        sys.exit(f'BRB board missing: {BOARD}')
    if args.test:
        cmd = build_cmd([], args.test, args.seconds or 5)
    else:
        targets = collect_targets()
        if not targets:
            sys.exit('No RTMP targets configured (stream_url*.txt).')
        log('starting BRB standby for ' + ', '.join(t.split(":")[0] for t in targets))
        cmd = build_cmd(targets)

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

    stopping = {'v': False}

    def stop(_sig, _frm):
        stopping['v'] = True
        try:
            proc.terminate()
        except Exception:
            pass

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    try:
        _, err = proc.communicate()
    except KeyboardInterrupt:
        stop(None, None)
        _, err = proc.communicate()
    if args.test:
        if proc.returncode == 0:
            print(f'BRB test written: {args.test}')
        else:
            print('BRB test failed:', (err or '')[-800:])
            sys.exit(1)
    else:
        log(f'ffmpeg exit {proc.returncode}: {(err or "")[-300:]}')


if __name__ == '__main__':
    main()
