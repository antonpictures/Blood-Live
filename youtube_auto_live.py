#!/usr/bin/env python3
"""YouTube auto-live watchdog: click Studio's Go live when the encoder is ready.

Runs while Blood Live is live. Every few seconds it asks the YouTube Studio tab
(Chrome) for its state and:
  * clicks **Go live** only when the button is enabled, visible, and the Stream tab
    (Stream URL / Stream health) is active — never the Webcam tab;
  * never clicks End Stream or Continue LIVE;
  * reports "no data" / "preparing" in /tmp/blood-live-youtube-auto.log so the
    operator can see why it is waiting;
  * stops itself when Blood Live is no longer running.

Run:  python3 youtube_auto_live.py --once    # one inspection, print JSON
      python3 youtube_auto_live.py           # watchdog loop
"""
import json
import subprocess
import sys
import time
from pathlib import Path

LOG = Path('/tmp/blood-live-youtube-auto.log')
STUDIO_URL = 'https://studio.youtube.com/channel/UCFgEXZkQjzFscB__vPM9nPA/livestreaming/dashboard'
STATE = Path('/tmp/blood-live-youtube-auto.json')
JS = r"""
(() => {
  const t = document.body.innerText || '';
  const buttons = [...document.querySelectorAll('button')];
  const go = buttons.find(e => (e.innerText || '').trim().toLowerCase() === 'go live');
  const r = go ? go.getBoundingClientRect() : null;
  const onStreamTab = /Stream URL|Stream health|Stream key|Stream settings/.test(t);
  const live = /End Stream/i.test(t) && !/Preparing stream/i.test(t);
  const nodata = /No data/i.test(t);
  return JSON.stringify({
    url: location.href,
    on_stream_tab: onStreamTab,
    live: live,
    nodata: nodata,
    preparing: /Preparing stream/i.test(t),
    go_present: !!go,
    go_enabled: go ? !go.disabled : false,
    go_visible: !!(r && r.width > 0 && r.height > 0),
    text: t.slice(0, 300)
  });
})()
"""


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def open_studio_tab():
    """Open the Live dashboard if the user closed it; the watchdog then has a tab to drive."""
    script = f'''tell application "Google Chrome"
  set newTab to make new tab at end of window 1 with properties {{URL:"{STUDIO_URL}"}}
end tell'''
    try:
        subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=15)
        log('opened YouTube Studio tab')
    except Exception as e:
        log(f'open Studio failed: {type(e).__name__}')


def blood_live_running():
    try:
        out = subprocess.run(['ps', '-axo', 'command='], capture_output=True, text=True).stdout
    except Exception:
        return False
    for line in out.splitlines():
        if './blood-live live' in line and 'youtube_auto_live' not in line:
            return True
    return False


def chrome_js(js, timeout=20):
    escaped = js.replace('\\', '\\\\').replace('"', '\\"')
    script = f'''tell application "Google Chrome"
  repeat with w in windows
    repeat with t in tabs of w
      if (URL of t) contains "studio.youtube.com" then
        return execute t javascript "{escaped}"
      end if
    end repeat
  end repeat
  return "__NOTFOUND__"
end tell'''
    try:
        out = subprocess.run(['osascript', '-e', script], capture_output=True, text=True,
                             timeout=timeout).stdout.strip()
    except Exception as e:
        return {'error': f'{type(e).__name__}: {e}'}
    if not out or out == '__NOTFOUND__':
        return {'error': 'studio tab not found'}
    try:
        return json.loads(out)
    except Exception:
        return {'error': 'bad state', 'raw': out[:200]}


def click_go_live():
    js = r"""
(() => {
  const buttons = [...document.querySelectorAll('button')];
  const go = buttons.find(e => (e.innerText || '').trim().toLowerCase() === 'go live');
  if (!go) return 'NO_BUTTON';
  if (go.disabled) return 'DISABLED';
  const r = go.getBoundingClientRect();
  if (!r || r.width <= 0 || r.height <= 0) return 'HIDDEN';
  go.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window}));
  return 'CLICKED';
})()
"""
    escaped = js.replace('\\', '\\\\').replace('"', '\\"')
    script = f'''tell application "Google Chrome"
  repeat with w in windows
    repeat with t in tabs of w
      if (URL of t) contains "studio.youtube.com" then
        return execute t javascript "{escaped}"
      end if
    end repeat
  end repeat
  return "__NOTFOUND__"
end tell'''
    try:
        return subprocess.run(['osascript', '-e', script], capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except Exception as e:
        return f'ERR {type(e).__name__}: {e}'


def snapshot():
    st = chrome_js(JS)
    st['checked_at'] = int(time.time())
    st['blood_live'] = blood_live_running()
    try:
        STATE.write_text(json.dumps(st, separators=(',', ':')) + '\n')
    except Exception:
        pass
    return st


def main():
    once = '--once' in sys.argv
    last_live = False
    last_note = 0.0
    while True:
        if not blood_live_running():
            log('Blood Live is not running; watchdog exiting')
            return
        st = snapshot()
        if once:
            print(json.dumps(st, indent=2))
            return
        if 'error' in st:
            now = time.time()
            if 'studio tab not found' in str(st.get('error')) and now - last_note > 60:
                open_studio_tab()
                last_note = now
            elif now - last_note > 30:
                log(f'waiting: {st["error"]}')
                last_note = now
            time.sleep(5)
            continue
        if st.get('live'):
            if not last_live:
                log('YouTube is LIVE')
            last_live = True
            time.sleep(10)
            continue
        last_live = False
        if st.get('go_present') and st.get('go_enabled') and st.get('go_visible') and st.get('on_stream_tab'):
            res = click_go_live()
            log(f'Go live click: {res}')
            time.sleep(8)
            st2 = snapshot()
            log(f'after click: live={st2.get("live")} nodata={st2.get("nodata")} preparing={st2.get("preparing")}')
        else:
            now = time.time()
            if now - last_note > 30:
                why = 'no data' if st.get('nodata') else ('preparing' if st.get('preparing') else 'Go live disabled')
                log(f'waiting for YouTube encoder: {why}')
                last_note = now
        time.sleep(4)


if __name__ == '__main__':
    main()
