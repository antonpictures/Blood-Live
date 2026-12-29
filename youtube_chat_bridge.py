#!/usr/bin/env python3
"""YouTube live chat -> /tmp/blood-live-events.txt.

Two paths, in order:
  1. **Official YouTube Data API** (needs a free key in `YOUTUBE_API_KEY` or
     `GOOGLE_API_KEY`): find the channel's current live video, read its
     `liveChatId`, poll `liveChatMessages.list`. Reliable and ToS-friendly.
  2. **Key-free pop-out chat** (`https://www.youtube.com/live_chat?v=<id>&is_popout=1`):
     works when YouTube serves the chat to anonymous visitors; several channels
     now disable it, so when the page says "Chat is disabled" the bridge sleeps
     and keeps waiting for the key.

First message from a channel becomes a `join` event; later messages are
`comment` events.

Run:  python3 youtube_chat_bridge.py      # YOUTUBE_CHANNEL or @georgeanton
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from net_chat_common import append_event, clean, is_new_chatter, load_seen, save_seen  # noqa: E402

LOG = '/tmp/blood-live-youtube-chat.log'
CHANNEL = (os.environ.get('YOUTUBE_CHANNEL') or '@georgeanton').strip().lstrip('@')
PLATFORM = 'youtube'
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120 Safari/537.36')
YT_API_BASE = 'https://www.googleapis.com/youtube/v3'
YT_INNERTUBE = 'https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?prettyPrint=false'


def log(msg):
    from pathlib import Path
    from net_chat_common import log_to
    log_to(Path(LOG), msg)


def api_key():
    return (os.environ.get('YOUTUBE_API_KEY') or os.environ.get('GOOGLE_API_KEY') or '').strip()


def http_json(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def http_post_json(url, body, headers=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers=headers or {'User-Agent': UA,
                                                     'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


# ---------------------------------------------------------------- API path
def find_channel_id():
    data = http_json(f'https://www.googleapis.com/youtube/v3/search'
                     f'?part=snippet&type=channel&maxResults=1&q={urllib.parse.quote(CHANNEL)}'
                     f'&key={api_key()}')
    items = data.get('items') or []
    return (items[0].get('id') or {}).get('channelId') or ''


def current_live_id_api(channel_id: str):
    data = http_json(f'https://www.googleapis.com/youtube/v3/search'
                     f'?part=snippet&channelId={channel_id}&type=video&eventType=live'
                     f'&maxResults=1&key={api_key()}')
    items = data.get('items') or []
    return (items[0].get('id') or {}).get('videoId') or ''


def live_chat_id(video_id: str):
    data = http_json(f'https://www.googleapis.com/youtube/v3/videos'
                     f'?part=liveStreamingDetails&id={video_id}&key={api_key()}')
    items = data.get('items') or []
    det = (items[0].get('liveStreamingDetails') or {})
    return det.get('activeLiveChatId') or ''


def api_poll(live_chat_id, page_token=''):
    url = (f'https://www.googleapis.com/youtube/v3/liveChatMessages'
           f'?part=snippet&liveChatId={live_chat_id}&maxResults=50&key={api_key()}')
    if page_token:
        url += f'&pageToken={page_token}'
    return http_json(url)


def extract_api_messages(payload):
    out = []
    for item in payload.get('items') or []:
        snippet = item.get('snippet') or {}
        chan = snippet.get('authorChannelId') or ''
        author = snippet.get('authorDisplayName') or 'viewer'
        text = clean(snippet.get('displayMessage') or '')
        if text:
            out.append((chan, author, text))
    return out


def api_next_token(payload):
    return (payload.get('nextPageToken') or '').strip()


# -------------------------------------------------------- key-free popout
def popout_data(vid: str):
    html = urllib.request.urlopen(
        urllib.request.Request(f'https://www.youtube.com/live_chat?v={vid}&is_popout=1',
                               headers={'User-Agent': UA}), timeout=15).read().decode('utf-8', 'replace')
    m = re.search(r'window\["ytInitialData"\] = (\{.*?\});', html, re.S)
    if not m:
        return None
    return json.loads(m.group(1))


def find_key(obj, needle):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == needle:
                out.append(v)
            out += find_key(v, needle)
    elif isinstance(obj, list):
        for v in obj:
            out += find_key(v, needle)
    return out


def extract_messages(payload: dict):
    out = []
    for item in find_key(payload, 'addChatItemAction'):
        item = item.get('item') or {}
        renderer = None
        for key in ('liveChatTextMessageRenderer', 'liveChatPaidMessageRenderer'):
            if key in item:
                renderer = item[key]
                break
        if not renderer:
            continue
        author = (renderer.get('authorName') or {}).get('simpleText') or 'viewer'
        chan = renderer.get('authorExternalChannelId') or author
        runs = ((renderer.get('message') or {}).get('runs') or [])
        text = ''.join(r.get('text') or '' for r in runs)
        if text:
            out.append((str(chan), str(author), clean(text)))
    return out


def poll_once(continuation: str):
    body = {'context': {'client': {'clientName': 'WEB', 'clientVersion': '2.20261229.00.00',
                                   'hl': 'en', 'gl': 'US'}},
            'continuation': continuation}
    return http_post_json(YT_INNERTUBE, body)


def next_continuation(payload: dict):
    for cont in find_key(payload, 'timedContinuationData'):
        token = cont.get('continuation')
        if token:
            return token
    for cont in find_key(payload, 'liveChatReplayContinuationData'):
        token = cont.get('continuation')
        if token:
            return token
    return None


def popout_disabled(payload):
    text = json.dumps(payload)
    return 'Chat is disabled' in text or 'chatDisabled' in text


def current_live_id_page():
    try:
        html = urllib.request.urlopen(
            urllib.request.Request(f'https://www.youtube.com/@{CHANNEL}/live',
                                   headers={'User-Agent': UA}), timeout=15).read().decode('utf-8', 'replace')
    except Exception:
        return None
    ids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
    for vid in ids[:3]:
        try:
            watch = urllib.request.urlopen(
                urllib.request.Request(f'https://www.youtube.com/watch?v={vid}',
                                       headers={'User-Agent': UA}), timeout=15).read().decode('utf-8', 'replace')
        except Exception:
            continue
        if '"isLiveNow":true' in watch or '"status":"live"' in watch:
            return vid
    return None


def run_api_loop(seen, recent):
    channel_id = find_channel_id()
    if not channel_id:
        log('API: channel not found; retry in 60s')
        time.sleep(60)
        return
    log(f'API watching channel {channel_id}')
    while True:
        vid = current_live_id_api(channel_id)
        if not vid:
            log('API: no live video; retry in 60s')
            time.sleep(60)
            continue
        lcid = live_chat_id(vid)
        if not lcid:
            log(f'API: no live chat id for {vid}; retry in 60s')
            time.sleep(60)
            continue
        log(f'API watching live chat {vid}')
        token = ''
        while True:
            try:
                payload = api_poll(lcid, token)
            except Exception as e:
                log(f'API poll failed {type(e).__name__}: {e}')
                break
            for chan, author, text in extract_api_messages(payload):
                chan = chan or author
                now = time.time()
                if now - recent.get(chan, 0.0) < 2.0:
                    continue
                recent[chan] = now
                if is_new_chatter(PLATFORM, chan, seen):
                    append_event('join', chan, author, '', PLATFORM)
                    log(f'API join {author}')
                append_event('comment', chan, author, text, PLATFORM)
            token = api_next_token(payload)
            if not token:
                break
            time.sleep(3.0)


def run_popout_loop(seen, recent):
    while True:
        vid = current_live_id_page()
        if not vid:
            log('no live video yet; retry in 60s (add YOUTUBE_API_KEY for the official API)')
            time.sleep(60)
            continue
        data = popout_data(vid)
        if not data:
            log(f'no ytInitialData for {vid}; retry in 60s')
            time.sleep(60)
            continue
        if popout_disabled(data):
            log(f'chat disabled for {vid} (needs YOUTUBE_API_KEY to read reliably); retry in 5 min')
            time.sleep(300)
            continue
        conts = find_key(data, 'liveChatContinuation')
        token = next_continuation(conts[0]) if conts else None
        if not token:
            log(f'no chat continuation for {vid}; retry in 60s')
            time.sleep(60)
            continue
        log(f'watching live chat {vid}')
        while True:
            try:
                payload = poll_once(token)
            except Exception as e:
                log(f'poll failed {type(e).__name__}: {e}')
                break
            for chan, author, text in extract_messages(payload):
                now = time.time()
                if now - recent.get(chan, 0.0) < 2.0:
                    continue
                recent[chan] = now
                if is_new_chatter(PLATFORM, chan, seen):
                    append_event('join', chan, author, '', PLATFORM)
                    log(f'join {author}')
                append_event('comment', chan, author, text, PLATFORM)
            nxt = next_continuation(payload)
            if not nxt:
                break
            token = nxt
            time.sleep(2.5)


def main():
    seen = load_seen(PLATFORM)
    recent = {}
    if api_key():
        while True:
            try:
                run_api_loop(seen, recent)
            except Exception as e:
                log(f'API loop {type(e).__name__}: {e}')
                time.sleep(20)
    else:
        run_popout_loop(seen, recent)


if __name__ == '__main__':
    main()
