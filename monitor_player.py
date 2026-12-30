#!/usr/bin/env python3
"""Local monitor for the host: plays Blood Live's program-minus-mic PCM (ICEMAN,
pitches, Winamp, drops) to the Mac's output (headphones) with no stream delay
and no mic echo.

Uses sounddevice/CoreAudio directly (no ffplay):
  /tmp/blood-live-monitor-ff.fifo -> External Headphones / default output
The Muse feed reads a separate FIFO (/tmp/blood-live-monitor-muse.fifo).
"""
import os
import queue
import threading
import time

import numpy as np
import sounddevice as sd

FIFO = '/tmp/blood-live-monitor-ff.fifo'
FLAG = '/tmp/iceman-monitor-on'
LOG = '/tmp/blood-live-capture/monitor.log'
RATE = 48000
CHUNK = 3200  # 1600 samples mono s16le = 33 ms (one video frame)


def flag_on():
    try:
        return open(FLAG).read().strip() == '1'
    except Exception:
        return False


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def pick_device():
    try:
        # Prefer the wired headphones if present, else the system default output.
        devs = sd.query_devices()
        for i, d in enumerate(devs):
            if d.get('max_output_channels', 0) > 0 and 'External Headphones' in d.get('name', ''):
                return i, d['name']
        out = sd.query_devices(kind='output')
        return out['index'], out['name']
    except Exception:
        return None, 'default'


def main():
    log('=== monitor player start ===')
    while flag_on():
        while flag_on() and not os.path.exists(FIFO):
            time.sleep(0.2)
        if not flag_on():
            break
        dev, name = pick_device()
        q = queue.Queue(maxsize=600)
        stop = threading.Event()

        def reader():
            try:
                fd = os.open(FIFO, os.O_RDONLY)
                try:
                    while not stop.is_set():
                        data = os.read(fd, CHUNK)
                        if not data:
                            time.sleep(0.005)
                            continue
                        try:
                            q.put_nowait(data)
                        except queue.Full:
                            pass
                finally:
                    os.close(fd)
            except Exception as e:
                log(f'reader err {type(e).__name__}: {e}')

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        try:
            with sd.RawOutputStream(samplerate=RATE, channels=1, dtype='int16', device=dev, latency='high') as stream:
                log(f'sounddevice output: {name} (dev {dev})')
                silence = np.zeros(1600, dtype=np.int16).tobytes()
                while flag_on():
                    try:
                        data = q.get(timeout=0.08)
                    except queue.Empty:
                        data = silence
                    if len(data) % 2:
                        data = data[:-1]
                    try:
                        stream.write(data)
                    except Exception as e:
                        log(f'write err {type(e).__name__}: {e}')
                        break
        except Exception as e:
            log(f'stream err {type(e).__name__}: {e}')
            time.sleep(1.0)
        finally:
            stop.set()
            try:
                t.join(timeout=0.5)
            except Exception:
                pass
        if flag_on():
            time.sleep(0.5)
    log('=== monitor player exit ===')


if __name__ == '__main__':
    main()
