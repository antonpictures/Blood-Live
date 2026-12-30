#!/usr/bin/env python3
"""muse_win_cap.py — the floating Muse phone-call widget inside Blood Live.

Streams the Muse.app `AmbientPanel` window (the small avatar call widget:
speaker / mic / hangup) into /tmp/blood-live-muse-win.raw as 800x520 RGBA frames.
ScreenCaptureKit refuses that window ("application connection interrupted"), so
it is captured as a screen region: the display it sits on is read with ffmpeg
(avfoundation screen) and cropped to the widget's rectangle.
"""
import json
import os
import re
import subprocess
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
FFMPEG = '/opt/homebrew/bin/ffmpeg'
SCK = os.path.join(ROOT, 'bin', 'screencap')
OUT = '/tmp/blood-live-muse-win.raw'
LOG = '/tmp/blood-live-muse-win.log'
GW, GH = 800, 520


def log(m):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {m}\n")
    except Exception:
        pass


def widget_rect():
    """(x, y, w, h) of Muse's AmbientPanel window in points, or None."""
    script = '''tell application "System Events"
  tell process "Muse"
    if not (exists window "AmbientPanel") then return "NONE"
    set w to window "AmbientPanel"
    set p to position of w
    set s to size of w
    return (item 1 of p as string) & "," & (item 2 of p as string) & "," & (item 1 of s as string) & "," & (item 2 of s as string)
  end tell
end tell'''
    try:
        out = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=8).stdout.strip()
        if not out or out == 'NONE':
            return None
        vals = [int(float(v)) for v in out.split(',')]
        return tuple(vals) if len(vals) == 4 and vals[2] > 20 and vals[3] > 20 else None
    except Exception:
        return None


def screens():
    try:
        out = subprocess.run([SCK, '--screens'], capture_output=True, text=True, timeout=8).stdout
        return json.loads(out)
    except Exception:
        return []


def pick_screen(box):
    cx, cy = box[0] + box[2] / 2.0, box[1] + box[3] / 2.0
    allsc = screens()
    for sc in allsc:
        if sc['x'] <= cx <= sc['x'] + sc['w'] and sc['y'] <= cy <= sc['y'] + sc['h']:
            return sc
    return allsc[0] if allsc else None


def screen_dev_map():
    try:
        out = subprocess.run([FFMPEG, '-hide_banner', '-f', 'avfoundation', '-list_devices', 'true', '-i', ''],
                             capture_output=True, text=True, timeout=15).stderr
    except Exception:
        return {}
    return {int(m.group(2)): m.group(1) for m in re.finditer(r'\[(\d+)\]\s+Capture screen (\d+)', out)}


def run_once(rect, sc, dev):
    fx = max(0.0, (rect[0] - sc['x']) / sc['w'])
    fy = max(0.0, (rect[1] - sc['y']) / sc['h'])
    fw = min(1.0 - fx, rect[2] / sc['w'])
    fh = min(1.0 - fy, rect[3] / sc['h'])
    if fw <= 0.01 or fh <= 0.01:
        return None
    vf = (f"crop=iw*{fw:.4f}:ih*{fh:.4f}:iw*{fx:.4f}:ih*{fy:.4f},"
          f"scale={GW}:{GH}:force_original_aspect_ratio=decrease:flags=bilinear,"
          f"pad={GW}:{GH}:(ow-iw)/2:(oh-ih)/2:color=0x14141e")
    cmd = [FFMPEG, '-hide_banner', '-nostats', '-loglevel', 'error',
           '-f', 'avfoundation', '-framerate', '15', '-i', dev,
           '-vf', vf, '-pix_fmt', 'rgba', '-f', 'rawvideo', 'pipe:1']
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)


def main():
    FRAME = GW * GH * 4
    log('muse widget capture start (screen-region)')
    while True:
        rect = widget_rect()
        if not rect:
            try:
                if os.path.exists(OUT):
                    os.remove(OUT)
            except Exception:
                pass
            time.sleep(1)
            continue
        sc = pick_screen(rect)
        dev = screen_dev_map().get(int(sc['i']) if sc else 0) if sc else None
        if not sc or not dev:
            time.sleep(1)
            continue
        p = run_once(rect, sc, dev)
        if p is None:
            time.sleep(1)
            continue
        log(f'capturing AmbientPanel {rect} on display {sc["i"]} dev {dev}')
        buf = bytearray()
        n = 0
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
                    n += 1
                    if n % 15 == 0:
                        nr = widget_rect()
                        if nr != rect:
                            break
        except Exception as e:
            log(f'read err {e}')
        try:
            p.terminate()
        except Exception:
            pass
        time.sleep(0.5)


if __name__ == '__main__':
    main()
