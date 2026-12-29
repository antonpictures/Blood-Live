#!/usr/bin/env python3
"""Twitch chat -> /tmp/blood-live-events.txt (anonymous IRC over WebSocket).

Read-only, no login: joins the channel's chat as the well-known anonymous user
`justinfan...` and turns every speaker's first message into a `join` event and
their later messages into `comment` events. Chat is the reliable signal on
Twitch (JOIN/PART noise is not useful as a greeting signal).

Run:  python3 twitch_chat_bridge.py            # uses TWITCH_CHANNEL or antonpictures
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from net_chat_common import append_event, clean, is_new_chatter, load_seen, save_seen  # noqa: E402

import websocket  # noqa: E402

LOG = '/tmp/blood-live-twitch-chat.log'
CHANNEL = (os.environ.get('TWITCH_CHANNEL') or 'antonpictures').strip().lstrip('#')
PLATFORM = 'twitch'
URL = 'wss://irc-ws.chat.twitch.tv:443'


def log(msg):
    from pathlib import Path
    from net_chat_common import log_to
    log_to(Path(LOG), msg)


def connect_once():
    ws = websocket.create_connection(URL, timeout=10)
    ws.send('CAP REQ :twitch.tv/tags twitch.tv/membership')
    ws.send(f'NICK justinfan{int(time.time() % 100000):05d}')
    ws.send(f'JOIN #{CHANNEL}')
    return ws


def main():
    seen = load_seen(PLATFORM)
    joins_recent = {}
    while True:
        try:
            log(f'connect channel={CHANNEL}')
            ws = connect_once()
        except Exception as e:
            log(f'connect failed {type(e).__name__}: {e}')
            time.sleep(8)
            continue
        try:
            while True:
                data = ws.recv()
                if not data:
                    raise ConnectionError('closed')
                for line in str(data).strip().split('\r\n'):
                    if not line:
                        continue
                    handle_line(line, seen, joins_recent)
        except Exception as e:
            log(f'recv failed {type(e).__name__}: {e}')
            time.sleep(4)
        finally:
            try:
                ws.close()
            except Exception:
                pass
            save_seen(PLATFORM, seen)


def handle_line(line: str, seen: dict, joins_recent: dict):
    if line.startswith('PING'):
        return  # irc-ws sends PING? not standard; handled by caller if needed
    tags, payload = '', line
    if line.startswith('@'):
        tags, payload = line.split(' ', 1)
    parts = payload.split(' ')
    cmd = parts[1] if len(parts) > 1 else ''
    if cmd == 'PING':
        return
    if cmd == 'PRIVMSG':
        tag_map = dict(t.split('=', 1) for t in tags.lstrip('@').split(';') if '=' in t)
        user = tag_map.get('login') or (parts[0].split('!')[0].lstrip(':') if parts else 'viewer')
        display = tag_map.get('display-name') or user
        text = payload.split(':', 2)[2] if len(parts) > 3 else ''
        text = clean(text)
        if not text:
            return
        now = time.time()
        if now - joins_recent.get(user, 0.0) < 2.0:
            return  # rapid-fire same user
        joins_recent[user] = now
        if is_new_chatter(PLATFORM, user, seen):
            append_event('join', user, display, '', PLATFORM)
            log(f'join {display} ({user})')
        append_event('comment', user, display, text, PLATFORM)


if __name__ == '__main__':
    main()
