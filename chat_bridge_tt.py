#!/usr/bin/env python3
"""TikTok LIVE activity -> /tmp/blood-live-events.txt (TikTokLive, no Studio CDP).

One event per line, oldest first:
  <epoch_ms>|join|<handle>|<display name>
  <epoch_ms>|comment|<handle>|<text>
  <epoch_ms>|like|<handle>|<display name>|<total likes in burst>
  <epoch_ms>|follow|<handle>|<display name>
  <epoch_ms>|share|<handle>|<display name>
  <epoch_ms>|gift|<handle>|<display name>|<gift name>|<count>

Joins are de-duplicated per viewer (15 min), like messages are merged into
2.5 s bursts, and the station's own account is ignored so it never greets itself.

TikTok's daily connection rate limit (SignatureRateLimitError) is respected with
exponential backoff (15s -> 5min); a heartbeat file tells the Studio DOM bridge
when the live websocket is active so it can take over viewer chat as a fallback.
"""
import threading
import time

from TikTokLive import TikTokLiveClient
from TikTokLive.events import (
    CommentEvent, ConnectEvent, DisconnectEvent, FollowEvent, GiftEvent,
    JoinEvent, LikeEvent, ShareEvent,
)

EVENTS = '/tmp/blood-live-events.txt'
CHAT = '/tmp/blood-live-chat.txt'
HEARTBEAT = '/tmp/blood-live-tt-heartbeat'
LOG = '/tmp/blood-live-capture/chat_bridge_tt.log'
HANDLE = '@igeorgeanton'
SELF = HANDLE.lstrip('@').lower()
JOIN_DEDUPE_S = 900.0
LIKE_BURST_S = 2.5
EVENT_DEDUPE_S = 4.0
BACKOFF_MIN_S = 15.0
BACKOFF_MAX_S = 300.0

state = {
    'connected_at': 0.0,
    'backoff': BACKOFF_MIN_S,
    'joined': {},     # uid -> last greeted time
    'likes': {},      # uid -> {'display': str, 'count': int, 'last': float}
    'seen': [],
    'lock': threading.Lock(),
}


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def clean(value, maxlen):
    text = str(value or '').replace('|', ' ').replace('\r', ' ').replace('\n', ' ')
    text = ''.join(ch for ch in text if ord(ch) >= 32 and ch != '|')
    text = ' '.join(text.split())
    return text[:maxlen].strip()


def user_ids(e):
    user = getattr(e, 'user', None)
    uid = clean(getattr(user, 'unique_id', '') or getattr(user, 'nickname', '') or '', 40)
    display = clean(getattr(user, 'nickname', '') or getattr(user, 'unique_id', '') or uid, 40)
    return uid, display


def is_self(uid):
    return uid.lower() == SELF


def write_event(kind, parts):
    line = f"{int(time.time() * 1000)}|{kind}|" + '|'.join(parts) + '\n'
    try:
        with open(EVENTS, 'a') as f:
            f.write(line)
    except Exception as ex:
        log(f"write err {ex}")
    log(line.strip()[:160])


def attach(client):
    @client.on(ConnectEvent)
    async def on_connect(e):
        state['connected_at'] = time.time()
        state['backoff'] = BACKOFF_MIN_S
        log(f"connected room={client.room_id}")

    @client.on(DisconnectEvent)
    async def on_disc(e):
        state['connected_at'] = 0.0
        log("disconnected")

    @client.on(JoinEvent)
    async def on_join(e):
        now = time.time()
        uid, display = user_ids(e)
        if not uid or is_self(uid):
            return
        with state['lock']:
            last = state['joined'].get(uid.lower(), 0.0)
            if now - last < JOIN_DEDUPE_S:
                return
            state['joined'][uid.lower()] = now
        write_event('join', [uid, display or uid])

    @client.on(CommentEvent)
    async def on_comment(e):
        now = time.time()
        if state['connected_at'] == 0.0 or now - state['connected_at'] < 2.0:
            return
        uid, _ = user_ids(e)
        if not uid or is_self(uid):
            return
        text = clean(getattr(e, 'comment', ''), 200)
        if not text:
            return
        key = (uid, text)
        for k, t in state['seen'][-30:]:
            if k == key and now - t < 3.0:
                return
        state['seen'].append((key, now))
        try:
            with open(CHAT, 'a') as f:
                f.write(f"{uid}:{text}\n")
        except Exception as ex:
            log(f"chat write err {ex}")
        write_event('comment', [uid, text])

    @client.on(LikeEvent)
    async def on_like(e):
        uid, display = user_ids(e)
        if not uid or is_self(uid):
            return
        count = int(getattr(e, 'count', 0) or 0)
        if count <= 0:
            count = 1
        with state['lock']:
            cur = state['likes'].get(uid.lower())
            if cur is None:
                state['likes'][uid.lower()] = {'display': display or uid, 'count': count, 'last': time.time()}
            else:
                cur['count'] += count
                cur['last'] = time.time()
                if display:
                    cur['display'] = display

    @client.on(FollowEvent)
    async def on_follow(e):
        now = time.time()
        uid, display = user_ids(e)
        if not uid or is_self(uid):
            return
        key = ('follow', uid.lower())
        if any(k == key and now - t < EVENT_DEDUPE_S for k, t in state['seen'][-30:]):
            return
        state['seen'].append((key, now))
        write_event('follow', [uid, display or uid])

    @client.on(ShareEvent)
    async def on_share(e):
        now = time.time()
        uid, display = user_ids(e)
        if not uid or is_self(uid):
            return
        key = ('share', uid.lower())
        if any(k == key and now - t < EVENT_DEDUPE_S for k, t in state['seen'][-30:]):
            return
        state['seen'].append((key, now))
        write_event('share', [uid, display or uid])

    @client.on(GiftEvent)
    async def on_gift(e):
        uid, display = user_ids(e)
        if not uid or is_self(uid):
            return
        try:
            if e.streaking:
                return
        except Exception:
            pass
        gift = getattr(e, 'gift', None)
        gname = clean(getattr(gift, 'name', '') or 'gift', 40) or 'gift'
        count = int(getattr(e, 'repeat_count', 1) or 1)
        if count <= 0:
            count = 1
        write_event('gift', [uid, display or uid, gname, str(count)])
    return client


def like_flusher():
    while True:
        time.sleep(0.25)
        now = time.time()
        ready = []
        with state['lock']:
            for key in list(state['likes'].keys()):
                cur = state['likes'][key]
                if now - cur['last'] >= LIKE_BURST_S:
                    ready.append((key, cur['display'], cur['count']))
                    del state['likes'][key]
        for key, display, count in ready:
            write_event('like', [key, display, str(count)])


def heartbeat_writer():
    """Stamp the heartbeat while the TikTokLive websocket is connected.
    The Studio DOM fallback bridge only takes over viewer chat when the
    heartbeat is stale (> 20s)."""
    while True:
        alive = False
        try:
            alive = state['connected_at'] > 0.0 and (time.time() - state['connected_at']) < 600.0
        except Exception:
            pass
        try:
            with open(HEARTBEAT, 'w') as f:
                f.write(str(int(time.time())) if alive else '0')
        except Exception:
            pass
        time.sleep(5.0)


def main():
    for path in (EVENTS, CHAT, HEARTBEAT):
        try:
            open(path, 'w').close()
        except Exception:
            pass
    threading.Thread(target=like_flusher, daemon=True).start()
    threading.Thread(target=heartbeat_writer, daemon=True).start()
    log("=== TikTokLive activity bridge start ===")
    while True:
        state['connected_at'] = 0.0
        try:
            client = TikTokLiveClient(unique_id=HANDLE)
            attach(client)
            client.run()
        except Exception as e:
            log(f"run err {type(e).__name__}: {str(e)[:160]}")
        delay = float(state.get('backoff', BACKOFF_MIN_S))
        log(f"backoff {delay:.0f}s before reconnect")
        time.sleep(delay)
        state['backoff'] = min(delay * 2.0, BACKOFF_MAX_S)


if __name__ == '__main__':
    main()
