#!/usr/bin/env python3
"""muse_voice.py — the real Muse's voice as its own channel for Blood Live.

Captures the audio input device that carries Muse (phone on speaker next to the
Mac, or a cable into the Mac) and publishes it for Blood Live as a 48 kHz mono
s16le 1600-sample chunk stream — the same shape as the owner's mic / game audio:

  /tmp/blood-live-muse-chunk.pcm   latest 1600-sample (3200-byte) chunk
  /tmp/blood-live-muse-stream.raw  append-only stream (muse_caption.py reads it)
  /tmp/blood-live-muse-live.txt    alive marker: "live <pid> <device>"

Blood Live reads the chunk every frame; a level gate decides when Muse has the
floor (show audio ducks, hosts pause, MUSE card + captions on screen).

Device: `muse_voice.txt` (next to this file):
    device=<name>            exact AVFoundation input name (e.g. iPhone Microphone)
Auto-pick order when unset: a name containing "iPhone" (Continuity microphone —
the phone's own mic, separate from George's MacBook mic), then "BlackHole 2ch",
then "External Microphone", then "MacBook Pro Microphone".
"""
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(ROOT, 'muse_voice.txt')
CHUNK = '/tmp/blood-live-muse-chunk.pcm'
STREAM = '/tmp/blood-live-muse-stream.raw'
LIVE = '/tmp/blood-live-muse-live.txt'
LOG = '/tmp/blood-live-muse-voice.log'
FFMPEG = '/opt/homebrew/bin/ffmpeg'
SIZE = 3200
MAX_STREAM = 16 * 1024 * 1024

PREFER = ('BlackHole 2ch', 'External Microphone')


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def audio_devices():
    try:
        out = subprocess.run([FFMPEG, '-hide_banner', '-f', 'avfoundation',
                              '-list_devices', 'true', '-i', ''],
                             capture_output=True, text=True, timeout=15).stderr
    except Exception:
        return []
    names = []
    after = False
    for line in out.splitlines():
        if 'AVFoundation audio devices' in line:
            after = True
            continue
        if after:
            m = re.search(r'\[\d+\]\s+(.*)$', line)
            if m:
                names.append(m.group(1).strip())
        elif 'AVFoundation video devices' in line:
            after = False
    return names


def configured_device():
    try:
        for line in open(CONFIG):
            line = line.strip()
            if line.startswith('device='):
                return line.split('=', 1)[1].strip()
    except FileNotFoundError:
        pass
    return 'off'


def candidate_devices(configured):
    """Devices to try in order: configured one first, then the auto preference.
    Never the iPhone microphones — Ioan does not want his phone mic captured."""
    devs = [d for d in audio_devices() if 'iphone' not in d.lower()]
    out = []
    if configured and configured != 'auto':
        for d in devs:
            if configured.lower() == d.lower() or configured.lower() in d.lower():
                out.append(d)
        if not out:
            log(f'configured device {configured!r} not found — nothing captured')
    if configured == 'auto':
        for want in PREFER:
            for d in devs:
                if want.lower() in d.lower() and d not in out:
                    out.append(d)
    return out


def main():
    import threading
    configured = configured_device()
    if configured == 'off':
        log('device=off — muse voice capture disabled')
        return 0
    cands = candidate_devices(configured)
    log(f'audio devices: {audio_devices()}')
    if not cands:
        log('no audio input device found')
        print('no audio input device', file=sys.stderr)
        return 2
    try:
        if os.path.exists(STREAM):
            os.truncate(STREAM, 0)
    except Exception:
        pass
    bad = {}
    while True:
        dev = None
        now = time.time()
        for d in cands:
            if now - bad.get(d, 0) > 30:
                dev = d
                break
        if dev is None:
            time.sleep(2)
            continue
        log(f'muse voice bridge start — device={dev!r}')
        try:
            with open(LIVE, 'w') as f:
                f.write(f'live {os.getpid()} {dev}\n')
        except Exception:
            pass
        cmd = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-nostdin',
               '-f', 'avfoundation', '-i', f':{dev}',
               '-f', 's16le', '-ac', '1', '-ar', '48000', 'pipe:1']
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 bufsize=0)
        except Exception as e:
            log(f'spawn err {e}')
            time.sleep(2)
            continue
        # Watchdog: a device that gives no audio for 5 s is dead (busy / unplugged);
        # kill it and the loop tries the next candidate.
        last = {'t': time.time()}

        def watchdog():
            while p.poll() is None:
                time.sleep(1)
                if time.time() - last['t'] > 5:
                    log(f'device {dev!r} gave no audio for 5 s — trying next')
                    try:
                        p.kill()
                    except Exception:
                        pass
                    return
        threading.Thread(target=watchdog, daemon=True).start()
        buf = bytearray()
        try:
            while True:
                data = p.stdout.read(SIZE - len(buf))
                if not data:
                    break
                last['t'] = time.time()
                buf += data
                if len(buf) >= SIZE:
                    chunk = bytes(buf[:SIZE])
                    tmp = CHUNK + '.tmp'
                    with open(tmp, 'wb') as f:
                        f.write(chunk)
                    os.replace(tmp, CHUNK)
                    try:
                        if os.path.getsize(STREAM) > MAX_STREAM:
                            os.truncate(STREAM, 0)
                        with open(STREAM, 'ab') as f:
                            f.write(chunk)
                    except Exception:
                        pass
                    del buf[:SIZE]
        except Exception as e:
            log(f'read err {e}')
        try:
            p.terminate()
        except Exception:
            pass
        if time.time() - last['t'] > 4:
            bad[dev] = time.time()
            log(f'device {dev!r} failed — trying next candidate')
        else:
            log('ffmpeg exited — restarting in 1 s')
            time.sleep(1)


if __name__ == '__main__':
    sys.exit(main())
