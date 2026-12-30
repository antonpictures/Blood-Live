#!/usr/bin/env python3
"""caller_bridge.py — tap the TikTok LIVE Studio Multi-guest call audio into Blood Live.

Starts bin/gametap on the TikTok LIVE Studio audio process and writes:
  /tmp/blood-live-caller-chunk.pcm    latest 1600-sample mono s16le chunk (for broadcast mix)
  /tmp/blood-live-caller-stream.raw   append-only stream (for caller_caption.py)
Restarts the tap automatically when Studio restarts or the tap dies.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
GAMETAP = os.path.join(ROOT, 'bin', 'gametap')
LOG = '/tmp/blood-live-caller-tap.log'
CHUNK = '/tmp/blood-live-caller-chunk.pcm'
STREAM = '/tmp/blood-live-caller-stream.raw'


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def studio_pid():
    try:
        out = subprocess.run(['pgrep', '-f', 'TikTok LIVE Studio.app/Contents/MacOS/TikTok LIVE Studio'],
                             capture_output=True, text=True, timeout=3).stdout.strip()
        return int(out.split()[0]) if out.strip() else None
    except Exception:
        return None


def main():
    log('caller tap watcher start')
    child = None
    last_pid = None
    while True:
        try:
            pid = studio_pid()
            if pid is None:
                if child is not None:
                    try:
                        child.terminate()
                    except Exception:
                        pass
                    child = None
                    last_pid = None
                    log('Studio closed — caller tap detached')
                time.sleep(1)
                continue
            if child is None or child.poll() is not None or pid != last_pid:
                if child is not None:
                    try:
                        child.terminate()
                    except Exception:
                        pass
                try:
                    os.makedirs('/tmp', exist_ok=True)
                    if not os.path.exists(STREAM):
                        open(STREAM, 'wb').close()
                except Exception:
                    pass
                child = subprocess.Popen(
                    [GAMETAP, '--app', 'TikTok LIVE Studio', '--stream', STREAM, '--out', CHUNK],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                last_pid = pid
                log(f'caller tap start Studio pid={pid} tap={child.pid}')
            time.sleep(1)
        except Exception as e:
            log(f'loop err {type(e).__name__}: {e}')
            time.sleep(1)


if __name__ == '__main__':
    sys.exit(main())
