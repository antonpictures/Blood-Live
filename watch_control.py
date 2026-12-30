#!/usr/bin/env python3
"""watch_control.py — pause the YouTube video while the cast makes a remark,
resume it when the room goes quiet again.

Ported from Imperial Daily's watch-together pacing:
  * pause before/while a cast host speaks and remember the exact video tab/element
  * never resume a video the viewer paused themselves
  * resume only the video WE paused, after 2.9s without host speech
  * Chrome only (the station's watch panel), YouTube tabs only
"""
import json
import subprocess
import time
from pathlib import Path

SPEAKING = Path('/tmp/blood-live-host-speaking')
VIDEO_SELF = Path('/tmp/blood-live-video-self')
VIDEO_HOLD = Path('/tmp/blood-live-video-hold')
STATE = Path('/tmp/blood-live-watch-control-state.json')
LOG = Path('/tmp/blood-live-watch-control.log')
RESUME_QUIET_S = 2.9
OSA = '/usr/bin/osascript'

WALK = "function W(doc,dep,out){var l=null;try{l=doc.querySelectorAll('video,audio');}catch(e){}if(l){for(var i=0;i<l.length;i++)out.push(l[i]);}if(dep>=3)return;var f=null;try{f=doc.querySelectorAll('iframe');}catch(e){}if(!f)return;for(var j=0;j<f.length;j++){try{var cd=f[j].contentDocument;if(cd)W(cd,dep+1,out);}catch(e){}}}"
PAUSE_JS = "(function(){" + WALK + "var ms=[];W(document,0,ms);if(!ms.length)return '';var idx=[];for(var i=0;i<ms.length;i++){var m=ms[i];if(!m||m.paused||m.ended)continue;try{m.pause();idx.push(i);}catch(e){}}var key=encodeURIComponent(location.href);return idx.length?('P|'+key+'|'+idx.join(',')):('N|'+key);})()"


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def resume_js(entries):
    # entries: [{browser,url,indexes}]
    target = entries[0]
    idx = target['indexes'][0]
    url = target['url']
    return "(function(){" + WALK + "var ms=[];W(document,0,ms);var key=encodeURIComponent(location.href);if(key!==" + json.dumps(url) + ")return '';var m=ms[" + str(idx) + "];if(!m||m.ended||!m.paused)return 'N';try{var p=m.play();if(p&&p.catch)p.catch(function(){});return 'R';}catch(e){return 'E';}})()"


def quote(s):
    return s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')


def applescript(browser, js, stop_on_result=False):
    # Chrome only: the active tab of the front window. Scanning every tab of
    # every window made osascript hang on busy YouTube tabs and lose the
    # pause result (the video paused but was never resumed).
    app = 'Google Chrome' if browser == 'chrome' else 'Safari'
    runline = f'set r to execute t javascript "{quote(js)}"' if browser == 'chrome' else f'set r to do JavaScript "{quote(js)}" in t'
    return f'''tell application "{app}"
  if (count of windows) is 0 then return ""
  try
    set t to active tab of front window
    set u to ""
    try
      set u to URL of t
    end try
    if u starts with "http" then
      {runline}
      return r
    end if
  end try
  return ""
end tell'''


def running(browser):
    name = 'Google Chrome' if browser == 'chrome' else 'Safari'
    try:
        return subprocess.run(['/usr/bin/pgrep', '-x', name], capture_output=True, timeout=2).returncode == 0
    except Exception:
        return False


def pause_videos():
    found = []
    for br in ('chrome',):
        if not running(br):
            continue
        try:
            out = subprocess.run([OSA, '-'], input=applescript(br, PAUSE_JS), capture_output=True, text=True, timeout=4).stdout
        except Exception:
            continue
        for line in out.splitlines():
            p = line.strip().split('|')
            if len(p) >= 3 and p[0] == 'P':
                try:
                    idxs = [int(x) for x in p[2].split(',') if x.strip().isdigit()]
                except Exception:
                    idxs = []
                if idxs:
                    found.append({'browser': br, 'url': p[1], 'indexes': idxs})
    return found


def resume_videos(entries):
    if not entries:
        return False
    any_resumed = False
    for e in entries:
        br = e.get('browser')
        if br not in ('chrome', 'safari') or not running(br):
            continue
        try:
            out = subprocess.run([OSA, '-'], input=applescript(br, resume_js([e])), capture_output=True, text=True, timeout=4).stdout
            if 'R' in out:
                any_resumed = True
        except Exception:
            pass
    return any_resumed


def save(entries):
    try:
        STATE.write_text(json.dumps({'entries': entries}))
    except Exception:
        pass


def load():
    try:
        return json.loads(STATE.read_text()).get('entries', [])
    except Exception:
        return []


def speaking():
    try:
        return SPEAKING.read_text().strip() == '1'
    except Exception:
        return False


def self_content():
    try:
        return VIDEO_SELF.read_text().strip() == '1'
    except Exception:
        return False


def video_hold():
    # The station holds the video paused from the moment it picks a video-comment
    # turn (while the host thinks and its voice is synthesized) until the comment
    # has been spoken — a natural watch-party: watch, pause, joke, resume.
    try:
        return VIDEO_HOLD.read_text().strip() == '1'
    except Exception:
        return False


def main():
    log('watch control start')
    paused = []          # entries we paused
    quiet_since = None
    save([])
    while True:
        try:
            sp = (speaking() or video_hold()) and not self_content()
            if sp:
                quiet_since = None
                if not paused:
                    found = pause_videos()
                    if found:
                        paused = found
                        save(paused)
                        log(f'host speaking -> paused {len(found)} tab(s): {found[0]["browser"]} {found[0]["url"][:100]}')
                time.sleep(0.08)
                continue
            # not speaking
            if paused:
                if quiet_since is None:
                    quiet_since = time.time()
                elif time.time() - quiet_since >= RESUME_QUIET_S:
                    ok = resume_videos(paused)
                    if ok:
                        log(f'quiet -> resume True ({paused[0]["browser"]} {paused[0]["url"][:80]})')
                        paused = []
                        quiet_since = None
                        save([])
                    else:
                        # YouTube sometimes ignores play() (no user gesture / buffering).
                        # Keep retrying while the room is quiet instead of giving up.
                        quiet_since = time.time() - RESUME_QUIET_S + 1.0
                        log(f'quiet -> resume False, retrying ({paused[0]["browser"]} {paused[0]["url"][:80]})')
            else:
                quiet_since = None
                # Sync external pause state if user manually paused? no-op.
            time.sleep(0.08)
        except Exception as e:
            log(f'err {type(e).__name__}: {e}')
            time.sleep(0.2)


if __name__ == '__main__':
    main()
