#!/usr/bin/env python3
"""Shared helpers for the network chat bridges (YouTube, Kick, Twitch).

Each bridge appends lines to /tmp/blood-live-events.txt in the same format the
TikTok bridge uses, with an optional network token appended as the LAST field:

  <epoch_ms>|join|<handle>|<display>|<platform>
  <epoch_ms>|comment|<handle>|<text>|<platform>

Blood Live's parse_event_line recognises the trailing platform token and greets
viewers with the network they joined from.
"""
import json
import os
import threading
import time
from pathlib import Path

EVENTS = os.environ.get('ICEMAN_EVENTS_OUT', '/tmp/blood-live-events.txt')
STATE_DIR = Path.home() / '.config' / 'blood-live'

_lock = threading.Lock()
_seen: dict[str, float] = {}
_last_emit = 0.0


def log_to(path: Path, msg):
    try:
        with open(path, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def clean(value, maxlen=200):
    text = str(value or '').replace('|', ' ').replace('\r', ' ').replace('\n', ' ')
    text = ''.join(ch for ch in text if ord(ch) >= 32)
    return text.strip()[:maxlen].strip()


def append_event(kind, handle, display, text='', platform='tiktok'):
    """Append one event line; returns True when written, False when skipped."""
    global _last_emit
    handle = clean(handle, 60) or 'viewer'
    display = clean(display, 60) or handle
    text = clean(text, 200)
    platform = clean(platform, 20) or 'tiktok'
    line = f"{int(time.time() * 1000)}|{kind}|{handle}|{display}"
    if text:
        line += f"|{text}"
    line += f"|{platform}"
    with _lock:
        # Very light global pacing so a busy room cannot flood the queue.
        now = time.time()
        if now - _last_emit < 0.15:
            time.sleep(0.15 - (now - _last_emit))
        _last_emit = time.time()
        try:
            with open(EVENTS, 'a') as f:
                f.write(line + '\n')
            return True
        except Exception:
            return False


def load_seen(platform):
    """Load the seen-handles file for a platform (handle -> last seen epoch seconds)."""
    path = STATE_DIR / f'platform_seen_{platform}.json'
    try:
        with open(path) as f:
            return {str(k): float(v) for k, v in json.load(f).items()}
    except Exception:
        return {}


def save_seen(platform, seen: dict, cap=2000):
    path = STATE_DIR / f'platform_seen_{platform}.json'
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(STATE_DIR, 0o700)
        trimmed = dict(sorted(seen.items(), key=lambda kv: kv[1])[-cap:])
        with open(path, 'w') as f:
            json.dump(trimmed, f)
        os.chmod(path, 0o600)
    except Exception:
        pass


def is_new_chatter(platform, handle, seen: dict, cooldown=7 * 86400.0):
    """True (and marks it seen) the first time a handle is heard on this platform."""
    handle = str(handle or '').lower()
    if not handle:
        return False
    now = time.time()
    last = seen.get(handle, 0.0)
    if last and now - last < cooldown:
        return False
    seen[handle] = now
    return True
