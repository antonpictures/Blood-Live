#!/usr/bin/env python3
"""Kick chat -> /tmp/blood-live-events.txt (Centrifugo realtime feed, read-only).

Kick moved its realtime feed from Pusher to Centrifugo (Oct 2026). This bridge:
  1. asks Kick for a realtime connection (guest token, no account needed),
  2. connects to wss://realtime.<region>.platform.kick.com/connection/websocket,
  3. subscribes to `chatrooms.<chatroom id>.v2` (chat, bans, subs, clears, pins, hosts).

The channel's first-ever speaker becomes a `join` event; later messages are
`comment` events.

Run:  python3 kick_chat_bridge.py      # uses KICK_CHANNEL or antonpictures
"""
import json
import os
import sys
import time
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from net_chat_common import append_event, clean, is_new_chatter, load_seen, save_seen  # noqa: E402

import websocket  # noqa: E402

LOG = '/tmp/blood-live-kick-chat.log'
CHANNEL = (os.environ.get('KICK_CHANNEL') or 'antonpictures').strip()
PLATFORM = 'kick'
ORIGIN = 'https://kick.com'
CLIENT_ID = str(uuid.uuid4())
CHANNEL_API = f'https://kick.com/api/v2/channels/{CHANNEL}'
CONNECT_API = f'https://web.kick.com/api/v1/realtime/channels/{CHANNEL}/chat/connection'
AUTH_API = 'https://web.kick.com/api/v1/realtime/auth/connection'
CHAT_MSG = 'App\\Events\\ChatMessageEvent'
HOST_EVENT = 'App\\Events\\StreamHostEvent'


def log(msg):
    from pathlib import Path
    from net_chat_common import log_to
    log_to(Path(LOG), msg)


def api_json(url, body=None):
    """POST/GET JSON. Kick's web.kick.com API 404s Python urllib (TLS fingerprint),
    so those two endpoints go through curl (which works)."""
    if 'web.kick.com' in url:
        import subprocess
        cmd = ['curl', '-s', '-m', '15', '-X', 'POST', url,
               '-H', 'Content-Type: application/json',
               '-H', f'Origin: {ORIGIN}', '-H', f'Referer: {ORIGIN}/',
               '-H', 'User-Agent: Mozilla/5.0']
        if body is not None:
            cmd += ['-d', json.dumps(body)]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
        return json.loads(out or '{}')
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0',
                                               'Origin': ORIGIN,
                                               'Content-Type': 'application/json',
                                               'Referer': ORIGIN})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def channel_info():
    return api_json(CHANNEL_API, headers=None) if False else api_json(CHANNEL_API)


def negotiate(channel_id: int):
    """Ask Kick for a realtime websocket URL + guest token (Centrifugo)."""
    body = {'client': {'id': CLIENT_ID, 'type': 'web'},
            'capabilities': {'accepted_providers': [{'provider': 'pusher'},
                                                    {'provider': 'centrifugo'}]}}
    res = api_json(f'https://web.kick.com/api/v1/realtime/channels/{channel_id}/chat/connection', body)
    conn = (res.get('data') or {}).get('connections') or []
    url = ''
    for c in conn:
        if c.get('provider') == 'centrifugo':
            url = (c.get('credentials') or {}).get('url') or ''
    if not url:
        res = api_json('https://web.kick.com/api/v1/realtime/connection', body)
        conn = (res.get('data') or {}).get('connections') or []
        for c in conn:
            if c.get('provider') == 'centrifugo':
                url = (c.get('credentials') or {}).get('url') or ''
    token = ''
    try:
        res = api_json(AUTH_API, {'client_id': CLIENT_ID})
        token = (res.get('data') or {}).get('token') or ''
    except Exception as e:
        log(f'auth err {type(e).__name__}: {e}')
    return url, token


def main():
    seen = load_seen(PLATFORM)
    recent = {}
    while True:
        try:
            info = channel_info()
            chatroom = int((info.get('chatroom') or {}).get('id') or 0)
            chan_id = int(info.get('id') or 0)
            if not chatroom:
                log('no chatroom id; retry in 60s')
                time.sleep(60)
                continue
            url, token = negotiate(chan_id)
            if not url or not token:
                log('realtime negotiation failed; retry in 30s')
                time.sleep(30)
                continue
            log(f'connect channel={CHANNEL} chatroom={chatroom} via {url[:60]}…')
            ws = websocket.create_connection(url, timeout=60,
                                             header=[f'Origin: {ORIGIN}'])
            ws.send(json.dumps({'id': 1, 'connect': {'token': token, 'name': 'js'}}))
            if chan_id:
                ws.send(json.dumps({'id': 2, 'subscribe': {'channel': f'chatrooms.{chatroom}.v2'}}))
                ws.send(json.dumps({'id': 3, 'subscribe': {'channel': f'channel.{chan_id}'}}))
            last_refresh = time.time()
            while True:
                data = ws.recv()
                if not data:
                    raise ConnectionError('closed')
                try:
                    frame = json.loads(data)
                except Exception:
                    continue
                if frame == {}:
                    ws.send(json.dumps({}))  # centrifugo ping/pong
                    continue
                if 'error' in frame:
                    log(f'ws error {frame["error"].get("code")}: {frame["error"].get("message")}')
                    time.sleep(5)
                    break
                if frame.get('id') == 1 and 'connect' in frame:
                    log('connected to Centrifugo')
                if 'push' in frame:
                    pub = frame['push']
                    ev = (pub.get('pub') or {}).get('event') or ''
                    body = (pub.get('pub') or {}).get('data')
                    try:
                        body = json.loads(body) if isinstance(body, str) else body
                    except Exception:
                        body = {}
                    if ev == CHAT_MSG:
                        chat = body.get('chat_message') or {}
                        sender = chat.get('sender') or {}
                        user = sender.get('username') or sender.get('slug') or ''
                        display = sender.get('username') or user
                        raw = chat.get('content') or '{}'
                        try:
                            content = json.loads(raw)
                        except Exception:
                            content = raw
                        text = clean(content.get('content') if isinstance(content, dict) else content)
                        if text and user:
                            now = time.time()
                            if now - recent.get(user, 0.0) < 2.0:
                                continue
                            recent[user] = now
                            if is_new_chatter(PLATFORM, user, seen):
                                append_event('join', user, display, '', PLATFORM)
                                log(f'join {display} ({user})')
                            append_event('comment', user, display, text, PLATFORM)
                    elif ev == HOST_EVENT:
                        host = clean(body.get('host_username', ''), 40)
                        if host:
                            log(f'host raid from {host}')
                if time.time() - last_refresh > 2700:
                    last_refresh = time.time()
                    try:
                        ws.send(json.dumps({'id': 4, 'refresh': {'token': token}}))
                    except Exception:
                        pass
        except Exception as e:
            log(f'recv failed {type(e).__name__}: {e}')
            time.sleep(5)
        finally:
            try:
                ws.close()
            except Exception:
                pass
            save_seen(PLATFORM, seen)


if __name__ == '__main__':
    main()
