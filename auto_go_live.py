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
    def reload(self):
        try:
            self.ws.send(json.dumps({'id': 9999, 'method': 'Page.reload'}))
        except Exception:
            pass
    def has_button(self, text):
        """True when a visible button with this exact text exists."""
        r = self.ev("""(function(){var bs=Array.from(document.querySelectorAll('button'));
          for(var i=0;i<bs.length;i++){var e=bs[i];
            if((e.innerText||'').trim()===%s){var r=e.getBoundingClientRect();
              if(r.width>0&&r.height>0&&!e.disabled) return 'yes';}}
          return '';})()""" % json.dumps(text))
        return r == 'yes'
    def click_button(self, text):
        """Trusted mouse click (CDP Input.dispatchMouseEvent) on the visible button
        with this exact text. A synthetic JS MouseEvent can leave Studio's Go-LIVE
        setup route blank; a trusted click renders the studio view properly."""
        pos = self.ev("""(function(){var bs=Array.from(document.querySelectorAll('button'));
          for(var i=0;i<bs.length;i++){var e=bs[i];
            if((e.innerText||'').trim()===%s&&!e.disabled){var r=e.getBoundingClientRect();
              if(r.width>0&&r.height>0) return JSON.stringify({x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)});}}
          return '';})()""" % json.dumps(text))
        if not pos:
            return False
        try:
            pt = json.loads(pos)
        except Exception:
            return False
        x, y = pt.get('x', 0), pt.get('y', 0)
        if x <= 0 or y <= 0:
            return False
        for tp in ('mouseMoved', 'mousePressed', 'mouseReleased'):
            try:
                self.send('Input.dispatchMouseEvent', {'type': tp, 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})
            except Exception:
                return False
        return True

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
    deadline = time.time() + 150
    c = None
    last_click = 0.0
    last_note = 0.0
    # The lobby "Go LIVE" button appears before the app is fully hydrated; clicking
    # it too early wedges the setup route on a blank screen. Require the button to
    # stay visible for 12 consecutive seconds before the first click.
    seen_since = 0.0
    blank_since = 0.0
    last_reload = 0.0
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
            txt = c.ev("document.body.innerText||''")
            if len(txt.strip()) < 120:
                if blank_since == 0.0:
                    blank_since = time.time()
                if time.time() - blank_since > 6.0 and time.time() - last_reload > 15.0:
                    c.reload()
                    last_reload = time.time()
                    blank_since = 0.0
                    print('auto_go_live: Studio main window blank — reloaded it', flush=True)
                    time.sleep(4.0)
                    c.close()
                    continue
            else:
                blank_since = 0.0
            has_go = c.has_button('Go LIVE')
            if has_go:
                if seen_since == 0.0:
                    seen_since = time.time()
            else:
                seen_since = 0.0
            if has_go and time.time() - seen_since >= 12.0 and time.time() - last_click > 3.0:
                clicked = c.click_button('Go LIVE')
                if clicked:
                    last_click = time.time()
                    seen_since = 0.0
                    print('auto_go_live: clicked Go LIVE (trusted mouse)', flush=True)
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
