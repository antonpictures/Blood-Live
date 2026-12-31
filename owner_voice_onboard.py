#!/usr/bin/env python3
"""First-install owner voice bootstrap.

On a fresh install the station has no Dario clone profile yet. This script
waits for the owner to speak a few words into the local mic (the cam_bridge
stream at /tmp/iceman-mic-stream.raw), records 5–15 seconds of speech, clones
the voice through the local voice API (POST /api/voice/profiles) and saves the
new profile id into shows/anton-suits/clone_voice.txt — so DARIO always speaks
with the owner's own cloned voice by default, and every host recognizes that
voice as the owner.

If Dario already has a clone profile this script does nothing. Safe to run on
every launch; it exits quietly when there is nothing to do.
"""
import base64
import glob
import getpass
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import wave

PROJ = os.path.dirname(os.path.abspath(__file__))
CLONE = os.path.join(PROJ, 'shows', 'anton-suits', 'clone_voice.txt')
OWNER_NAME_FILE = os.path.join(PROJ, 'owner_name.txt')
OWNER_HANDLE_FILE = os.path.join(PROJ, 'owner_handle.txt')
BRAND_FILE = os.path.join(PROJ, 'brand.txt')
DEFAULT_BRAND = 'GEORGE ANTON LIVE'
HANDLE_FILE = os.path.join(PROJ, 'owner_handle.txt')
MIC_STREAM = os.environ.get('ICEMAN_MIC_STREAM', '/tmp/iceman-mic-stream.raw')
LOG = '/tmp/blood-live-owner-voice.log'
READY = '/tmp/blood-live-owner-voice-ready.txt'
import os as _os
_env = _os.environ.get('BLOOD_LIVE_VOICE_URLS', 'http://127.0.0.1:8877/tts,http://127.0.0.1:8878/tts')
# profile creation lives on the same host, /profiles path
_hosts = []
for u in _env.split(','):
    u = u.strip()
    if not u:
        continue
    # strip trailing /tts to get base
    base = u[:-4] if u.endswith('/tts') else u
    _hosts.append(base.rstrip('/') + '/profiles')
ENDPOINTS = _hosts if _hosts else ['http://127.0.0.1:8877/profiles']
SR = 48000
FRAME_BYTES = 3200  # 1600 samples = 1/30 s
THRESHOLD = float(os.environ.get('ICEMAN_VAD_THRESHOLD', '0.012'))
MIN_SPEECH_SECS = 5.0
TARGET_SPEECH_SECS = 10.0
MAX_TOTAL_SECS = 22.0
TRAILING_SILENCE_FRAMES = 45  # 1.5 s


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}\n"
    try:
        with open(LOG, 'a') as f:
            f.write(line)
    except Exception:
        pass


def already_cloned():
    try:
        return bool(open(CLONE).read().strip())
    except Exception:
        return False


def owner_name():
    try:
        v = open(OWNER_NAME_FILE).read().strip()
        if v:
            return v
    except Exception:
        pass
    return 'Owner'


NAME_STOP = {'the', 'a', 'an', 'on', 'here', 'and', 'from', 'for', 'of', 'with', 'not', 'your',
             'this', 'that', 'station', 'show', 'live', 'blood', 'broadcasting', 'going', 'back'}


def detect_name(transcript):
    """Best-effort owner name from the first spoken line ('Hi, I'm Jane'), then
    the macOS account full name, then the login name."""
    t = (transcript or '').strip()
    lower = t.lower()
    patterns = [r"\bmy name is\b", r"\bi'm\b", r"\bi am\b", r"\bthis is\b", r"\bit's\b", r"\bit is\b", r"\bcall me\b"]
    for pat in patterns:
        m = re.search(pat, lower)
        if not m:
            continue
        rest = t[m.end():].strip().lstrip(' ,:;.-')
        words = re.split(r"[\s,.;:!?]+", rest)
        picked = []
        for w in words[:3]:
            if not w:
                break
            low_w = w.lower()
            if low_w in NAME_STOP:
                break
            # stop at sentence-ish connectors
            if len(picked) > 0 and not w[:1].isupper():
                break
            picked.append(w.capitalize() if w.isupper() or w.islower() else w)
            if len(picked) >= 2:
                break
        picked = [w for w in picked if re.fullmatch(r"[A-Za-z][A-Za-z'\-]{0,20}", w or '')]
        if picked:
            return ' '.join(picked)
    # fallback: macOS account full name
    try:
        out = subprocess.run(['id', '-F'], capture_output=True, text=True, timeout=3).stdout.strip()
        if out:
            return out
    except Exception:
        pass
    try:
        u = getpass.getuser()
        if u:
            return u
    except Exception:
        pass
    return 'Owner'


def make_handle(name):
    low = (name or '').lower()
    if low.startswith('george'):
        return 'igeorgeanton'
    h = re.sub(r'[^a-z0-9]', '', low)
    return h or 'owner'


def write_owner_identity(name):
    """Persist the owner's name/handle and, on a fresh non-George install, the
    station brand (<NAME> LIVE). Never overwrites an existing custom brand."""
    name = name.strip() or 'Owner'
    try:
        with open(OWNER_NAME_FILE, 'w') as f:
            f.write(name + '\n')
    except Exception as e:
        log(f"owner_name write err: {e}")
    handle = make_handle(name)
    try:
        with open(OWNER_HANDLE_FILE, 'w') as f:
            f.write(handle + '\n')
    except Exception as e:
        log(f"owner_handle write err: {e}")
    try:
        cur = open(BRAND_FILE).read().strip()
        if name.lower() != 'george' and cur == DEFAULT_BRAND:
            with open(BRAND_FILE, 'w') as f:
                f.write(f"{name.upper()} LIVE\n")
            log(f"brand set to {name.upper()} LIVE")
    except Exception:
        pass
    log(f"owner identity: {name} (@{handle})")


def load_whisper():
    try:
        from faster_whisper import WhisperModel
        snaps = sorted(glob.glob(os.path.expanduser(
            '~/.cache/huggingface/hub/models--Systran--faster-whisper-base/snapshots/*')))
        for s in snaps:
            if os.path.exists(os.path.join(s, 'model.bin')):
                return WhisperModel(s, device='cpu', compute_type='int8')
        return WhisperModel('base', device='cpu', compute_type='int8')
    except Exception as e:
        log(f"whisper unavailable: {type(e).__name__}: {e}")
        return None


def transcribe(pcm_frames):
    model = load_whisper()
    if model is None:
        return ''
    try:
        import numpy as np
        from scipy.signal import resample_poly
        samples = np.concatenate(pcm_frames).astype(np.float32)
        audio16 = resample_poly(samples, 1, 3).astype(np.float32)
        segs, _ = model.transcribe(
            audio16, language='en', beam_size=1, vad_filter=False,
            condition_on_previous_text=False,
            initial_prompt='George Anton Live, Iceman, Dell Datacenter Evasion, Anton Suits, Blood Live.',
        )
        parts = []
        for s in segs:
            if getattr(s, 'no_speech_prob', 0.0) < 0.65:
                t = (s.text or '').strip()
                if t:
                    parts.append(t)
        return ' '.join(parts).strip()
    except Exception as e:
        log(f"transcribe err: {type(e).__name__}: {e}")
        return ''


def record_sample():
    """Wait for the owner to speak and return ~5–15 s of speech as s16 mono 48k WAV bytes."""
    import numpy as np
    while not os.path.exists(MIC_STREAM):
        time.sleep(0.2)
    offset = os.path.getsize(MIC_STREAM)
    carry = b''
    pre = []
    utter = []
    in_speech = False
    speech_frames = 0
    total_frames = 0
    silence_frames = 0
    log('waiting for the owner to speak a few words…')
    while True:
        size = os.path.getsize(MIC_STREAM)
        if size < offset:
            offset = 0
            carry = b''
        if size == offset:
            time.sleep(0.03)
            continue
        with open(MIC_STREAM, 'rb') as f:
            f.seek(offset)
            data = f.read(size - offset)
            offset += len(data)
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
                    total_frames = len(utter)
                    silence_frames = 0
            else:
                utter.append(smp)
                total_frames += 1
                if rms > THRESHOLD:
                    speech_frames += 1
                    silence_frames = 0
                else:
                    silence_frames += 1
                enough = speech_frames / 30.0 >= TARGET_SPEECH_SECS
                can_stop = speech_frames / 30.0 >= MIN_SPEECH_SECS and silence_frames >= TRAILING_SILENCE_FRAMES
                if enough or can_stop or total_frames / 30.0 >= MAX_TOTAL_SECS:
                    samples = np.concatenate(utter)
                    pcm = np.clip(samples * 32767.0, -32768, 32767).astype('<i2')
                    buf = io.BytesIO()
                    with wave.open(buf, 'wb') as w:
                        w.setnchannels(1)
                        w.setsampwidth(2)
                        w.setframerate(SR)
                        w.writeframes(pcm.tobytes())
                    return buf.getvalue(), utter


def create_profile(wav_bytes, transcript, name):
    payload = json.dumps({
        'name': name,
        'transcript': transcript,
        'wavBase64': base64.b64encode(wav_bytes).decode('ascii'),
        'consent': True,
    }).encode('utf-8')
    for url in ENDPOINTS:
        try:
            req = urllib.request.Request(url, data=payload, method='POST',
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 200:
                    continue
                body = json.loads(r.read().decode('utf-8'))
                if body.get('id'):
                    return body
        except Exception as e:
            log(f"{url} err {type(e).__name__}: {str(e)[:160]}")
            continue
    return None


def main():
    if already_cloned():
        return 0
    log('=== owner voice onboard start (no Dario clone profile yet) ===')
    try:
        wav_bytes, frames = record_sample()
    except Exception as e:
        log(f"record err {type(e).__name__}: {e}")
        return 1
    secs = len(wav_bytes) // (2 * SR)
    transcript = transcribe(frames) or 'This is the owner of the station speaking on Blood Live.'
    transcript = transcript.strip()[:500] or 'This is the owner of the station speaking on Blood Live.'
    detected = detect_name(transcript)
    name = detected if detected else owner_name()
    write_owner_identity(name)
    log(f"recorded {secs}s, transcript: {transcript[:120]} -> owner {name}")
    for attempt in range(1, 4):
        body = create_profile(wav_bytes, transcript, name)
        if body and body.get('id'):
            with open(CLONE, 'w') as f:
                f.write(body['id'] + '\n')
            try:
                with open(READY, 'w') as f:
                    f.write(f"{body['id']}\n{name}\n{time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            except Exception:
                pass
            log(f"ok cloned profile {body['id']} name={body.get('name')} -> {CLONE}")
            return 0
        log(f"profile create attempt {attempt} failed")
        time.sleep(3)
    return 1


if __name__ == '__main__':
    sys.exit(main())
