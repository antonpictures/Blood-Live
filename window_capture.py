#!/usr/bin/env python3
"""Window -> Blood Live gameplay panel.

Grabs one window (or a screen region) and streams it into the stage's game panel
as 800x520 RGBA frames, through a FIFO that Blood Live reads like any other
camera/panel source.

Why region capture instead of a game API: it needs only macOS Screen Recording
permission, works for the Path of Exile 2 launcher, the game itself, and a
browser tab's window alike, and it never touches the game's memory or protocol.

Usage
  python3 window_capture.py --app "Path of Exile 2"      # follow that window
  python3 window_capture.py --app "Google Chrome"
  python3 window_capture.py --region 240,40,720,460      # explicit points
  python3 window_capture.py --app "Path of Exile 2" --fps 8
  python3 window_capture.py --out /tmp/test.mp4 --seconds 3   # file test, no FIFO

The first run needs: System Settings > Privacy & Security > Screen Recording
for the app running this (Terminal). Frames are scaled to fit 800x520 and
letterboxed, so a 16:9 window fills the panel without distortion.
"""
import argparse
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FIFO = '/tmp/blood-live-game.fifo'
GW, GH = 800, 520
HERE = Path(__file__).resolve().parent
SCK = HERE / 'bin' / 'screencap'
FFMPEG = '/opt/homebrew/bin/ffmpeg' if Path('/opt/homebrew/bin/ffmpeg').exists() else 'ffmpeg'


def capture_size(dev):
    """(w, h) of the avfoundation screen capture, from one thrown-away frame."""
    try:
        out = subprocess.run([FFMPEG, '-hide_banner', '-f', 'avfoundation',
                              '-framerate', '5', '-i', dev, '-frames:v', '1',
                              '-f', 'null', '-'], capture_output=True, text=True,
                             timeout=20).stderr
    except Exception:
        return None
    m = re.search(r'(\d{3,5})x(\d{3,5})', out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def crop_filter(box, size):
    """crop=<window rect in pixels> for a Retina capture; None when unusable."""
    if not box or not size:
        return None
    x, y, w, h = box
    cw, ch = size
    scale = 2.0 if cw >= 2400 else 1.0      # Retina backing scale of the capture
    cx, cy = int(x * scale), int(y * scale)
    cwd, chd = int(w * scale), int(h * scale)
    # never crop outside the capture, never a sliver
    if cx < 0 or cy < 0 or cwd < 160 or chd < 120:
        return None
    if cx + cwd > cw:
        cwd = cw - cx
    if cy + chd > ch:
        chd = ch - cy
    if cwd < 160 or chd < 120:
        return None
    return f'crop={cwd}:{chd}:{cx}:{cy}'


def screen_device():
    """avfoundation index of the first display ("Capture screen 0")."""
    try:
        out = subprocess.run([FFMPEG, '-hide_banner', '-f', 'avfoundation',
                              '-list_devices', 'true', '-i', ''], capture_output=True,
                             text=True, timeout=15).stderr
    except Exception:
        return None
    m = re.search(r'\[(\d+)\]\s+Capture screen 0', out)
    return m.group(1) if m else None


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def window_bounds(app):
    """(x, y, w, h) in screen points for the app's front window, or None."""
    script = f'''
tell application "System Events"
  if not (exists process "{app}") then return "NOAPP"
  tell process "{app}"
    if (count of windows) is 0 then return "NOWIN"
    set p to position of window 1
    set s to size of window 1
    return (item 1 of p as string) & "," & (item 2 of p as string) & "," & (item 1 of s as string) & "," & (item 2 of s as string)
  end tell
end tell'''
    try:
        out = subprocess.run(['osascript', '-e', script], capture_output=True,
                             text=True, timeout=10).stdout.strip()
    except Exception as e:
        log(f'bounds error: {type(e).__name__}')
        return None
    if out in ('NOAPP', 'NOWIN', ''):
        return None
    try:
        x, y, w, h = [int(float(v)) for v in out.split(',')]
    except Exception:
        return None
    if w < 40 or h < 40:
        return None
    return x, y, w, h


def ffmpeg_cmd(fps):
    return [
        'ffmpeg', '-hide_banner', '-nostats', '-loglevel', 'error',
        '-f', 'image2pipe', '-framerate', str(fps), '-i', 'pipe:0',
        '-vf', (f'scale={GW}:{GH}:force_original_aspect_ratio=decrease:flags=bilinear,'
                f'pad={GW}:{GH}:(ow-iw)/2:(oh-ih)/2:color=0x0a0a12'),
        '-pix_fmt', 'rgba', '-f', 'rawvideo', 'pipe:1',
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--app', default='')
    ap.add_argument('--app-file', default='')
    ap.add_argument('--region', default='')
    ap.add_argument('--fps', type=int, default=6)
    ap.add_argument('--out', default=FIFO)
    ap.add_argument('--seconds', type=float, default=0.0)
    ap.add_argument('--tmpdir', default='')
    ap.add_argument('--engine', choices=['auto', 'avf', 'sck', 'shot'], default='auto')
    ap.add_argument('--display', default='')
    args = ap.parse_args()

    app_file = Path(args.app_file) if args.app_file else None
    if not args.app and not args.region and app_file is None:
        print('need --app or --region', file=sys.stderr)
        return 2

    # Output: FIFO for the live stage, or a plain file for a test clip.
    # Tell Blood Live a producer is alive (it cannot lstat a FIFO).
    flag = Path('/tmp/blood-live-game-live.txt')
    if str(Path(args.out)) == FIFO:
        try:
            flag.write_text(f'live {os.getpid()} {int(time.time())}\n')
        except Exception:
            pass

    out = Path(args.out)
    if str(out) == FIFO:
        if os.path.exists(FIFO) and not stat.S_ISFIFO(os.stat(FIFO).st_mode):
            os.unlink(FIFO)
        if not os.path.exists(FIFO):
            os.mkfifo(FIFO)
        sink = open(out, 'wb', buffering=0)
        log(f'fifo ready {out}')
    else:
        sink = open(out, 'wb', buffering=0)

    engine = args.engine
    if engine == 'auto':
        # Windowed app: ScreenCaptureKit follows the window (any display, clean
        # crop). Fullscreen games refuse it, so `--engine avf` is the fallback for
        # those; the supervisor below switches over if the stream is refused.
        engine = 'sck' if (SCK.exists() and os.access(SCK, os.X_OK)) else 'avf'
    tmpdir = Path(args.tmpdir or tempfile.mkdtemp(prefix='windowcap.'))
    shot = tmpdir / 'shot.bmp'

    stop = {'v': False}

    def bye(*_a):
        stop['v'] = True
    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)

    if engine == 'avf':
        # ffmpeg's screen input still captures what ScreenCaptureKit refuses:
        # a game in fullscreen with exclusive/scanout presentation. Whole display,
        # scaled and letterboxed into the panel — for a fullscreen game that is
        # exactly the game, HUD included.
        dev = args.display or screen_device()
        if not dev:
            log('no avfoundation screen device found (grant Screen Recording)')
            return 2
        size = capture_size(dev)
        log(f'engine: avfoundation screen [{dev}] {size}, panel {GW}x{GH} @ {args.fps} fps')
        last_box = None
        while not stop['v']:
            target = args.app
            if app_file is not None:
                try:
                    lines = [l.strip() for l in app_file.read_text().splitlines() if l.strip()]
                    target = lines[0] if lines else ''
                except Exception:
                    target = ''
            box = window_bounds(target) if target else None
            crop = crop_filter(box, size)
            last_box = box
            vf = (crop + ',' if crop else '') + (
                f'scale={GW}:{GH}:force_original_aspect_ratio=decrease:flags=bilinear,'
                f'pad={GW}:{GH}:(ow-iw)/2:(oh-ih)/2:color=0x0a0a12')
            log(f'crop: {crop or "whole screen"}')
            cmd = [FFMPEG, '-hide_banner', '-nostats', '-loglevel', 'error',
                   '-f', 'avfoundation', '-framerate', str(args.fps),
                   '-capture_cursor', '0', '-i', dev,
                   '-vf', vf,
                   '-pix_fmt', 'rgba', '-f', 'rawvideo', 'pipe:1']
            child = subprocess.Popen(cmd, stdout=sink, stderr=subprocess.PIPE)
            while child.poll() is None and not stop['v']:
                time.sleep(1)
                nb = window_bounds(target) if target else None
                if nb != last_box:
                    # window moved/resized: re-crop on a fresh encoder
                    log('window moved — re-cropping')
                    child.terminate()
                    break
            if stop['v']:
                child.terminate()
                break
            try:
                err = (child.stderr.read() or b'').decode('utf-8', 'replace').strip().splitlines()[-1]
            except Exception:
                err = ''
            log(f'screen capture exited ({child.returncode}): {err[:120]}')
            try:
                sink.close()
            except Exception:
                pass
            time.sleep(0.5)
            if str(out) == FIFO:
                try:
                    sink = open(out, 'wb', buffering=0)
                except Exception:
                    time.sleep(1)
                    continue
        return 0

    if engine == 'sck':
        # ScreenCaptureKit: continuous window stream straight into the pipe, and
        # only frames that changed are sent — a static window costs nothing.
        log(f'engine: screencap (ScreenCaptureKit), {GW}x{GH}')
        last_app = None
        sck_failures = 0
        while not stop['v']:
            target = args.app
            if app_file is not None:
                try:
                    lines = [l.strip() for l in app_file.read_text().splitlines() if l.strip()]
                    target = lines[0] if lines else ''
                except Exception:
                    target = ''
            if not target:
                log('no window configured in game_window.txt — waiting')
                time.sleep(2)
                continue
            if target != last_app:
                log(f'capturing app: {target}')
                last_app = target
            child = subprocess.Popen([str(SCK), '--app', target, '--fps', str(args.fps)],
                                     stdout=sink, stderr=subprocess.PIPE)
            while child.poll() is None and not stop['v']:
                time.sleep(1)
            if stop['v']:
                child.terminate()
                break
            err = ''
            try:
                err = (child.stderr.read() or b'').decode('utf-8', 'replace').strip().splitlines()[-1]
            except Exception:
                pass
            log(f'screencap exited ({child.returncode}): {err[:120]}')
            if 'connection being interrupted' in err or 'no capturable window' in err:
                sck_failures += 1
                if sck_failures >= 2:
                    log('window stream refused (fullscreen game?) — switching to the screen engine')
                    cmd = [sys.executable, os.path.abspath(__file__), '--engine', 'avf',
                           '--fps', str(args.fps), '--out', str(out)]
                    if app_file is not None:
                        cmd += ['--app-file', str(app_file)]
                    elif args.app:
                        cmd += ['--app', args.app]
                    os.execv(sys.executable, cmd)
            try:
                sink.close()
            except Exception:
                pass
            time.sleep(0.5)
            if str(out) == FIFO:
                try:
                    sink = open(out, 'wb', buffering=0)
                except Exception:
                    time.sleep(1)
                    continue
        return 0

    enc = subprocess.Popen(ffmpeg_cmd(args.fps), stdin=subprocess.PIPE,
                           stdout=sink, stderr=subprocess.PIPE)
    log(f'encoder pid {enc.pid} -> {out} at {args.fps} fps')

    fixed = None
    if args.region:
        try:
            fixed = tuple(int(v) for v in args.region.split(','))
        except Exception:
            print('bad --region', file=sys.stderr)
            return 2

    started = time.monotonic()
    frames = 0
    misses = 0
    period = 1.0 / max(1, args.fps)
    next_at = time.monotonic()
    while not stop['v'] and enc.poll() is None:
        if args.seconds and time.monotonic() - started >= args.seconds:
            break
        target = args.app
        if app_file is not None:
            try:
                lines = [l.strip() for l in app_file.read_text().splitlines() if l.strip()]
                target = lines[0] if lines else ''
            except Exception:
                target = ''
        if not target and not fixed:
            log('no window configured in game_window.txt — waiting')
            time.sleep(2)
            continue
        box = fixed or window_bounds(target)
        if not box:
            misses += 1
            if misses in (1, 30, 300):
                log(f'window not found ({args.app or args.region}) — waiting')
            time.sleep(0.5)
            continue
        misses = 0
        x, y, w, h = box
        try:
            subprocess.run(['screencapture', '-x', '-t', 'bmp', '-R',
                            f'{x},{y},{w},{h}', str(shot)],
                           capture_output=True, timeout=10)
            data = shot.read_bytes()
        except Exception:
            time.sleep(0.2)
            continue
        if len(data) < 100:
            time.sleep(0.2)
            continue
        try:
            enc.stdin.write(data)
            enc.stdin.flush()
            frames += 1
        except (BrokenPipeError, ValueError):
            # The stage closed its end (station restart). Reopen the FIFO and
            # restart the encoder instead of dying — the operator keeps playing.
            log(f'reader went away after {frames} frames — reopening the panel pipe')
            try:
                enc.terminate()
                enc.wait(timeout=3)
            except Exception:
                pass
            try:
                sink.close()
            except Exception:
                pass
            time.sleep(0.5)
            if str(out) == FIFO:
                try:
                    sink = open(out, 'wb', buffering=0)
                except Exception:
                    time.sleep(1)
                    continue
            enc = subprocess.Popen(ffmpeg_cmd(args.fps), stdin=subprocess.PIPE,
                                   stdout=sink, stderr=subprocess.PIPE)
            next_at = time.monotonic()
            continue
        if frames % 60 == 0:
            log(f'{frames} frames, {frames / max(0.001, time.monotonic() - started):.1f} fps')
        next_at += period
        sleep = next_at - time.monotonic()
        if sleep > 0:
            time.sleep(sleep)
        else:
            next_at = time.monotonic()

    log(f'stopping after {frames} frames')
    try:
        if enc.stdin:
            enc.stdin.close()
    except Exception:
        pass
    try:
        enc.terminate()
        enc.wait(timeout=5)
    except Exception:
        pass
    try:
        sink.close()
    except Exception:
        pass
    if str(Path(args.out)) == FIFO:
        try:
            flag.unlink()
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
