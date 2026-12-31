#!/usr/bin/env python3
"""panel_vision.py — what is on the shared stage panel, read LOCALLY by Mirage.

Zero cloud vision: every few seconds this captures the window named in
game_window.txt (the same window window_capture.py puts on the stage), measures a
tiny 32x20 grayscale change signature, and ONLY when the picture has actually
changed runs the local 51M-param Mirage vision model (bin/mirage, Cactus engine,
no network, no API key, no tokens) on it. The compact Mirage reading is reduced
to one short line and written atomically to /tmp/blood-live-panel-vision.txt for
Blood Live to put in the hosts' context.

Disable with panel_vision.txt containing `off`.
Mirage is a small model: good at big on-screen text / rough scene, weak on fine
detail and fast video. It is a hint, never an invented full description.
"""
import json
import os
import re
import subprocess
import sys
import time

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(ROOT, 'bin', 'mirage')
GW = os.path.join(ROOT, 'game_window.txt')
WID_F = '/tmp/blood-live-panel-wid.txt'
OUT = '/tmp/blood-live-panel-vision.txt'
LOG = '/tmp/blood-live-panel-vision.log'
DISABLE = os.path.join(ROOT, 'panel_vision.txt')

HOME = os.path.expanduser('~')
CFG_MODELS = os.path.join(HOME, '.config', 'blood-live', 'models', 'mirage')
CFG_ENGINE = os.path.join(HOME, '.config', 'blood-live', 'engine', 'cactus')
CACHE_MODELS = os.path.join(HOME, '.cache', 'cactus', 'models', 'mirage')
CACHE_ENGINE = os.path.join(HOME, '.cache', 'cactus', 'engine')

DIFF_THRESHOLD = float(os.environ.get('BLOOD_PANEL_VISION_DIFF', '0.06'))
MIN_INTERVAL = float(os.environ.get('BLOOD_PANEL_VISION_INTERVAL', '4.0'))
MAX_LINE = 280


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def disabled():
    try:
        if os.path.exists(DISABLE):
            return 'off' in open(DISABLE).read().strip().lower()
    except Exception:
        pass
    return False


def _quartz():
    try:
        import Quartz
        return Quartz
    except Exception:
        return None


def _first_dir(base):
    try:
        for name in os.listdir(base):
            p = os.path.join(base, name)
            if os.path.isdir(p):
                return p
    except Exception:
        pass
    return None


def mirage_env():
    env = os.environ.copy()
    # config copy first, then the Cactus cache (same order as the Rust source)
    for base, name, envvar in ((CFG_ENGINE, 'libcactus.dylib', 'ALICE_MIRAGE_LIB'),
                               (CACHE_ENGINE, 'libcactus.dylib', 'CACTUS_LIB_PATH')):
        d = _first_dir(base)
        if d:
            d2 = _first_dir(d)
            if d2:
                cand = os.path.join(d2, name)
                if os.path.exists(cand):
                    env[envvar] = cand
                    break
    for base in (CFG_MODELS, CACHE_MODELS):
        d = _first_dir(base)
        if d:
            cand = os.path.join(d, 'mirage.cact')
            if os.path.exists(cand):
                env['ALICE_MIRAGE_WEIGHTS'] = cand
                break
    return env


def target():
    try:
        app = open(GW).readline().strip()
    except Exception:
        app = ''
    try:
        wid = int(open(WID_F).read().strip())
    except Exception:
        wid = 0
    return app, wid


def resolve_window(Q, app, preferred):
    try:
        ws = Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionAll | Q.kCGWindowListExcludeDesktopElements,
            Q.kCGNullWindowID)
    except Exception:
        return None
    if preferred:
        for w in ws:
            if int(w.get('kCGWindowNumber', 0)) == preferred and int(w.get('kCGWindowLayer', 0)) == 0:
                b = w.get('kCGWindowBounds') or {}
                if int(b.get('Width', 0)) >= 160 and int(b.get('Height', 0)) >= 120:
                    return preferred
    best = None
    for w in ws:
        if str(w.get('kCGWindowOwnerName', '')) != app:
            continue
        if int(w.get('kCGWindowLayer', 0)) != 0:
            continue
        b = w.get('kCGWindowBounds') or {}
        ww, hh = int(b.get('Width', 0)), int(b.get('Height', 0))
        if ww < 160 or hh < 120:
            continue
        area = ww * hh
        if best is None or area > best[0]:
            best = (area, int(w.get('kCGWindowNumber', 0)))
    return best[1] if best and best[1] > 0 else None


def grab(Q, wid):
    try:
        im = Q.CGWindowListCreateImage(
            Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, wid,
            Q.kCGWindowImageBoundsIgnoreFraming)
    except Exception:
        return None
    if im is None:
        return None
    w = Q.CGImageGetWidth(im)
    h = Q.CGImageGetHeight(im)
    bpr = Q.CGImageGetBytesPerRow(im)
    if w <= 0 or h <= 0 or bpr < w * 4:
        return None
    data = Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(im))
    try:
        img = Image.frombuffer('RGBA', (w, h), bytes(data), 'raw', 'BGRA', bpr, 1).convert('RGB')
    except Exception:
        return None
    return img


def signature(img):
    g = np.asarray(img.convert('L').resize((32, 20)), dtype=np.float32) / 255.0
    return g


def run_mirage(png_bytes):
    if not os.path.exists(BIN):
        return None
    try:
        r = subprocess.run([BIN, 'read', '--compact'], input=png_bytes,
                           capture_output=True, timeout=20, env=mirage_env())
    except Exception:
        return None
    out = (r.stdout or b'').decode('utf-8', 'replace').strip()
    if not out:
        return None
    try:
        outer = json.loads(out)
    except Exception:
        return None
    if not outer.get('ok'):
        return None
    return outer


def summarize(outer):
    """Mirage compact JSON -> one short factual line (<= MAX_LINE chars)."""
    quality = str(outer.get('quality') or '').strip()
    raw = outer.get('text')
    scene_bits = []
    texts = []
    try:
        inner = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        inner = None
    if isinstance(inner, dict):
        sc = inner.get('scene')
        if isinstance(sc, dict):
            for k in ('setting', 'style', 'background'):
                v = sc.get(k)
                if isinstance(v, str) and v.strip() and v.strip().lower() not in ('black',):
                    scene_bits.append(v.strip())
            if not scene_bits and sc:
                for v in sc.values():
                    if isinstance(v, str) and v.strip() and v.strip().lower() not in ('black', 'screenshot'):
                        scene_bits.append(v.strip())
        for ent in inner.get('text') or []:
            if isinstance(ent, dict):
                s = str(ent.get('string') or '').strip()
                if len(s) >= 2 and s.lower() not in [t.lower() for t in texts]:
                    texts.append(s)
    elif isinstance(raw, str) and raw.strip():
        texts.append(raw.strip()[:120])
    parts = []
    if scene_bits:
        parts.append('Scene: ' + ', '.join(dict.fromkeys(scene_bits))[:70])
    if texts:
        parts.append('On-screen text: ' + ' | '.join(texts[:8])[:150])
    if quality:
        parts.append('Picture: ' + quality[:40])
    line = '. '.join(parts).strip()
    line = re.sub(r'\s+', ' ', line)
    if len(line) > MAX_LINE:
        line = line[:MAX_LINE - 1].rsplit(' ', 1)[0] + '…'
    return line


def write_atomic(path, text):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write(text)
    os.replace(tmp, path)


def main():
    Q = _quartz()
    if Q is None:
        log('Quartz unavailable — panel vision off')
        return 1
    if not os.path.exists(BIN):
        log('bin/mirage missing — panel vision off')
        return 1
    log('=== panel vision start (local Mirage, zero cloud) ===')
    last_sig = None
    last_target = None
    last_read = 0.0
    last_line = ''
    while True:
        try:
            if disabled():
                time.sleep(2.0)
                continue
            app, pref_wid = target()
            if not app:
                time.sleep(1.0)
                continue
            wid = resolve_window(Q, app, pref_wid)
            if not wid:
                time.sleep(1.0)
                continue
            if (app, wid) != last_target:
                last_target = (app, wid)
                last_sig = None
                last_line = ''
            now = time.time()
            # grab at most every 1s; run Mirage only on a real picture change
            img = grab(Q, wid)
            if img is None:
                time.sleep(1.0)
                continue
            sig = signature(img)
            diff = 1.0 if last_sig is None else float(np.mean(np.abs(sig - last_sig)))
            if last_sig is None or (diff >= DIFF_THRESHOLD and now - last_read >= MIN_INTERVAL):
                # encode PNG
                import io
                buf = io.BytesIO()
                img.save(buf, format='PNG')
                outer = run_mirage(buf.getvalue())
                last_sig = sig
                last_read = time.time()
                if outer:
                    line = summarize(outer)
                    if line and line != last_line:
                        last_line = line
                        write_atomic(OUT, line + '\n')
                        log(f"[panel] sees ({app}): {line}")
                else:
                    log(f"[panel] mirage returned nothing ({app})")
            time.sleep(1.0)
        except Exception as e:
            log(f'loop error {type(e).__name__}: {str(e)[:120]}')
            time.sleep(1.0)


if __name__ == '__main__':
    sys.exit(main())
