#!/usr/bin/env python3
"""muse_in_feed.py — feed Blood Live's program audio INTO the Muse app.

Reads the dedicated monitor FIFO (program audio minus George's mic: ICEMAN, pitch
lines and drops) and plays it into the BlackHole 2ch OUTPUT device. With the
Mac's default INPUT set to BlackHole 2ch (System Settings > Sound > Input),
the Muse desktop call hears Blood Live clean — no room mic, no echo.

Blood Live writes two independent monitor FIFOs so ffplay (Ioan's headphones)
and this feeder each get every byte:
  /tmp/blood-live-monitor-ff.fifo    -> ffplay / monitor_player.py
  /tmp/blood-live-monitor-muse.fifo  -> this process

George's live mic chunk is mixed into the Muse feed only (the headphones FIFO
stays mic-free, so Ioan never hears himself echo; Muse gets show + Ioan).
"""
import os
import sys
import time

FIFO = os.environ.get('BLOOD_LIVE_MONITOR_MUSE_FIFO', '/tmp/blood-live-monitor-muse.fifo')
LOG = '/tmp/blood-live-muse-in.log'
OUT_DEV = os.environ.get('BLOOD_MUSE_OUT_DEVICE', 'BlackHole 2ch')
MIC = os.environ.get('BLOOD_LIVE_MIC_CHUNK', '/tmp/iceman-mic-chunk.pcm')
SAMPLE_RATE = 48000
CHUNK = 1600  # samples (one 1/30 s frame) at 48 kHz mono s16le
CHUNK_BYTES = CHUNK * 2


def log(m):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {m}\n")
    except Exception:
        pass


def read_exact(f, n):
    """Read n bytes from a FIFO; None when the writer went away (EOF)."""
    buf = bytearray()
    while len(buf) < n:
        part = f.read(n - len(buf))
        if not part:
            return None
        buf += part
    return bytes(buf)


def main():
    import numpy as np
    import sounddevice as sd
    try:
        idx = [i for i, d in enumerate(sd.query_devices()) if d['name'] == OUT_DEV][0]
    except Exception:
        log(f'output device {OUT_DEV!r} not found — not feeding')
        return 2
    # Duplicate the mono show feed to both BlackHole channels so Muse captures
    # it cleanly whichever input channel its selector uses.
    stream = sd.OutputStream(device=idx, channels=2, samplerate=SAMPLE_RATE, dtype='int16')
    stream.start()
    log(f'feeding {OUT_DEV!r} from {FIFO} (device {idx})')
    while True:
        try:
            if not os.path.exists(FIFO):
                time.sleep(0.2)
                continue
            # Keep one reader attached for the whole run: closing after each chunk
            # makes the writer hit EPIPE and drops monitor frames.
            with open(FIFO, 'rb', buffering=0) as f:
                while True:
                    raw = read_exact(f, CHUNK_BYTES)
                    if raw is None:
                        log('writer closed — waiting for reopen')
                        break
                    samples = np.frombuffer(raw, dtype='<i2').astype(np.int32)
                    # Also let Muse hear George: mix his live mic chunk (owner mic) into the feed.
                    try:
                        with open(MIC, 'rb') as mf:
                            mraw = mf.read(CHUNK_BYTES)
                        if len(mraw) == CHUNK_BYTES:
                            ms = np.frombuffer(mraw, dtype='<i2').astype(np.int32)
                            samples = samples + ms
                    except Exception:
                        pass
                    samples = np.clip(samples, -32768, 32767).astype(np.int16)
                    stereo = np.repeat(samples[:, None], 2, axis=1)
                    stream.write(stereo)
            time.sleep(0.05)
        except Exception as e:
            log(f'loop err {type(e).__name__}: {e}')
            time.sleep(0.2)


if __name__ == '__main__':
    sys.exit(main())
