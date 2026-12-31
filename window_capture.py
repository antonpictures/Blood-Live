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
import json
import os
import importlib
import re
import signal
import stat
import subprocess
import sys
import tempfile
import threading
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


def screens():
    """Display geometry in points, from the ScreenCaptureKit helper."""
    try:
        out = subprocess.run([str(SCK), '--screens'], capture_output=True, text=True, timeout=10).stdout
        return json.loads(out)
    except Exception:
        return []


def pick_screen(box, all_screens):
    cx, cy = box[0] + box[2] / 2.0, box[1] + box[3] / 2.0
    for sc in all_screens:
        if sc['x'] <= cx <= sc['x'] + sc['w'] and sc['y'] <= cy <= sc['y'] + sc['h']:
            return sc
    return all_screens[0] if all_screens else None


# The game window's System Events frame includes ~12% dead strip below the
# picture (the wallpaper shows there), so the crop stops a little earlier.
CONTENT_H = 0.875


def crop_fraction(box, screen):
    """crop=iw*W:ih*H:iw*X:ih*Y for the window inside its display."""
    if not box or not screen:
        return None
    x, y, w, h = box
    h = int(h * CONTENT_H)
    sw, sh = float(screen['w']), float(screen['h'])
    if sw <= 0 or sh <= 0 or w < 120 or h < 90:
        return None
    fx = max(0.0, (x - screen['x']) / sw)
    fy = max(0.0, (y - screen['y']) / sh)
    fw = min(1.0 - fx, w / sw)
    fh = min(1.0 - fy, h / sh)
    if fw <= 0.05 or fh <= 0.05:
        return None
    return f"crop=iw*{fw:.4f}:ih*{fh:.4f}:iw*{fx:.4f}:ih*{fy:.4f}"


def crop_filter(box, size, screen=None):
    """crop=<window rect in capture pixels>; None when unusable."""
    if not box or not size:
        return None
    x, y, w, h = box
    cw, ch = size
    if screen:
        ox, oy, sw = screen['x'], screen['y'], screen['w']
        scale = (cw / sw) if sw else 2.0
        x, y = x - ox, y - oy
    else:
        scale = 2.0 if cw >= 2400 else 1.0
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


def avf_device_for(screen, idx_map):
    """Pick the avfoundation device for this display (Capture screen N)."""
    try:
        want = int(screen.get('i', 0))
        return idx_map.get(want) or idx_map.get(0)
    except Exception:
        return None


def _list_capture_screens():
    """{n: device_index} for every "Capture screen N" in the avfoundation list."""
    try:
        out = subprocess.run([FFMPEG, '-hide_banner', '-f', 'avfoundation',
                              '-list_devices', 'true', '-i', ''], capture_output=True,
                             text=True, timeout=15).stderr
    except Exception:
        return {}
    found = {}
    for m in re.finditer(r'\[(\d+)\]\s+Capture screen (\d+)', out):
        found[int(m.group(2))] = m.group(1)
    return found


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



SHARE_CMD = Path('/tmp/blood-live-share-cmd')


def cg_load():
    """Quartz (PyObjC) for occlusion-independent window capture. None if absent."""
    try:
        import Quartz
        return Quartz
    except Exception:
        return None


PANEL_WID_F = Path('/tmp/blood-live-panel-wid.txt')


def _preferred_wid():
    try:
        v = int(PANEL_WID_F.read_text().strip())
        if v > 0:
            return v
    except Exception:
        pass
    return 0


def cg_window_id(Q, app):
    """CGWindowID of the panel's chosen window.

    Prefers the exact CGWindowID recorded by panel_sources.py (so two Chrome
    windows are distinguishable); falls back to the app's biggest on-screen
    window when that window no longer exists.
    """
    pref = _preferred_wid()
    try:
        # Include hidden/offscreen windows (OptionAll): TikTok LIVE Studio is hidden
        # in the dock during the show but its window must stay capturable.
        ws = Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionAll | Q.kCGWindowListExcludeDesktopElements,
            Q.kCGNullWindowID)
    except Exception:
        return None
    # Exact match first.
    if pref:
        for w in ws:
            if int(w.get('kCGWindowNumber', 0)) == pref:
                if int(w.get('kCGWindowLayer', 0)) == 0:
                    b = w.get('kCGWindowBounds') or {}
                    if int(b.get('Width', 0)) >= 160 and int(b.get('Height', 0)) >= 120:
                        return pref
    best = None
    for w in ws:
        if str(w.get('kCGWindowOwnerName', '')) != app:
            continue
        if int(w.get('kCGWindowLayer', 0)) != 0:
            continue
        b = w.get('kCGWindowBounds') or {}
        ww = int(b.get('Width', 0))
        hh = int(b.get('Height', 0))
        if ww < 160 or hh < 120:
            continue
        area = ww * hh
        if best is None or area > best[0]:
            best = (area, int(w.get('kCGWindowNumber', 0)))
    if best is None or best[1] <= 0:
        return None
    return best[1]


def stop_encoder_gracefully(enc, timeout=3.0):
    """Close stdin and let ffmpeg finish its last output frame before stopping.

    Killing it mid-frame leaves the fixed-size rawvideo FIFO misaligned for every
    later frame (the panel image wraps/bends), so a resize must flush cleanly.
    """
    if enc is None:
        return
    try:
        if enc.stdin is not None:
            enc.stdin.close()
    except Exception:
        pass
    try:
        enc.wait(timeout=timeout)
        return
    except Exception:
        pass
    try:
        enc.terminate()
        enc.wait(timeout=1.0)
        return
    except Exception:
        pass
    try:
        enc.kill()
        enc.wait(timeout=1.0)
    except Exception:
        pass


def cg_ffmpeg_cmd(pxw, w, h, fps):
    """Raw BGRA rows (padded to pxw) -> 800x520 RGBA panel frames."""
    vf = (f'crop={w}:{h}:0:0,'
          f'scale={GW}:{GH}:force_original_aspect_ratio=decrease:flags=bilinear,'
          f'pad={GW}:{GH}:(ow-iw)/2:(oh-ih)/2:color=0x0a0a12')
    return [FFMPEG, '-hide_banner', '-nostats', '-loglevel', 'error',
            '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{pxw}x{h}', '-i', 'pipe:0',
            '-vf', vf, '-pix_fmt', 'rgba', '-f', 'rawvideo', 'pipe:1']


def _share_watcher(stop):
    """Click SHARE in preview -> bring Chrome's front window forward for capture."""
    last = None
    try:
        if SHARE_CMD.exists():
            last = SHARE_CMD.stat().st_mtime_ns
    except Exception:
        pass
    while not stop.get('v'):
        try:
            if SHARE_CMD.exists():
                mt = SHARE_CMD.stat().st_mtime_ns
                if mt != last:
                    last = mt
                    script = (
                        'tell application "Google Chrome"\n'
                        '  if (count of windows) is 0 then make new window\n'
                        '  set miniaturized of window 1 to false\n'
                        '  set index of window 1 to 1\n'
                        '  activate\n'
                        'end tell'
                    )
                    subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True, timeout=8)
                    log('[share] Chrome front window raised for capture')
        except Exception as e:
            log(f'[share] error {type(e).__name__}: {str(e)[:80]}')
        time.sleep(0.25)

PANEL_CMD_F = Path('/tmp/blood-live-panel-cmd')


def _panel_cmd_watcher(stop):
    """Consume panel next/prev/set commands (written by Blood Live's ◀/▶ clicks)
    and forward them to panel_sources.py, which updates game_window.txt + wid file.
    window_capture re-resolves the window within ~1s."""
    last = None
    _ps = None
    last_list = 0.0
    while not stop.get('v'):
        try:
            if PANEL_CMD_F.exists():
                mt = PANEL_CMD_F.stat().st_mtime_ns
                if mt != last:
                    last = mt
                    raw = PANEL_CMD_F.read_text().strip()
                    if raw in ("next", "prev"):
                        subprocess.run([sys.executable, str(Path(__file__).resolve().parent / 'panel_sources.py'), raw],
                                       capture_output=True, timeout=8)
                    elif raw.startswith("setidx "):
                        subprocess.run([sys.executable, str(Path(__file__).resolve().parent / 'panel_sources.py'), 'setidx', raw[7:].strip()],
                                       capture_output=True, timeout=8)
                    elif raw.startswith("set "):
                        subprocess.run([sys.executable, str(Path(__file__).resolve().parent / 'panel_sources.py'), 'set', raw[4:].strip()],
                                       capture_output=True, timeout=8)
                    try:
                        PANEL_CMD_F.unlink()
                    except Exception:
                        pass
            # Keep the streaming board's source list fresh (windows open/close).
            if time.time() - last_list >= 2.0:
                last_list = time.time()
                try:
                    if _ps is None:
                        _ps = importlib.import_module('panel_sources')
                    _ps.write_list()
                except Exception:
                    _ps = None
        except Exception as e:
            log(f'[panel] cmd watcher error {type(e).__name__}: {str(e)[:80]}')
        time.sleep(0.25)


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
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--out', default=FIFO)
    ap.add_argument('--seconds', type=float, default=0.0)
    ap.add_argument('--tmpdir', default='')
    ap.add_argument('--engine', choices=['auto', 'cg', 'avf', 'sck', 'shot'], default='auto')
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
        # ScreenCaptureKit follows a window on any display but only ships frames
        # when pixels change, and macOS exposes just one screen device
        # ("Capture screen 0"). So: window on the built-in display -> ffmpeg screen
        # capture cropped to that window (continuous 24-30 fps); anywhere else ->
        # the ScreenCaptureKit window stream.
        # Browsers: Quartz window-image capture of the exact Chrome window, so
        # the YouTube video in Chrome shows in the panel even when Chrome sits
        # behind TikTok Studio / the preview (avf crops a screen rectangle and
        # would capture whatever is covering it). ScreenCaptureKit's Chrome
        # window stream drops on YouTube with 'application connection interrupted';
        # fullscreen games still need avf's display crop.
        _tgt = args.app
        if app_file is not None:
            try:
                _lines = [l.strip() for l in app_file.read_text().splitlines() if l.strip()]
                _tgt = _lines[0] if _lines else ''
            except Exception:
                _tgt = ''
        _tl = _tgt.lower()
        is_browser = any(k in _tl for k in ('chrome', 'safari', 'firefox', 'edge', 'arc', 'browser'))
        # TikTok LIVE Studio: Quartz window-image capture too — it keeps the co-host /
        # LIVE-match grid on the stage panel even when the Studio window moves displays
        # or sits behind other windows (avf screen-crop froze after a display move).
        is_studio = 'tiktok live studio' in _tl
        engine = 'cg' if (is_browser or is_studio) and cg_load() is not None else 'avf'
        log(f'engine: {engine}')
        if engine == 'avf':
            try:
                target0 = args.app
                if app_file is not None:
                    lines = [l.strip() for l in app_file.read_text().splitlines() if l.strip()]
                    target0 = lines[0] if lines else ''
                dev0 = args.display or screen_device()
                size0 = capture_size(dev0) if dev0 else None
                box0 = window_bounds(target0) if target0 else None
                if size0 and box0:
                    primary_w = size0[0] / 2.0        # Retina capture -> points
                    log('window / display geometry resolved for cropping')
            except Exception as e:
                log(f'engine probe skipped: {type(e).__name__}')
    tmpdir = Path(args.tmpdir or tempfile.mkdtemp(prefix='windowcap.'))
    shot = tmpdir / 'shot.bmp'

    stop = {'v': False}

    def bye(*_a):
        stop['v'] = True
    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    threading.Thread(target=_share_watcher, args=(stop,), daemon=True).start()
    threading.Thread(target=_panel_cmd_watcher, args=(stop,), daemon=True).start()

    if engine == 'cg':
        # Quartz window-image capture: one exact window's surface, at panel size.
        # (avf crops a screen rectangle and captures whatever covers the window;
        # ScreenCaptureKit drops Chrome/YouTube with connection interrupted.)
        Q = cg_load()
        if Q is None:
            log('cg engine needs Quartz — falling back to avfoundation screen crop')
            cmd = [sys.executable, os.path.abspath(__file__), '--engine', 'avf',
                   '--fps', str(args.fps), '--out', str(out)]
            if app_file is not None:
                cmd += ['--app-file', str(app_file)]
            elif args.app:
                cmd += ['--app', args.app]
            os.execv(sys.executable, cmd)
        log(f'engine: Quartz window image, panel {GW}x{GH} @ {args.fps} fps')
        enc = None
        enc_key = None
        wid = 0
        last_resolve = 0.0
        frames = 0
        started = time.monotonic()
        period = 1.0 / max(1, args.fps)
        next_at = time.monotonic()
        while not stop['v']:
            if args.seconds and time.monotonic() - started >= args.seconds:
                break
            target = args.app
            if app_file is not None:
                try:
                    lines = [l.strip() for l in app_file.read_text().splitlines() if l.strip()]
                    target = lines[0] if lines else ''
                except Exception:
                    target = ''
            if not target:
                if enc is not None:
                    try:
                        enc.stdin.close()
                    except Exception:
                        pass
                    try:
                        enc.terminate()
                        enc.wait(timeout=2)
                    except Exception:
                        try:
                            enc.kill()
                        except Exception:
                            pass
                    enc = None
                    enc_key = None
                log('no window configured in game_window.txt — waiting')
                time.sleep(2)
                continue
            now = time.monotonic()
            if wid == 0 or now - last_resolve >= 1.0:
                last_resolve = now
                nid = cg_window_id(Q, target)
                if nid is not None and nid != wid:
                    wid = nid
                    log(f'capturing window {wid} ({target})')
                elif nid is None:
                    wid = 0
            if wid == 0:
                log(f'window not found ({target}) — waiting')
                time.sleep(0.5)
                continue
            im = None
            try:
                im = Q.CGWindowListCreateImage(
                    Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, wid,
                    Q.kCGWindowImageBoundsIgnoreFraming)
            except Exception:
                im = None
            if im is None:
                wid = 0
                time.sleep(0.2)
                continue
            w = Q.CGImageGetWidth(im)
            h = Q.CGImageGetHeight(im)
            bpr = Q.CGImageGetBytesPerRow(im)
            pxw = bpr // 4
            if w <= 0 or h <= 0 or pxw * 4 != bpr:
                time.sleep(0.1)
                continue
            key = (wid, w, h, bpr)
            if enc is None or enc.poll() is not None or key != enc_key:
                stop_encoder_gracefully(enc, timeout=3.0)
                enc = subprocess.Popen(cg_ffmpeg_cmd(pxw, w, h, args.fps),
                                       stdin=subprocess.PIPE, stdout=sink,
                                       stderr=subprocess.PIPE)
                enc_key = key
            try:
                data = Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(im))
                enc.stdin.write(bytes(data))
                enc.stdin.flush()
                frames += 1
                if frames % 120 == 0:
                    log(f'{frames} frames, {frames / max(0.001, time.monotonic() - started):.1f} fps')
            except (BrokenPipeError, ValueError, OSError):
                # The stage closed its end (station restart). Reopen the FIFO and
                # restart the encoder instead of dying — the operator keeps playing.
                log(f'reader went away after {frames} frames — reopening the panel pipe')
                stop_encoder_gracefully(enc, timeout=2.0)
                try:
                    sink.close()
                except Exception:
                    pass
                time.sleep(0.5)
                try:
                    if str(out) == FIFO:
                        flag.write_text(f'live {os.getpid()} {int(time.time())}\n')
                    sink = open(out, 'wb', buffering=0)
                except Exception:
                    time.sleep(1)
                    continue
                enc = None
                enc_key = None
            next_at += period
            slp = next_at - time.monotonic()
            if slp > 0:
                time.sleep(slp)
            else:
                next_at = time.monotonic()
        if enc is not None:
            try:
                enc.stdin.close()
            except Exception:
                pass
            try:
                enc.wait(timeout=5)
            except Exception:
                try:
                    enc.terminate()
                    enc.wait(timeout=2)
                except Exception:
                    pass
        try:
            sink.close()
        except Exception:
            pass
        return 0

    if engine == 'avf':
        # ffmpeg's screen input still captures what ScreenCaptureKit refuses:
        # a game in fullscreen with exclusive/scanout presentation. Whole display,
        # scaled and letterboxed into the panel — for a fullscreen game that is
        # exactly the game, HUD included.
        dev = args.display or screen_device()
        if not dev:
            log('no avfoundation screen device found (grant Screen Recording)')
            return 2
        size = None
        # The display the game is on decides both the device and the crop offset.
        target0 = args.app
        if app_file is not None:
            try:
                lines = [l.strip() for l in app_file.read_text().splitlines() if l.strip()]
                target0 = lines[0] if lines else ''
            except Exception:
                target0 = ''
        probe_box = window_bounds(target0) if target0 else None
        sc = pick_screen(probe_box, screens()) if probe_box else None
        log(f'window box: {probe_box}')
        if sc is not None:
            idx_map = _list_capture_screens()
            dev = avf_device_for(sc, idx_map) or idx_map.get(0) or dev
            log(f'display {sc} -> avfoundation screen [{dev}] (map {idx_map})')
        log(f'engine: avfoundation screen [{dev}], panel {GW}x{GH} @ {args.fps} fps')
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
            # The game can be moved to another display: follow it each retry.
            sc_now = pick_screen(box, screens()) if box else None
            if sc_now is not None:
                sc = sc_now
                idx_map = _list_capture_screens()
                dev = avf_device_for(sc, idx_map) or dev
                log(f'follow window -> display {sc} -> avfoundation screen [{dev}]')
            crop = crop_fraction(box, sc) if sc else None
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
            # Never block on the stderr pipe while ffmpeg is still alive: terminate,
            # wait briefly, then kill if it ignored SIGTERM before draining stderr.
            if child.poll() is None:
                try:
                    child.terminate()
                except Exception:
                    pass
                try:
                    child.wait(timeout=1.5)
                except Exception:
                    try:
                        child.kill()
                    except Exception:
                        pass
                    try:
                        child.wait(timeout=2)
                    except Exception:
                        pass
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
