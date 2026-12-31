#!/usr/bin/env python3
"""caller_bridge.py — bring live human callers into Blood Live.

Two sources are tapped at once with bin/gametap:
  - TikTok LIVE Studio (Multi-guest call audio)
  - WhatsApp on the Mac (a live WhatsApp voice call, e.g. an actress guest)

The active caller's audio is mirrored into the files Blood Live reads:
  /tmp/blood-live-caller-chunk.pcm    latest 1600-sample mono s16le chunk (for broadcast mix)
  /tmp/blood-live-caller-stream.raw   append-only stream (for caller_caption.py)
Chunks from both taps are summed so a TikTok guest and a WhatsApp caller can
both be heard; captions follow whichever source is speaking loudest.
"""
import os
import re
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
GAMETAP = os.path.join(ROOT, 'bin', 'gametap')
LOG = '/tmp/blood-live-caller-tap.log'
CHUNK = '/tmp/blood-live-caller-chunk.pcm'
STREAM = '/tmp/blood-live-caller-stream.raw'
BH_CHUNK = '/tmp/blood-live-caller-bh-chunk.pcm'
BH_STREAM = '/tmp/blood-live-caller-bh-stream.raw'
BH_FLAG = '/tmp/blood-live-bh-caller-on'
# WhatsApp calls are PRIVATE by default: only captured when the operator opts in
# (`touch /tmp/blood-live-wa-tap-on`) — otherwise a phone call would be captioned
# and answered on the live stream. TikTok co-host tap is always on.
WA_FLAG = '/tmp/blood-live-wa-tap-on'

SOURCES = {
    'tiktok': {
        'pattern': 'TikTok LIVE Studio.app/Contents/MacOS/TikTok LIVE Studio',
        'chunk': '/tmp/blood-live-caller-tt-chunk.pcm',
        'stream': '/tmp/blood-live-caller-tt-stream.raw',
    },
    'whatsapp': {
        'pattern': 'WhatsApp.app/Contents/MacOS/WhatsApp',
        'chunk': '/tmp/blood-live-caller-wa-chunk.pcm',
        'stream': '/tmp/blood-live-caller-wa-stream.raw',
    },
}

running = True


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def pid_for(name):
    pat = SOURCES[name]['pattern']
    try:
        # Exact executable basename match first (avoids matching our own shell).
        exe = pat.rsplit('/', 1)[-1]
        out = subprocess.run(['pgrep', '-x', exe], capture_output=True, text=True, timeout=3).stdout.strip()
        if out:
            return int(out.split()[0])
        out = subprocess.run(['pgrep', '-f', pat], capture_output=True, text=True, timeout=3).stdout.strip()
        if out:
            return int(out.split()[0])
    except Exception:
        pass
    return None


def read_chunk(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except Exception:
        return b''


def peak_of(data):
    if len(data) < 4:
        return 0
    hi = 0
    # sample every other byte pair cheaply
    for i in range(0, len(data) - 1, 2):
        v = data[i] | (data[i + 1] << 8)
        if v >= 32768:
            v -= 65536
        if v < 0:
            v = -v
        if v > hi:
            hi = v
    return hi


def mix_chunks(a, b, n=3200):
    out = bytearray(max(len(a), len(b), n))
    for i in range(0, len(out) - 1, 2):
        va = a[i] | (a[i + 1] << 8) if i + 1 < len(a) else 0
        vb = b[i] | (b[i + 1] << 8) if i + 1 < len(b) else 0
        if va >= 32768:
            va -= 65536
        if vb >= 32768:
            vb -= 65536
        s = va + vb
        if s > 32767:
            s = 32767
        elif s < -32768:
            s = -32768
        if s < 0:
            s += 65536
        out[i] = s & 0xff
        out[i + 1] = (s >> 8) & 0xff
    return bytes(out[:n])


def bh_worker():
    """Read BlackHole 2ch input (system audio routed by the Multi-Output Device:
    TikTok LIVE Studio co-host voices) into a chunk + stream for the caller path."""
    try:
        import numpy as np
        import sounddevice as sd
    except Exception as e:
        log(f'bh worker unavailable: {e}')
        return
    device = None
    for i, d in enumerate(sd.query_devices()):
        if d['name'].strip() == 'BlackHole 2ch' and d['max_input_channels'] >= 2:
            device = i
            break
    if device is None:
        log('bh worker: no BlackHole 2ch input device')
        return
    log(f'bh worker: reading BlackHole 2ch (dev {device})')
    try:
        with open(BH_STREAM, 'wb') as _:
            pass
    except Exception:
        pass
    def cb(indata, frames, time_info, status):
        try:
            mono = indata.mean(axis=1).astype('<i2').tobytes()
            if len(mono) < 3200:
                mono = mono + b'\x00' * (3200 - len(mono))
            with open(BH_CHUNK + '.tmp', 'wb') as f:
                f.write(mono[-3200:])
            os.replace(BH_CHUNK + '.tmp', BH_CHUNK)
            with open(BH_STREAM, 'ab') as f:
                f.write(mono)
        except Exception:
            pass
    try:
        with sd.InputStream(device=device, channels=2, samplerate=48000, dtype='int16', blocksize=1600, callback=cb):
            while running:
                time.sleep(0.2)
    except Exception as e:
        log(f'bh worker err: {type(e).__name__}: {e}')


def main():
    global running
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__('running', False))
    signal.signal(signal.SIGINT, lambda *_: globals().__setitem__('running', False))
    import threading
    threading.Thread(target=bh_worker, daemon=True).start()
    log('caller tap watcher start (TikTok Multi-guest + WhatsApp + BlackHole)')
    children = {}
    last_pid = {}
    offsets = {}
    last_start = {}
    last_scan = 0.0
    active = 'whatsapp'
    os.makedirs('/tmp', exist_ok=True)
    try:
        if not os.path.exists(STREAM):
            open(STREAM, 'wb').close()
    except Exception:
        pass
    while running:
        try:
            if time.time() - last_scan >= 1.0:
                last_scan = time.time()
                for name, src in SOURCES.items():
                    if name == 'whatsapp' and not os.path.exists(WA_FLAG):
                        child = children.get(name)
                        if child is not None:
                            try:
                                child.terminate()
                            except Exception:
                                pass
                            children[name] = None
                            last_pid[name] = None
                            log('whatsapp tap off (private call — touch /tmp/blood-live-wa-tap-on to share)')
                        continue
                    pid = pid_for(name)
                    child = children.get(name)
                    if pid is None:
                        if child is not None:
                            try:
                                child.terminate()
                            except Exception:
                                pass
                            children[name] = None
                            last_pid[name] = None
                            log(f'{name} closed — caller tap detached')
                        continue
                    dead = child is None or child.poll() is not None or last_pid.get(name) != pid
                    if dead and child is not None and child.poll() is not None and time.time() - last_start.get(name, 100.0) < 6.0:
                        dead = False
                    if dead:
                        if child is not None:
                            try:
                                child.terminate()
                            except Exception:
                                pass
                        try:
                            if not os.path.exists(src['stream']):
                                open(src['stream'], 'wb').close()
                        except Exception:
                            pass
                        if name == 'tiktok':
                            args = [GAMETAP, '--app', 'TikTok LIVE Studio', '--stream', src['stream'], '--out', src['chunk']]
                        else:
                            args = [GAMETAP, '--pid', str(pid), '--stream', src['stream'], '--out', src['chunk']]
                        c = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        children[name] = c
                        last_pid[name] = pid
                        last_start[name] = time.time()
                        offsets[name] = 0
                        log(f'{name} tap start pid={pid} tap={c.pid}')

            tchunk = read_chunk(SOURCES['tiktok']['chunk'])
            wchunk = read_chunk(SOURCES['whatsapp']['chunk']) if os.path.exists(WA_FLAG) else b''
            bh_on = os.path.exists(BH_FLAG)
            bchunk = read_chunk(BH_CHUNK) if bh_on else b''
            pt = peak_of(tchunk)
            pw = peak_of(wchunk)
            pb = peak_of(bchunk)
            # Caption source follows whichever line is speaking; stay on the last
            # active source through short pauses.
            if pb > 120 and pb >= pt and pb >= pw:
                active = 'bh'
            elif pw > 120 and pw >= pt and pw >= pb:
                active = 'whatsapp'
            elif pt > 120 and pt > pw and pt > pb:
                active = 'tiktok'

            mixed = mix_chunks(mix_chunks(wchunk, tchunk), bchunk) if bh_on else mix_chunks(wchunk, tchunk)
            try:
                tmp = CHUNK + '.tmp'
                with open(tmp, 'wb') as f:
                    f.write(mixed)
                os.replace(tmp, CHUNK)
            except Exception:
                pass

            # Never caption the station's own program feed: if the BlackHole route is
            # off, don't keep an old 'bh' selection alive (that made hosts answer their
            # own lines from BlackHole and produced random-language gibberish).
            if active == 'bh' and not bh_on:
                active = 'tiktok'
            # Mirror the active source's newest raw audio into the caption stream.
            src = ({'stream': BH_STREAM} if active == 'bh' else SOURCES[active])
            try:
                size = os.path.getsize(src['stream'])
                off = offsets.get(active, 0)
                if size < off:
                    off = 0
                if size > off:
                    with open(src['stream'], 'rb') as f:
                        f.seek(off)
                        data = f.read(min(size - off, 8 * 1024 * 1024))
                    offsets[active] = off + len(data)
                    if data:
                        with open(STREAM, 'ab') as f:
                            f.write(data)
            except Exception:
                pass
            time.sleep(0.02)
        except Exception as e:
            log(f'loop err {type(e).__name__}: {e}')
            time.sleep(0.2)
    for c in children.values():
        if c is not None:
            try:
                c.terminate()
            except Exception:
                pass


if __name__ == '__main__':
    sys.exit(main())
