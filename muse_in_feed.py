#!/usr/bin/env python3
"""muse_in_feed.py — feed Blood Live's program audio INTO the Muse app.

Reads the local monitor FIFO (program audio minus George's mic: ICEMAN, pitch
lines and drops) and plays it into the BlackHole 2ch OUTPUT device. With the
Mac's default INPUT set to BlackHole 2ch (System Settings > Sound > Input),
the Muse desktop call hears Blood Live clean — no room mic, no echo.

Ioan's one step: set Input to "BlackHole 2ch".
"""
import os
import sys
import time

FIFO = os.environ.get('BLOOD_LIVE_MONITOR_FIFO', '/tmp/blood-live-monitor.fifo')
LOG = '/tmp/blood-live-muse-in.log'
OUT_DEV = os.environ.get('BLOOD_MUSE_OUT_DEVICE', 'BlackHole 2ch')
SAMPLE_RATE = 48000
CHUNK = 1600  # samples (one 1/30 s frame) at 48 kHz mono s16le


def log(m):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {m}\n")
    except Exception:
        pass


def main():
    import numpy as np
    import sounddevice as sd
    try:
        idx = [i for i, d in enumerate(sd.query_devices()) if d['name'] == OUT_DEV][0]
    except Exception:
        log(f'output device {OUT_DEV!r} not found — not feeding')
        return 2
    stream = sd.OutputStream(device=idx, channels=1, samplerate=SAMPLE_RATE, dtype='int16')
    stream.start()
    log(f'feeding {OUT_DEV!r} from {FIFO} (device {idx})')
    while True:
        try:
            if not os.path.exists(FIFO):
                time.sleep(0.2)
                continue
            with open(FIFO, 'rb') as f:
                raw = f.read(CHUNK * 2)
            if len(raw) < CHUNK * 2:
                time.sleep(0.02)
                continue
            samples = np.frombuffer(raw, dtype='<i2')
            # Also let Muse hear George: mix his live mic chunk (owner mic) into the feed.
            try:
                with open('/tmp/iceman-mic-chunk.pcm', 'rb') as mf:
                    mraw = mf.read(CHUNK * 2)
                if len(mraw) == len(raw):
                    ms = np.frombuffer(mraw, dtype='<i2')
                    mixed = samples.astype(np.int32) + ms.astype(np.int32)
                    samples = np.clip(mixed, -32768, 32767).astype(np.int16)
            except Exception:
                pass
            stream.write(samples.reshape(-1, 1))
        except Exception as e:
            log(f'loop err {type(e).__name__}: {e}')
            time.sleep(0.2)


if __name__ == '__main__':
    sys.exit(main())
