#!/usr/bin/env python3
"""muse_win_cap.py — put the real Muse window inside the show.

Streams the Muse.app window with ScreenCaptureKit (bin/screencap --app Muse,
800x520 RGBA at 15 fps) and keeps the latest frame in /tmp/blood-live-muse-win.raw.
While the Muse channel has the floor, Blood Live shows that frame in the stage
panel (the same slot as the game) — she is on stage, not a desktop widget.
"""
import os
import subprocess
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
SCK = os.path.join(ROOT, 'bin', 'screencap')
OUT = '/tmp/blood-live-muse-win.raw'
LOG = '/tmp/blood-live-muse-win.log'
FRAME = 800 * 520 * 4


def log(m):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {m}\n")
    except Exception:
        pass


def muse_pid():
    try:
        out = subprocess.run(['pgrep', '-x', 'Muse'], capture_output=True, text=True, timeout=3).stdout.strip()
        return out.split()[0] if out.strip() else None
    except Exception:
        return None


def main():
    log('muse window capture start')
    while True:
        if not muse_pid():
            try:
                if os.path.exists(OUT):
                    os.remove(OUT)
            except Exception:
                pass
            time.sleep(1)
            continue
        try:
            p = subprocess.Popen([SCK, '--title', 'AmbientPanel', '--fps', '15'], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, bufsize=0)
        except Exception as e:
            log(f'spawn err {e}')
            time.sleep(2)
            continue
        buf = bytearray()
        try:
            while True:
                d = p.stdout.read(FRAME - len(buf))
                if not d:
                    break
                buf += d
                if len(buf) >= FRAME:
                    tmp = OUT + '.tmp'
                    with open(tmp, 'wb') as f:
                        f.write(bytes(buf[:FRAME]))
                    os.replace(tmp, OUT)
                    del buf[:FRAME]
        except Exception as e:
            log(f'read err {e}')
        try:
            p.terminate()
        except Exception:
            pass
        time.sleep(1)


if __name__ == '__main__':
    main()
