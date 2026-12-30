#!/usr/bin/env python3
"""muse_tap.py — keep the real Muse's voice piped into Blood Live.

No screen capture, no microphone: CoreAudio taps the Muse.app process itself and
writes its voice into the Muse channel chunk (/tmp/blood-live-muse-chunk.pcm).
If the Muse app is closed, nothing is tapped; when it opens (or reopens with a
new pid) the tap is attached again automatically.
"""
import os
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
GAMETAP = os.path.join(ROOT, 'bin', 'gametap')
OUT = '/tmp/blood-live-muse-chunk.pcm'
LOG = '/tmp/blood-live-muse-tap.log'
CHILD = None


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def muse_pid():
    try:
        out = subprocess.run(['pgrep', '-x', 'Muse'], capture_output=True, text=True, timeout=3).stdout.strip()
        pids = [int(x) for x in out.split() if x.strip().isdigit()]
        return pids[0] if pids else None
    except Exception:
        return None


def stop_child():
    global CHILD
    if CHILD is not None:
        try:
            CHILD.terminate()
            CHILD.wait(timeout=2)
        except Exception:
            try:
                CHILD.kill()
            except Exception:
                pass
        CHILD = None


def main():
    global CHILD
    signal.signal(signal.SIGTERM, lambda *a: (stop_child(), sys.exit(0)))
    cur_pid = None
    log('muse tap watcher start')
    while True:
        pid = muse_pid()
        if pid is None:
            if cur_pid is not None:
                log('Muse app closed — tap detached')
                stop_child()
                cur_pid = None
            try:
                if os.path.exists(OUT):
                    os.remove(OUT)
            except Exception:
                pass
        elif pid != cur_pid:
            stop_child()
            try:
                CHILD = subprocess.Popen([GAMETAP, '--pid', str(pid), '--out', OUT,
                                         '--stream', '/tmp/blood-live-muse-stream.raw'],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                cur_pid = pid
                log(f'tapping Muse pid {pid}')
            except Exception as e:
                log(f'spawn err {e}')
        else:
            if CHILD is not None and CHILD.poll() is not None:
                log('tap exited — restarting')
                cur_pid = None
        time.sleep(2)


if __name__ == '__main__':
    main()
