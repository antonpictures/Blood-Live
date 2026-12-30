#!/usr/bin/env python3
"""Capture TikTok LIVE Studio's chat panel DOM over CDP.

Two jobs:
1. Host chat lines: TikTokLive skips the host's own comments typed in Studio,
   so "I love you Iceman" from @igeorgeanton is emitted as an admin control
   line:  <epoch_ms>|comment|igeorgeanton|<text>
2. Viewer fallback: when the TikTokLive websocket bridge is rate-limited
   (heartbeat stale > 20s), viewer comments and joins seen in the Studio chat
   panel are emitted in the same format as chat_bridge_tt.py:
     <epoch_ms>|comment|<handle>|<text>
     <epoch_ms>|join|<handle>|<display>
   Viewer chat is skipped while TikTokLive is healthy to avoid duplicates.
3. "Say hi to <user>" wave commands: clicks Studio's Say hi button.

On start, existing DOM comments are marked as seen so old lines are not replayed.
Pass --emit-existing to emit them once (useful for testing).
"""
import json
import os
import sys
import time
import urllib.request

import websocket

EVENTS = '/tmp/blood-live-events.txt'
WAVE_CMD = '/tmp/blood-live-wave-cmd.txt'
WAVE_RESULT = '/tmp/blood-live-wave-result.txt'
CHAT_CMD = '/tmp/blood-live-chat-cmd.txt'
CHAT_RESULT = '/tmp/blood-live-chat-result.txt'
HEARTBEAT = '/tmp/blood-live-tt-heartbeat'
LOG = '/tmp/blood-live-capture/studio_chat_bridge.log'
CDP = 'http://127.0.0.1:9222/json/list'
HOST_HANDLE = 'igeorgeanton'
HOST_NAMES = {'george anton', 'igeorgeanton', 'georgeanton'}
JOIN_DEDUPE_S = 900.0

# Marks every comment/join node with data-blood-seen="1" and returns newly seen
# ones. With SEED=true it only marks existing nodes and returns [].
JS = r"""
(() => {
  const seed = __SEED__;
  const out = [];
  const nodes = document.querySelectorAll('div[class*="menu-wrapper--comment"]');
  nodes.forEach((el) => {
    if (el.dataset && el.dataset.bloodSeen === '1') return;
    if (el.dataset) el.dataset.bloodSeen = '1';
    if (seed) return;
    const un = el.querySelector('[class*="username-"]');
    const mc = el.querySelector('[class*="msg-content-"]');
    const name = un ? (un.innerText || un.textContent || '').trim() : '';
    let text = mc ? (mc.innerText || mc.textContent || '').trim() : '';
    text = text.replace(/^["“”]+|["“”]+$/g, '').trim();
    if (name && text) out.push({kind: 'comment', name: name, text: text});
  });
  const rows = document.querySelectorAll('div[class*="menu-wrapper"]');
  rows.forEach((el) => {
    if (el.className && String(el.className).includes('menu-wrapper--comment')) return;
    const txt = el.innerText || el.textContent || '';
    if (!/joined/i.test(txt)) return;
    if (el.dataset && el.dataset.bloodJoinSeen === '1') return;
    if (el.dataset) el.dataset.bloodJoinSeen = '1';
    if (seed) return;
    const un = el.querySelector('[class*="username-"]');
    const name = un ? (un.innerText || un.textContent || '').trim() : '';
    if (name) out.push({kind: 'join', name: name, text: name});
  });
  return out;
})()
"""


CHAT_JS = r"""
(() => {
  const text = __TEXT__;
  const ed = document.querySelector('.tt-live-editor-textarea');
  if (!ed) return 'no-editor';
  ed.focus();
  try {
    ed.innerText = '';
    document.execCommand('insertText', false, text);
  } catch (e) {
    ed.innerText = text;
  }
  ed.dispatchEvent(new InputEvent('input', {bubbles: true, data: text, inputType: 'insertText'}));
  const btn = document.querySelector('button[aria-label="Send comment"]');
  if (!btn) return 'no-send';
  btn.click();
  return 'sent:' + text.length;
})()
"""

WAVE_JS = r"""
(() => {
  const target = __TARGET__;
  const tl = target.toLowerCase();
  const rows = [...document.querySelectorAll('div[class*="menu-wrapper"]')];
  const matches = [];
  for (const row of rows) {
    const txt = row.innerText || '';
    if (!/joined/i.test(txt)) continue;
    const un = row.querySelector('[class*="username-"]');
    const name = (un ? (un.innerText || un.textContent || '') : '').trim();
    if (!name) continue;
    const nl = name.toLowerCase();
    if (nl === tl) matches.unshift({row, name, exact: true});
    else if (nl.includes(tl) || tl.includes(nl)) matches.push({row, name, exact: false});
  }
  if (!matches.length) return 'not-found';
  const pick = matches[0];
  const btn = [...pick.row.querySelectorAll('button')].find(b => /say hi/i.test(b.innerText || b.textContent || ''));
  if (!btn) return 'no-button:' + pick.name;
  btn.click();
  return 'clicked:' + pick.name;
})()
"""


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


def norm_text(value):
    return ' '.join(str(value or '').strip().lower().split())


def tt_alive():
    """True when chat_bridge_tt.py has a live TikTokLive websocket heartbeat."""
    try:
        raw = open(HEARTBEAT, errors='replace').read().strip()
        return int(raw) > 0 and (time.time() - int(raw)) < 20.0
    except Exception:
        return False


def emit(line):
    try:
        with open(EVENTS, 'a') as f:
            f.write(line)
    except Exception as ex:
        log(f"write err {ex}")
    log(line.strip()[:180])


def find_main():
    try:
        with urllib.request.urlopen(CDP, timeout=2) as r:
            targets = json.load(r)
    except Exception:
        return None
    for t in targets:
        if t.get('type') == 'page' and 'main/index.html' in t.get('url', ''):
            return t
    return None


def eval_js(ws, expr):
    msg = {'id': 1, 'method': 'Runtime.evaluate', 'params': {
        'expression': expr, 'returnByValue': True, 'awaitPromise': True,
    }}
    ws.send(json.dumps(msg))
    while True:
        resp = json.loads(ws.recv())
        if resp.get('id') == 1:
            res = resp.get('result', {})
            if 'exceptionDetails' in res:
                return None
            return res.get('result', {}).get('value')


def main():
    emit_existing = '--emit-existing' in sys.argv
    joined_seen = {}
    recent_sent = []   # (timestamp, normalized text) for our own typed chat echoes
    log("=== Studio chat bridge start ===")
    while True:
        t = find_main()
        if not t:
            time.sleep(1.5)
            continue
        try:
            ws = websocket.create_connection(
                t['webSocketDebuggerUrl'], timeout=8,
                max_size=4 * 1024 * 1024, suppress_origin=True)
        except Exception:
            time.sleep(1.5)
            continue
        log(f"connected page={t.get('id','')[:10]}")
        first_poll = True
        try:
            while True:
                seed_flag = 'true' if (first_poll and not emit_existing) else 'false'
                js = JS.replace('__SEED__', seed_flag)
                items = eval_js(ws, js)
                first_poll = False
                if items is None:
                    break
                tt_ok = tt_alive()
                for it in items:
                    kind = it.get('kind', 'comment')
                    name = clean(it.get('name', ''), 80)
                    text = clean(it.get('text', ''), 200)
                    if not name or not text:
                        continue
                    is_host = name.lower() in HOST_NAMES
                    now_ms = int(time.time() * 1000)
                    if kind == 'comment':
                        # The station types its own replies into Studio chat under George's
                        # account. Never feed those echoes back as George/admin comments.
                        ntxt = norm_text(text)
                        now_s = time.time()
                        recent_sent[:] = [(ts, tx) for (ts, tx) in recent_sent if now_s - ts < 45.0]
                        echo = False
                        for ri, (ts, tx) in enumerate(recent_sent):
                            if tx == ntxt:
                                echo = True
                                recent_sent.pop(ri)
                                break
                        if echo:
                            log(f"[chat] echo suppressed: {text[:80]}")
                            continue
                        if is_host:
                            emit(f"{now_ms}|comment|{HOST_HANDLE}|{text}\n")
                        elif not tt_ok:
                            emit(f"{now_ms}|comment|{clean(name.lstrip('@'), 40)}|{text}\n")
                    elif kind == 'join':
                        if is_host or tt_ok:
                            continue
                        key = name.lower()
                        now = time.time()
                        if now - joined_seen.get(key, 0.0) < JOIN_DEDUPE_S:
                            continue
                        joined_seen[key] = now
                        handle = clean(name.lstrip('@'), 40)
                        emit(f"{now_ms}|join|{handle}|{name}\n")
                try:
                    if os.path.exists(WAVE_CMD):
                        target = clean(open(WAVE_CMD, errors='replace').read(), 60)
                        try:
                            os.remove(WAVE_CMD)
                        except Exception:
                            pass
                        if target:
                            wjs = WAVE_JS.replace('__TARGET__', json.dumps(target))
                            res = eval_js(ws, wjs)
                            log(f"[wave] {target} -> {res}")
                            try:
                                with open(WAVE_RESULT, 'w') as wf:
                                    wf.write(f"{target}|{res}\n")
                            except Exception:
                                pass
                except Exception as ex:
                    log(f"wave err {type(ex).__name__}: {str(ex)[:120]}")
                try:
                    if os.path.exists(CHAT_CMD):
                        text = clean(open(CHAT_CMD, errors='replace').read(), 200)
                        try:
                            os.remove(CHAT_CMD)
                        except Exception:
                            pass
                        if text:
                            cjs = CHAT_JS.replace('__TEXT__', json.dumps(text))
                            res = eval_js(ws, cjs)
                            log(f"[chat] {res}")
                            if str(res).startswith('sent:'):
                                recent_sent.append((time.time(), norm_text(text)))
                            try:
                                with open(CHAT_RESULT, 'w') as cf:
                                    cf.write(f"{res}|{text[:80]}\n")
                            except Exception:
                                pass
                except Exception as ex:
                    log(f"chat err {type(ex).__name__}: {str(ex)[:120]}")
                time.sleep(0.4)
        except Exception as ex:
            log(f"loop err {type(ex).__name__}: {str(ex)[:120]}")
        try:
            ws.close()
        except Exception:
            pass
        time.sleep(1.0)


if __name__ == '__main__':
    main()
