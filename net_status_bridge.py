#!/usr/bin/env python3
"""Verify which networks are actually LIVE, and write /tmp/blood-live-platform-status.json.

The stage and the station page only light a badge when that platform confirms it is
live — not merely because an RTMP target was configured. Also honours ffmpeg tee
slave failures (a platform can be live from another encoder; we only claim it when
our own slave is alive).

Checks (public, best-effort):
  TikTok  - @igeorgeanton/live page says LIVE now, and Blood Live's TikTok slave did not fail.
  YouTube - @georgeanton/live redirects to a watch page that reports isLiveNow/isLive.
  Kick    - api/v2/channels/antonpictures returns a livestream.
  Twitch  - decapi uptime for antonpictures (non-offline), else page isLiveBroadcast.

Run:  python3 net_status_bridge.py            # poll every 15 s
      python3 net_status_bridge.py --once    # one check, print JSON, exit
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path('/tmp/blood-live-platform-status.json')
LOG = Path('/tmp/blood-live-net-status.log')
FFMPEG_LOG = Path('/tmp/blood-live-ffmpeg.log')
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120 Safari/537.36')

TIKTOK_URL = 'https://www.tiktok.com/@igeorgeanton/live'
YOUTUBE_LIVE = 'https://www.youtube.com/@georgeanton/live'
KICK_API = 'https://kick.com/api/v2/channels/antonpictures'
TWITCH_CHANNEL = os.environ.get('TWITCH_CHANNEL', 'antonpictures').strip()


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def station_live():
    try:
        return subprocess.run(['pgrep', '-f', 'blood-live live'],
                              capture_output=True, timeout=2).returncode == 0
    except Exception:
        return False


def http_text(url, timeout=10):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace'), r.geturl()


def slave_failed(index):
    """True when ffmpeg's tee says our slave at index failed this run."""
    try:
        text = FFMPEG_LOG.read_text(errors='replace')
    except Exception:
        return False
    return f'Slave muxer #{index} failed' in text


def check_tiktok():
    if slave_failed(0):
        return False, 'tiktok slave failed'
    try:
        html, _ = http_text(TIKTOK_URL)
        if 'LIVE now' in html:
            return True, 'live page shows LIVE now'
        return False, 'live page does not say LIVE now'
    except Exception as e:
        return False, f'tiktok check failed: {type(e).__name__}'


def check_youtube():
    if slave_failed(1):
        return False, 'youtube slave failed'
    try:
        html, final = http_text(YOUTUBE_LIVE)
        # The /live page can serve the live watch page directly (no redirect), so
        # parse the body for the live flags instead of requiring a redirect URL.
        if '"isLiveNow":true' in html or '"isLive":true' in html:
            return True, 'live page reports live'
        return False, 'live page does not report a live stream'
    except Exception as e:
        return False, f'youtube check failed: {type(e).__name__}'


def check_kick():
    if slave_failed(2):
        return False, 'kick slave failed'
    try:
        html, _ = http_text(KICK_API)
        data = json.loads(html)
        live = bool(data.get('livestream'))
        return live, 'live' if live else 'channel is offline'
    except Exception as e:
        return False, f'kick check failed: {type(e).__name__}'


def check_twitch():
    if slave_failed(3):
        return False, 'twitch slave failed'
    # Twitch's own public GraphQL reports the live stream immediately; decapi
    # and the channel page lag behind the encoder connect by minutes.
    try:
        body = json.dumps({'query': 'query{user(login:"%s"){stream{id type createdAt}}}' % TWITCH_CHANNEL}).encode()
        req = urllib.request.Request('https://gql.twitch.tv/gql', data=body,
                                     headers={'Client-ID': 'kimne78kx3ncx6brgo4mv6wki5h1ko',
                                              'Content-Type': 'application/json', 'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode('utf-8', 'replace'))
        st = ((data.get('data') or {}).get('user') or {}).get('stream')
        if st and st.get('type') == 'live':
            return True, 'twitch live'
        return False, 'twitch offline'
    except Exception:
        pass
    try:
        html, _ = http_text(f'https://decapi.me/twitch/uptime/{TWITCH_CHANNEL}')
        low = html.lower()
        if 'offline' in low or 'not found' in low:
            return False, 'twitch channel offline'
        if any(word in low for word in ('second', 'minute', 'hour', 'day')):
            return True, 'twitch uptime reported'
    except Exception:
        pass
    try:
        html, _ = http_text(f'https://www.twitch.tv/{TWITCH_CHANNEL}')
        live = '"isLiveBroadcast":true' in html or '"isLive":true' in html
        return live, 'page reports live' if live else 'page does not report live'
    except Exception as e:
        return False, f'twitch check failed: {type(e).__name__}'


def snapshot():
    live = station_live()
    out = {'checked_at': int(time.time()), 'station_live': live,
           'live': {'tiktok': False, 'youtube': False, 'kick': False, 'twitch': False},
           'detail': {}}
    if not live:
        for k in out['live']:
            out['detail'][k] = 'station offline'
        return out
    checks = {'tiktok': check_tiktok, 'youtube': check_youtube,
              'kick': check_kick, 'twitch': check_twitch}
    for name, fn in checks.items():
        try:
            ok, why = fn()
        except Exception as e:
            ok, why = False, f'{type(e).__name__}: {e}'
        out['live'][name] = bool(ok)
        out['detail'][name] = why
    return out


def main():
    once = '--once' in sys.argv
    while True:
        snap = snapshot()
        try:
            tmp = OUT.with_suffix('.tmp')
            tmp.write_text(json.dumps(snap, separators=(',', ':')) + '\n')
            os.chmod(tmp, 0o644)
            os.replace(tmp, OUT)
        except Exception as e:
            log(f'write failed: {e}')
        if once:
            print(json.dumps(snap, indent=2))
            return
        log('status ' + ' '.join(f"{k}={'LIVE' if v else 'off'}" for k, v in snap['live'].items()))
        time.sleep(15)


if __name__ == '__main__':
    main()
