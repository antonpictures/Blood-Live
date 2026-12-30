#!/usr/bin/env python3
"""video_caption.py — live captions for the video playing inside Blood Live.

Reads /tmp/blood-live-game-stream.raw (append-only 48 kHz mono s16le stream written
by bin/gametap for the Chrome/Safari tab captured in the gameplay panel), finds
each spoken utterance with a level gate, transcribes it locally with
faster-whisper, and writes the latest utterance to:
  /tmp/blood-live-video-caption.txt
Blood Live adds it to the shared on-air transcript as VIDEO and lets a host react.
"""
import glob
import os
import re
import subprocess
import time

import numpy as np
from scipy.signal import resample_poly
from faster_whisper import WhisperModel

STREAM = os.environ.get('BLOOD_VIDEO_STREAM', '/tmp/blood-live-game-stream.raw')
OUT = os.environ.get('BLOOD_VIDEO_CAPTION_OUT', '/tmp/blood-live-video-caption.txt')
LOG = '/tmp/blood-live-video-caption.log'
THRESHOLD = float(os.environ.get('BLOOD_VIDEO_VAD_THRESHOLD', '0.007'))
FRAME_BYTES = 3200
SILENCE_FRAMES = 18
MIN_SPEECH_FRAMES = 6
MAX_FRAMES = 450
MAX_STREAM_BYTES = 32 * 1024 * 1024
HALLUCINATIONS = {
    'thank you', 'thanks for watching', 'thank you for watching', 'you', 'bye',
    'please subscribe', 'subscribe', 'thank you so much', 'bye bye', 'okay',
    'thanks for watching!', 'thank you for watching!',
}


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass




_TITLE_CACHE = {'t': 0.0, 'v': '', 'u': ''}


SELF_FLAG = '/tmp/blood-live-video-self'
ROOT = os.path.dirname(os.path.abspath(__file__))


def _brand_tokens():
    words = []
    try:
        brand = open(os.path.join(ROOT, 'brand.txt')).read().strip().lower()
        words += [w for w in re.split(r'[^a-z]+', brand) if len(w) >= 4 and w not in ('live', 'show', 'station')]
    except Exception:
        pass
    try:
        for line in open(os.path.join(ROOT, 'self_channels.txt')):
            w = line.strip().lower()
            if w and not w.startswith('#'):
                words.append(w)
    except Exception:
        pass
    return words


def _quote_as(s):
    return s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')


MUTE_JS = "(function(){var v=document.querySelectorAll('video,audio');var n=0;for(var i=0;i<v.length;i++){try{var m=v[i];if(!m.paused||!m.muted){n++;m.muted=true;if(!m.paused)m.pause();}}catch(e){}}return ''+n;})()"


def mute_self_tabs():
    """Pause + mute any Chrome tab that is OUR OWN station (active or background).
    Chrome audio is tapped per-process, so an own-live tab playing in the
    background would be re-broadcast with delay = echo. Returns (any_self_tab,
    active_tab_is_self)."""
    script = """tell application "Google Chrome"
  set out to ""
  if (count of windows) is 0 then return ""
  set wi to 0
  repeat with w in windows
    set wi to wi + 1
    set ti to 0
    repeat with t in tabs of w
      set ti to ti + 1
      try
        set out to out & wi & "|" & ti & "|" & (title of t) & "|" & (URL of t) & linefeed
      end try
    end repeat
  end repeat
  return out
end tell"""
    any_self = False
    active_self = False
    try:
        r = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=4)
        rows = r.stdout.splitlines()
    except Exception:
        rows = []
    for line in rows:
        parts = line.split('|', 3)
        if len(parts) < 4:
            continue
        wi, ti, title, url = parts[0].strip(), parts[1].strip(), parts[2].strip(), parts[3].strip()
        if is_self_content(title, url):
            any_self = True
            if wi == '1' and ti == str(active_tab_index()):
                active_self = True
            # mute the media inside that tab (AppleScript JS needs the tab ref)
            js = _quote_as(MUTE_JS)
            try:
                subprocess.run(['osascript', '-e',
                    f'tell application "Google Chrome" to execute tab {ti} of window {wi} javascript "{js}"'],
                    capture_output=True, text=True, timeout=3)
            except Exception:
                pass
    return any_self, active_self


def active_tab_index():
    try:
        r = subprocess.run(['osascript', '-e',
            'tell application "Google Chrome" to get index of active tab of front window'],
            capture_output=True, text=True, timeout=2)
        return int((r.stdout or '0').strip() or 0)
    except Exception:
        return 0


def chrome_title():
    """Title of the Chrome tab on screen (who/what the panel is showing)."""
    now = time.time()
    if now - _TITLE_CACHE['t'] < 5.0:
        return _TITLE_CACHE['v']
    title = ''
    url = ''
    try:
        r = subprocess.run(
            ['osascript', '-e', 'tell application "Google Chrome" to get title of active tab of front window'],
            capture_output=True, text=True, timeout=2)
        title = (r.stdout or '').strip().replace('\n', ' ')
        title = title.replace('\U0001f9e0', '').strip()
        title = ''.join(ch for ch in title if ord(ch) < 0x2100).strip()
        if len(title) > 120:
            title = title[:120]
        try:
            u = subprocess.run(
                ['osascript', '-e', 'tell application "Google Chrome" to get URL of active tab of front window'],
                capture_output=True, text=True, timeout=2)
            url = (u.stdout or '').strip()
        except Exception:
            url = ''
    except Exception:
        title = ''
    _TITLE_CACHE['t'] = now
    _TITLE_CACHE['v'] = title
    _TITLE_CACHE['u'] = url
    return title


def chrome_url():
    now = time.time()
    if now - _TITLE_CACHE['t'] >= 5.0:
        chrome_title()
    return _TITLE_CACHE.get('u', '')


def is_self_content(title, url):
    """True when Chrome is showing OUR OWN station (YouTube Studio, our live
    stream, our channel page) — its audio must never be tapped back into the
    show, or the broadcast hears itself with a delay (echo)."""
    low_t = (title or '').lower()
    low_u = (url or '').lower()
    if 'studio.youtube.com' in low_u or 'studio.youtube.com' in low_t:
        return True
    if 'youtube studio' in low_t or 'live streaming' in low_t or 'live control room' in low_t:
        return True
    if 'youtube.com/live' in low_u:
        return True
    for w in _brand_tokens():
        if w in low_t:
            return True
    return False


def write_self_flag(flag):
    try:
        tmp = SELF_FLAG + '.tmp'
        with open(tmp, 'w') as f:
            f.write('1\n' if flag else '0\n')
        os.replace(tmp, SELF_FLAG)
    except Exception:
        pass


def load_model():
    snaps = sorted(glob.glob(os.path.expanduser(
        '~/.cache/huggingface/hub/models--Systran--faster-whisper-base/snapshots/*')))
    for s in snaps:
        if os.path.exists(os.path.join(s, 'model.bin')):
            return WhisperModel(s, device='cpu', compute_type='int8')
    return WhisperModel('base', device='cpu', compute_type='int8')


def transcribe(model, frames):
    samples = np.concatenate(frames).astype(np.float32)
    audio16 = resample_poly(samples, 1, 3).astype(np.float32)
    segs, _ = model.transcribe(
        audio16, language='en', beam_size=1, vad_filter=False,
        condition_on_previous_text=False,
        initial_prompt='George Anton Live YouTube watch party commentary, video speech.',
    )
    parts = []
    for s in segs:
        if getattr(s, 'no_speech_prob', 0.0) < 0.75:
            t = (s.text or '').strip()
            if t:
                parts.append(t)
    text = ' '.join(parts).strip()
    if not text or text.lower().strip(' .,!?') in HALLUCINATIONS:
        return ''
    return text


def write_caption(text):
    tmp = OUT + '.tmp'
    with open(tmp, 'w') as f:
        f.write(text + '\n')
    os.replace(tmp, OUT)


def main():
    model = load_model()
    offset = os.path.getsize(STREAM) if os.path.exists(STREAM) else 0
    log(f"=== video caption start (offset {offset}) ===")
    cur_title = ''
    title_since = time.time()
    last_watch_write = time.time()
    last_title_check = 0.0
    carry = b''
    pre = []
    utter = []
    in_speech = False
    speech_frames = 0
    silence_frames = 0
    while True:
        try:
            now = time.time()
            if now - last_title_check >= 5.0:
                last_title_check = now
                t = chrome_title()
                u = chrome_url()
                any_self, active_self = mute_self_tabs()
                self_now = active_self or is_self_content(t, u)
                write_self_flag(self_now)
                if any_self:
                    log('muted own station tab(s); active_self=' + str(self_now))
                if self_now:
                    cur_title = '__self__'
                    continue
                if t and t != cur_title:
                    cur_title = t
                    title_since = now
                    last_watch_write = now
                    line = '[Video on screen: ' + cur_title + ']'
                    write_caption(line)
                    log('screen: ' + cur_title)
                elif cur_title and now - last_watch_write >= 120.0:
                    last_watch_write = now
                    mins = max(1, int((now - title_since) / 60.0))
                    line = '[Video on screen: ' + cur_title + ' — watched for ' + str(mins) + ' min]'
                    write_caption(line)
                    log('screen (time): ' + cur_title + ' ' + str(mins) + 'm')
            if not os.path.exists(STREAM):
                time.sleep(0.1)
                continue
            size = os.path.getsize(STREAM)
            if size < offset:
                offset = 0
                carry = b''
            if size - offset > MAX_STREAM_BYTES:
                try:
                    os.truncate(STREAM, 0)
                except Exception:
                    pass
                offset = 0
                carry = b''
                continue
            if size == offset:
                time.sleep(0.03)
                continue
            with open(STREAM, 'rb') as f:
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
                        silence_frames = 0
                else:
                    utter.append(smp)
                    if rms > THRESHOLD:
                        speech_frames += 1
                        silence_frames = 0
                    else:
                        silence_frames += 1
                    if silence_frames >= SILENCE_FRAMES or len(utter) >= MAX_FRAMES:
                        if speech_frames >= MIN_SPEECH_FRAMES and len(utter) >= 12:
                            try:
                                text = transcribe(model, utter)
                                if text:
                                    title = chrome_title()
                                    if is_self_content(title, chrome_url()):
                                        text = ''
                                    if text:
                                        if title:
                                            text = '[Video on screen: ' + title + '] ' + text
                                        write_caption(text)
                                        log(f"caption ({len(utter)/30.0:.1f}s): {text[:140]}")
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
