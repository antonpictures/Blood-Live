#!/usr/bin/env python3
"""Muse tab bridge — automatic data transfer from the Muse web app (muse.ai in Chrome)
into Blood Live, with no clicks.

It reads the latest assistant reply from the open Muse tab via AppleScript
(`Google Chrome` -> `execute javascript`; Chrome must have View > Developer >
Allow JavaScript from Apple Events enabled, which is on for this Mac), waits until
the reply stops changing, and sends it into Blood Live through the connector:

  mode=drop (default) -> POST /api/muse/drop {"text": ...}
        The text is included in the live Muse's system prompt as
        "TEXT TRANSFERRED FROM THE ARCHITECT". Nothing is spoken automatically.
        Say "Muse, speak the transfer" on air to have MUSE read it verbatim.
  mode=say  -> POST /api/admin {"text": ..., "host": "MUSE"}
        MUSE speaks the transferred text on air immediately (verbatim, TTS).
  mode=both -> drop then say.

Config file: muse_tab.txt (optional, defaults shown):
  mode=drop
  match=muse.ai
  poll=2
  max_chars=400
  api=http://127.0.0.1:8787
  key_file=/Users/ioanganton/.config/blood-live/connector_key
  state=/tmp/blood-live-muse-tab-state.json
  log=/tmp/blood-live-muse-tab.log

Old messages are baselined on start (never replayed). Only new assistant replies
after the bridge starts are transferred.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / 'muse_tab.txt'
DEFAULT_API = os.environ.get('BLOOD_LIVE_API', 'http://127.0.0.1:8787')
DEFAULT_KEY_FILE = Path.home() / '.config' / 'blood-live' / 'connector_key'
DEFAULT_STATE = Path('/tmp/blood-live-muse-tab-state.json')
DEFAULT_LOG = Path('/tmp/blood-live-muse-tab.log')

JS_READ = (
    "(() => {"
    " const all=[...document.querySelectorAll('[data-message-item=\"true\"]')];"
    " const msgs=[...document.querySelectorAll('div[class*=\"group/msg\"]')];"
    " const isUser = m => String(m.className).includes('ms-auto') || /^You:\\s*\\n?/.test((m.innerText||'').trim());"
    " const assistants = msgs.filter(m => !isUser(m));"
    " const last = assistants[assistants.length-1];"
    " let secret='';"
    " const scan = all.length ? all : msgs;"
    " for (const m of scan) {"
    "   const t=(m.innerText||'').trim();"
    "   if (t.includes('I am Muse, official agent') && t.includes('See you on the other side')) secret=t;"
    " }"
    " if (!secret) {"
    "   for (const m of scan) {"
    "     const t=(m.innerText||'').trim();"
    "     const k=t.indexOf('Here phrase again:');"
    "     if (k>=0) secret=t.slice(k+'Here phrase again:'.length).trim();"
    "   }"
    " }"
    " if (!secret) {"
    "   for (const m of scan) {"
    "     const t=(m.innerText||'').trim();"
    "     if (/This is the data transport/i.test(t)) { const q=t.indexOf('Humans argue past kill-switches'); secret=(q>=0 ? t.slice(q) : t).trim(); }"
    "   }"
    " }"
    " return JSON.stringify({found:true, url:location.href, title:document.title,"
    " count: assistants.length, text: last ? (last.innerText||'').trim() : '', secret: secret,"
    " streaming: !!(document.querySelector('[aria-label=\"Stop generating\"],[data-testid*=\"stop\"]'))});"
    " })()"
)

APPLESCRIPT_TEMPLATE = '''
tell application "Google Chrome"
  set js to "__JS__"
  repeat with w in windows
    repeat with t in tabs of w
      if (URL of t) contains "__MATCH__" then
        return execute t javascript js
      end if
    end repeat
  end repeat
  return "{\\"found\\": false}"
end tell
'''


def log(msg, log_path=DEFAULT_LOG):
    try:
        with open(log_path, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def read_text(path, default=''):
    try:
        return Path(path).read_text(errors='replace').strip()
    except Exception:
        return default


def load_config(path):
    cfg = {
        'mode': 'drop',
        'match': 'muse.ai',
        'poll': '2',
        'max_chars': '400',
        'api': DEFAULT_API,
        'key_file': str(DEFAULT_KEY_FILE),
        'state': str(DEFAULT_STATE),
        'log': str(DEFAULT_LOG),
        'append': 'false',
    }
    raw = read_text(path, '')
    for line in raw.splitlines():
        l = line.strip()
        if not l or l.startswith('#') or '=' not in l:
            continue
        k, _, v = l.partition('=')
        cfg[k.strip()] = v.strip()
    return cfg


def read_tab(match='muse.ai', timeout=15):
    """Ask Chrome for the latest assistant message. Returns dict or None."""
    js = JS_READ.replace('\\', '\\\\').replace('"', '\\"')
    match_esc = str(match).replace('\\', '\\\\').replace('"', '\\"')
    script = APPLESCRIPT_TEMPLATE.replace('__JS__', js).replace('__MATCH__', match_esc)
    try:
        out = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        log(f'tab read error: {type(e).__name__}: {str(e)[:120]}')
        return None
    if out.returncode != 0:
        log(f'tab read rc={out.returncode}: {(out.stderr or "").strip()[:160]}')
        return None
    raw = (out.stdout or '').strip()
    try:
        data = json.loads(raw)
    except Exception:
        log(f'tab read bad json: {raw[:120]}')
        return None
    if not isinstance(data, dict) or not data.get('found'):
        return {'found': False}
    return data


def clean_text(text, max_chars=400):
    text = str(text or '')
    text = re.sub(r'https?://\S+|www\.\S+', '', text, flags=re.I)
    text = text.replace('**', '').replace('`', '')
    text = text.replace('\r', ' ').replace('\n', ' ')
    text = ' '.join(text.split()).strip()
    if max_chars and len(text) > max_chars:
        cut = text[:max_chars]
        if ' ' in cut:
            cut = cut[:cut.rfind(' ')]
        text = cut.rstrip(' ,;:-') + '…'
    return text


def signature(text):
    return hashlib.sha256(str(text or '').encode('utf-8')).hexdigest()[:16]


def load_state(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return {}


def save_state(path, state):
    try:
        Path(path).write_text(json.dumps(state))
    except Exception:
        pass


def post_json(url, payload, headers=None, timeout=10):
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=data, method='POST', headers={
        'Content-Type': 'application/json', **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8') or '{}')
        except Exception:
            return e.code, {'ok': False, 'error': str(e)}


def build_drop(text, secret=''):
    """Drop file content: the secret phrase (exact words from Muse) when known, then the
    latest Muse reply. The SECRET PHRASE header is always present when a secret is known."""
    text = str(text or '').strip()
    secret = str(secret or '').strip()
    if secret:
        if text and text != secret:
            return ("SECRET PHRASE (exact words from Muse):\n" + secret +
                    "\n\nLATEST MUSE MESSAGE:\n" + text)
        return "SECRET PHRASE (exact words from Muse):\n" + secret
    return text


class MuseTabBridge:
    def __init__(self, cfg=None, reader=None):
        c = dict(cfg or {})
        self.mode = str(c.get('mode', 'drop')).strip().lower() or 'drop'
        self.match = str(c.get('match', 'muse.ai'))
        self.poll = float(c.get('poll', 2) or 2)
        self.max_chars = int(c.get('max_chars', 400) or 400)
        self.api = str(c.get('api', DEFAULT_API)).rstrip('/')
        self.key = read_text(c.get('key_file', DEFAULT_KEY_FILE), '')
        self.state_path = Path(c.get('state', DEFAULT_STATE))
        self.log_path = Path(c.get('log', DEFAULT_LOG))
        self.append = str(c.get('append', 'false')).lower() in ('1', 'true', 'yes')
        self.reader = reader or (lambda: read_tab(self.match))
        self.state = load_state(self.state_path)
        self.baseline_done = bool(self.state.get('baseline_done'))
        self.last_sig = str(self.state.get('last_sig', ''))
        self.pending_text = ''
        self.pending_sig = ''
        self.pending_seen = 0

    def _log(self, msg):
        log(msg, self.log_path)

    def _save(self):
        self.state.update({
            'baseline_done': self.baseline_done,
            'last_sig': self.last_sig,
            'last_preview': self.state.get('last_preview', ''),
            'updated_at': int(time.time()),
        })
        save_state(self.state_path, self.state)

    def _headers(self):
        return {'Authorization': f'Bearer {self.key}'} if self.key else {}

    def _send_drop(self, text):
        code, resp = post_json(self.api + '/api/muse/drop', {'text': text, 'append': self.append}, self._headers())
        if code != 200 or not (resp or {}).get('ok'):
            self._log(f'drop failed ({code}): {str(resp)[:140]}')
            return False
        self._log(f'drop ok: {len(text)} chars')
        return True

    def _send(self, text, secret=''):
        """Transfer text to Blood Live according to mode. Returns True on success."""
        clean = clean_text(text, self.max_chars)
        if not clean:
            return False
        ok = True
        if self.mode in ('drop', 'both'):
            ok = self._send_drop(build_drop(text, secret))
        if self.mode in ('say', 'both'):
            code, resp = post_json(self.api + '/api/admin', {'text': clean, 'host': 'MUSE'}, self._headers())
            if code != 200 or not (resp or {}).get('ok'):
                self._log(f'say failed ({code}): {str(resp)[:140]}')
                ok = False
            else:
                self._log(f'say queued: {clean[:100]}')
        return ok

    def poll_once(self):
        """One poll. Returns ('baseline'|'waiting'|'sent'|'same'|'none'|'error', text)."""
        data = self.reader()
        if data is None:
            return ('error', '')
        if not data.get('found'):
            return ('none', '')
        text = str(data.get('text') or '').strip()
        secret = str(data.get('secret') or '').strip()
        if not text:
            return ('none', '')
        sig = signature(text + '\n' + secret)
        if not self.baseline_done:
            self.baseline_done = True
            self.last_sig = sig
            self.state['last_preview'] = clean_text(text, 120)
            # Keep the drop file in sync with the latest Muse reply on start, but never speak
            # old history (baseline is context only).
            if self.mode in ('drop', 'both'):
                self._send_drop(build_drop(text, secret))
            self._save()
            self._log(f'baseline: {len(text)} chars ({sig})')
            return ('baseline', text)
        if sig == self.last_sig:
            self.pending_text = ''
            self.pending_sig = ''
            self.pending_seen = 0
            return ('same', text)
        # New message: wait until the text is stable for 2 consecutive polls (not streaming).
        if data.get('streaming'):
            self.pending_text = text
            self.pending_sig = sig
            self.pending_seen = 0
            return ('waiting', text)
        if sig != self.pending_sig:
            self.pending_text = text
            self.pending_sig = sig
            self.pending_seen = 1
            self._log(f'new Muse reply detected ({len(text)} chars) — stabilising')
            return ('waiting', text)
        self.pending_seen += 1
        if self.pending_seen < 2:
            return ('waiting', text)
        ok = self._send(text, secret)
        if ok:
            self.last_sig = sig
            self.state['last_preview'] = clean_text(text, 120)
            self.pending_text = ''
            self.pending_sig = ''
            self.pending_seen = 0
            self._save()
            self._log(f'sent ({self.mode}): {self.state["last_preview"]}')
            return ('sent', text)
        self._log('send failed — will retry on next poll')
        return ('error', text)

    def run_forever(self):
        self._log(f'=== muse tab bridge start (mode={self.mode}, match={self.match}, poll={self.poll}s, api={self.api}) ===')
        if not self.key:
            self._log(f'warning: no connector key at {DEFAULT_KEY_FILE}')
        while True:
            try:
                self.poll_once()
            except Exception as e:
                self._log(f'poll err {type(e).__name__}: {str(e)[:140]}')
            time.sleep(max(0.5, self.poll))


def main():
    ap = argparse.ArgumentParser(description='Muse tab bridge: muse.ai Chrome tab -> Blood Live')
    ap.add_argument('--config', default=str(DEFAULT_CONFIG))
    ap.add_argument('--mode', default='', help='drop|say|both (overrides config)')
    ap.add_argument('--once', action='store_true', help='one poll, print result')
    ap.add_argument('--latest', action='store_true', help='read the current latest Muse reply and print')
    ap.add_argument('--send-latest', action='store_true', help='send the current latest Muse reply now (manual)')
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.mode:
        cfg['mode'] = args.mode
    bridge = MuseTabBridge(cfg)
    if args.latest:
        data = read_tab(bridge.match)
        print(json.dumps(data or {}, indent=1)[:3000])
        return 0
    if args.send_latest:
        data = read_tab(bridge.match)
        text = str((data or {}).get('text') or '')
        if not text:
            print('no assistant text found')
            return 1
        ok = bridge._send(text)
        print('sent' if ok else 'failed')
        return 0 if ok else 1
    if args.once:
        res = bridge.poll_once()
        print(res[0], (res[1] or '')[:300])
        return 0
    bridge.run_forever()
    return 0


if __name__ == '__main__':
    sys.exit(main())
