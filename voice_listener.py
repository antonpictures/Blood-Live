#!/usr/bin/env python3
"""Local owner voice -> text -> /tmp/blood-live-events.txt.

Reads the continuous MacBook Pro Microphone stream written by cam_bridge.py
(/tmp/iceman-mic-stream.raw, 48 kHz mono s16le), detects speech, transcribes it
locally with faster-whisper, and appends an admin voice event:

    <epoch_ms>|adminvoice|igeorgeanton|<text>

Only the local microphone is used, so viewers cannot send voice commands.
"""
import glob
import os
import time

import numpy as np
from scipy.signal import resample_poly
from faster_whisper import WhisperModel

MIC_STREAM = os.environ.get('ICEMAN_MIC_STREAM', '/tmp/iceman-mic-stream.raw')
EVENTS = os.environ.get('ICEMAN_EVENTS_OUT', '/tmp/blood-live-events.txt')
# Speakers mode: Blood Live writes "1" while the cast is audible through the speakers.
SPEAKING_FLAG = os.environ.get('BLOOD_LIVE_SPEAKING_FLAG', '/tmp/blood-live-cast-speaking')
_mute_cache = {'t': 0.0, 'on': False}


def cast_speaking():
    now = time.time()
    if now - _mute_cache['t'] < 0.15:
        return _mute_cache['on']
    try:
        on = open(SPEAKING_FLAG).read().strip() == '1'
    except Exception:
        on = False
    _mute_cache['t'] = now
    _mute_cache['on'] = on
    return on


def owner_handle():
    """Owner handle for owner-voice events. Defaults to igeorgeanton; a fresh
    install can set owner_handle.txt (or ICEMAN_OWNER_HANDLE) to its own name."""
    h = os.environ.get('ICEMAN_OWNER_HANDLE', '').strip()
    if h:
        return h
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'owner_handle.txt')
        v = open(p).read().strip()
        if v:
            return v
    except Exception:
        pass
    return 'igeorgeanton'


OWNER = owner_handle()
LOG = '/tmp/blood-live-capture/voice_listener.log'
THRESHOLD = float(os.environ.get('ICEMAN_VAD_THRESHOLD', '0.012'))
SAMPLE_RATE = 48000
FRAME_BYTES = 3200  # 1600 samples = 1/30 s
SILENCE_FRAMES = 26  # ~0.87 s of silence ends an utterance
MIN_SPEECH_FRAMES = 8
MAX_FRAMES = 450  # 15 s
MAX_STREAM_BYTES = 32 * 1024 * 1024
HALLUCINATIONS = {
    'thank you', 'thanks for watching', 'thank you for watching', 'you', 'bye',
    'please subscribe', 'subscribe', 'thank you so much',
}


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def load_model():
    snaps = sorted(glob.glob(os.path.expanduser('~/.cache/huggingface/hub/models--Systran--faster-whisper-base/snapshots/*')))
    for s in snaps:
        if os.path.exists(os.path.join(s, 'model.bin')):
            return WhisperModel(s, device='cpu', compute_type='int8')
    return WhisperModel('base', device='cpu', compute_type='int8')


def append_event(kind, parts):
    line = f"{int(time.time() * 1000)}|{kind}|" + '|'.join(parts) + '\n'
    with open(EVENTS, 'a') as f:
        f.write(line)
    log(line.strip()[:200])


def transcribe(model, frames):
    samples = np.concatenate(frames).astype(np.float32)
    audio16 = resample_poly(samples, 1, 3).astype(np.float32)
    segs, _ = model.transcribe(
        audio16,
        language='en',
        beam_size=1,
        vad_filter=False,
        condition_on_previous_text=False,
        initial_prompt='George Anton Live, Iceman, Dell Datacenter Evasion, Anton Suits, Bitcoin, Dario Amodei, Sam Bankman-Fried.',
    )
    parts = []
    for s in segs:
        if getattr(s, 'no_speech_prob', 0.0) < 0.65:
            t = (s.text or '').strip()
            if t:
                parts.append(t)
    text = ' '.join(parts).strip()
    low = text.lower().strip(' .,!?')
    if not text or low in HALLUCINATIONS:
        return ''
    return text


def main():
    model = load_model()
    offset = os.path.getsize(MIC_STREAM) if os.path.exists(MIC_STREAM) else 0
    log(f"=== voice listener start (offset {offset}) ===")
    carry = b''
    pre = []
    utter = []
    in_speech = False
    speech_frames = 0
    silence_frames = 0

    while True:
        try:
            if not os.path.exists(MIC_STREAM):
                time.sleep(0.05)
                continue
            size = os.path.getsize(MIC_STREAM)
            if size < offset:
                offset = 0
                carry = b''
            if size - offset > MAX_STREAM_BYTES:
                try:
                    os.truncate(MIC_STREAM, 0)
                except Exception:
                    pass
                offset = 0
                carry = b''
                continue
            if size == offset:
                time.sleep(0.03)
                continue
            with open(MIC_STREAM, 'rb') as f:
                f.seek(offset)
                data = f.read(size - offset)
                offset += len(data)
            if cast_speaking():
                # The cast is talking through the speakers right now: drop what the
                # MacBook mic picked up so the host never hears/answers itself.
                carry = b''
                pre = []
                utter = []
                in_speech = False
                speech_frames = 0
                silence_frames = 0
                continue
            carry += data
            while len(carry) >= FRAME_BYTES:
                raw = carry[:FRAME_BYTES]
                carry = carry[FRAME_BYTES:]
                smp = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
                rms = float(np.sqrt(np.mean(smp * smp)))
                if not in_speech:
                    pre.append(smp)
                    if len(pre) > 10:
                        pre.pop(0)
                    if rms > THRESHOLD:
                        in_speech = True
                        utter = list(pre)
                        pre = []
                        speech_frames = 1
                        silence_frames = 0
                else:
                    utter.append(smp)
                    if rms > THRESHOLD:
                        speech_frames += 1
                        silence_frames = 0
                    else:
                        silence_frames += 1
                    if silence_frames >= SILENCE_FRAMES or len(utter) >= MAX_FRAMES:
                        if speech_frames >= MIN_SPEECH_FRAMES and len(utter) >= 16:
                            t0 = time.time()
                            try:
                                text = transcribe(model, utter)
                                if text:
                                    append_event('adminvoice', ['igeorgeanton', text])
                                    log(f"heard {len(utter)/30.0:.1f}s in {time.time()-t0:.2f}s: {text[:120]}")
                            except Exception as ex:
                                log(f"transcribe err {type(ex).__name__}: {ex}")
                        in_speech = False
                        utter = []
                        pre = []
                        speech_frames = 0
                        silence_frames = 0
        except Exception as e:
            log(f"loop err {type(e).__name__}: {e}")
            time.sleep(0.1)


if __name__ == '__main__':
    main()
