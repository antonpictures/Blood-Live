#!/usr/bin/env python3
"""Drive TikTok LIVE Studio to GO LIVE through CDP (no screenshots, no OS dialogs).

Handles:
  * the "You're on LIVE now ... End LIVE / Continue LIVE" modal left after a restart
  * the lobby "Go LIVE" button -> setup page -> bottom "Go LIVE" button
  * verifying the real `blood-live live` process is running (not a transient match)
"""
import json, subprocess, sys, time, urllib.request

LIVE_MARK = './blood-live live'

def targets():
    try:
        with urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=3) as r:
            return json.load(r)
    except Exception:
        return []

def blood_running():
    try:
        out = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout
    except Exception:
        return False
    for line in out.splitlines():
        if LIVE_MARK in line and 'auto_go_live' not in line and 'launch_station' not in line:
            return True
    return False

class CDP:
    def __init__(self, url):
        import websocket
        self.ws = websocket.create_connection(url, timeout=10, suppress_origin=True)
        self.n = 0
    def send(self, method, params=None):
        self.n += 1
        i = self.n
        self.ws.send(json.dumps({'id': i, 'method': method, 'params': params or {}}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('id') == i:
                if 'error' in m:
                    raise RuntimeError(m['error'])
                return m.get('result', {})
    def ev(self, expr):
        r = self.send('Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return (r.get('result', {}) or {}).get('value', '')
    def js_click(self, text):
        """Dispatch a real DOM click on the visible button with this exact text."""
        r = self.ev("""(function(){var bs=Array.from(document.querySelectorAll('button'));
          for(var i=0;i<bs.length;i++){var e=bs[i];
            if((e.innerText||'').trim()===%s){var r=e.getBoundingClientRect();
              if(r.width>0&&r.height>0){e.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,view:window}));
                return 'clicked';}}}
          return '';})()""" % json.dumps(text))
        return r == 'clicked'
    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass

def dismiss_restart_modal():
    """Click End LIVE in the Studio modal OR the main window if it is asking.

    This must run BEFORE Blood Live is spawned (a stale Studio live state otherwise
    leaves the "You're on LIVE now / End LIVE / Continue LIVE" dialog for the user).
    It scans every CDP target, not just the separate modal window.
    """
    for t in targets():
        try:
            c = CDP(t['webSocketDebuggerUrl'])
            text = c.ev("document.body.innerText || ''")
            if 'End LIVE' in text and ('Continue LIVE' in text or 'on LIVE now' in text):
                ok = c.js_click('End LIVE')
                c.close()
                if ok:
                    print('auto_go_live: dismissed End LIVE modal', flush=True)
                    return True
            c.close()
        except Exception:
            pass
    return False

def main():
    deadline = time.time() + 90
    c = None
    last_click = 0.0
    last_note = 0.0
    while time.time() < deadline:
        if blood_running():
            print('auto_go_live: Blood Live started', flush=True)
            return 0
        if dismiss_restart_modal():
            time.sleep(1.2)
            continue
        # main target connection (reconnect if the page reloads)
        ts = targets()
        main = None
        for t in ts:
            if 'main/index.html' in t.get('url', ''):
                main = t
                break
        if not main:
            time.sleep(0.8)
            continue
        try:
            # keep one connection; reconnect every iteration is fine (short-lived)
            c = CDP(main['webSocketDebuggerUrl'])
            if time.time() - last_click > 3.0:
                if c.js_click('Go LIVE'):
                    last_click = time.time()
                    print('auto_go_live: clicked Go LIVE', flush=True)
                elif time.time() - last_note > 12.0:
                    last_note = time.time()
                    body = ''
                    try:
                        body = c.ev("(document.body.innerText||'').replace(/\\s+/g,' ').slice(0,80)")
                    except Exception:
                        pass
                    print('auto_go_live: waiting for Go LIVE button; studio shows: %r' % body, flush=True)
            c.close()
        except Exception:
            try:
                c.close()
            except Exception:
                pass
        time.sleep(0.7)
    print('auto_go_live: timed out waiting for Blood Live', flush=True)
    return 1

if __name__ == '__main__':
    sys.exit(main())
