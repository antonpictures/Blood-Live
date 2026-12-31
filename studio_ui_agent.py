#!/usr/bin/env python3
"""studio_ui_agent.py — keep TikTok LIVE Studio clean, without ever going live.

Studio throws blocking dialogs in front of the operator:
  * "You're on LIVE now — Continue LIVE / End LIVE" (appears when Studio thinks a
    live is running elsewhere, which is exactly our RTMP push),
  * "What's new" cards, Co-host promo panels, upgrade nags.

Those cover the chat box the bridges type into and they scare whoever is on
camera. This agent dismisses them with **Escape / the close X only**. It never
clicks Continue LIVE (that hands the stream to Studio), never clicks End LIVE
(that can end the live we are pushing), never clicks Go Live or Start Stream.

CDP only: Studio is started by STATION with --remote-debugging-port=9222.

  python3 studio_ui_agent.py --once     # one sweep, print what it found
  python3 studio_ui_agent.py            # watch every 2 s while Studio runs
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import websocket

LOG = Path('/tmp/blood-live-studio-ui.log')

PROBE = r"""
(() => {
  const t = document.body.innerText || '';
  const dlg = [...document.querySelectorAll('[role=dialog],[aria-modal=true],.semi-modal,.ant-modal,.tiktok-modal')];
  const dlgTxt = dlg.map(e => e.innerText || '').join(' ');
  const btns = [...document.querySelectorAll('button,[role=button],div[aria-label]')];
  const txt = (e) => (e.innerText || '').trim();
  const has = (s) => btns.some(b => txt(b) === s);
  const closeBtn = btns.find(b => {
    const a = (b.getAttribute('aria-label') || '').toLowerCase();
    const s = txt(b);
    return a === 'close' || a === 'dismiss' || s === '✕' || s === '×' || s === 'X';
  });
  return JSON.stringify({
    live_modal: /You're on LIVE now|already on LIVE/i.test(t),
    continue_live: has('Continue LIVE'),
    end_live: has('End LIVE'),
    what_new: /What's new/i.test(dlgTxt),
    cohost: /Suggested creators|Quick invites/i.test(t),
    has_close: !!closeBtn,
    dialogs: document.querySelectorAll('[role=dialog]').length
  });
})()
"""

DISMISS = r"""
(() => {
  const out = [];
  const btns = [...document.querySelectorAll('button,[role=button],div[aria-label]')];
  const txt = (e) => (e.innerText || '').trim();
  // Never End LIVE / Continue LIVE: only Escape and close buttons.
  for (const b of btns) {
    const a = (b.getAttribute('aria-label') || '').toLowerCase();
    const s = txt(b);
    const safe = (a === 'close' || a === 'dismiss' || s === '✕' || s === '×' || s === 'X');
    if (safe) {
      const r = b.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) { b.click(); out.push('close'); }
    }
  }
  // Only press Escape when a real modal dialog is open: a global Escape cancels
  // the Go-LIVE setup route and leaves the Studio main window blank.
  const modalOpen = document.querySelectorAll('[role=dialog],[aria-modal=true],.semi-modal,.ant-modal,.tiktok-modal').length > 0;
  if (modalOpen) {
    for (const k of ['Escape', 'Esc']) {
      document.dispatchEvent(new KeyboardEvent('keydown', {key: k, keyCode: 27, which: 27, bubbles: true}));
      document.dispatchEvent(new KeyboardEvent('keyup', {key: k, keyCode: 27, which: 27, bubbles: true}));
    }
  }
  if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
  return JSON.stringify({actions: out});
})()
"""


CLICK = r"""
(() => {
  const label = __LABEL__;
  const want = label.trim().toLowerCase();
  const cands = [...document.querySelectorAll('button,[role=button],div,span')];
  const hit = cands.find(e => {
    const s = (e.innerText || '').trim().toLowerCase();
    if (s !== want) return false;
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  });
  if (!hit) return JSON.stringify({clicked: false});
  if (/go live|end live|continue live|start stream|end stream/i.test(want)) {
    return JSON.stringify({clicked: false, refused: want});
  }
  const target = hit.closest('button,[role=button],.tool-item-mW0BTL') || hit;
  target.click();
  return JSON.stringify({clicked: true, label: label, tag: target.tagName});
})()
"""

FIND = r"""
(() => {
  const q = __QUERY__;
  const inputs = [...document.querySelectorAll('input')].filter(e => {
    const a = ((e.getAttribute('aria-label') || '') + ' ' + (e.placeholder || '') +
               ' ' + (e.type || '')).toLowerCase();
    return a.includes('search') || e.type === 'search' || e.type === 'text';
  });
  const box = inputs[0];
  if (!box) return JSON.stringify({error: 'no search box', inputs: inputs.length});
  box.focus();
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  setter.call(box, q);
  box.dispatchEvent(new Event('input', {bubbles: true}));
  box.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', keyCode: 13, bubbles: true}));
  return JSON.stringify({typed: q});
})()
"""

LIST = r"""
(() => {
  const out = [];
  const btns = [...document.querySelectorAll('button,[role=button]')];
  for (const b of btns) {
    const label = (b.innerText || '').trim();
    if (!/^(invite|join|send)$/i.test(label)) continue;
    let row = b.parentElement;
    for (let i = 0; i < 5 && row; i++) {
      const name = (row.innerText || '').split('\n')[0].trim();
      if (name && name.length > 1 && name.length < 60) {
        out.push({name: name, action: label, enabled: !b.disabled});
        break;
      }
      row = row.parentElement;
    }
  }
  const seen = new Set();
  const uniq = out.filter(x => (seen.has(x.name) ? false : (seen.add(x.name), true)));
  return JSON.stringify({creators: uniq.slice(0, 12)});
})()
"""


COHOST_STATE = r"""
(() => {
  const t = document.body.innerText || '';
  const btns = [...document.querySelectorAll('button,[role=button]')];
  const has = (re) => btns.some(b => re.test((b.innerText || '').trim()));
  const panel = /Co-host/i.test(t) && /Suggested creators|Quick invites|Friends/i.test(t);
  return JSON.stringify({
    panel: panel,
    connecting: /Connecting in|Looking for creators to co-host/i.test(t),
    connected: /Co-host joined|is now co-hosting|Connected/i.test(t),
    can_send: has(/^Send$/i),
    can_cancel: has(/^Cancel$/i),
    invites: btns.filter(b => /^Invite$/i.test((b.innerText || '').trim())).length
  });
})()
"""

QUICK_SEND = r"""
(() => {
  const btns = [...document.querySelectorAll('button,[role=button]')];
  const t = document.body.innerText || '';
  if (/Connecting in|Looking for creators to co-host/i.test(t)) return JSON.stringify({skipped: 'already connecting'});
  const send = btns.find(b => {
    const s = (b.innerText || '').trim();
    if (!/^Send$/i.test(s)) return false;
    const r = b.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  });
  if (!send) return JSON.stringify({sent: false, reason: 'no Quick invites Send button'});
  send.click();
  return JSON.stringify({sent: true});
})()
"""



MULTI_AVAILABLE = r"""
(() => {
  const out = [];
  const btns = [...document.querySelectorAll('button,[role=button]')];
  for (const b of btns) {
    const label = (b.innerText || '').trim();
    if (!/^(Invite|Accept|Accept guest|Allow)$/i.test(label)) continue;
    const cls = String(b.className || '');
    if (/tabItem/i.test(cls) || b.disabled) continue;
    const r = b.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) continue;
    let row = b.parentElement, name = '';
    for (let i = 0; i < 5 && row; i++) {
      const t = (row.innerText || '').split('\n').map(x => x.trim()).filter(Boolean);
      const other = t.find(x => !/^(Invite|Accept|Accept guest|Allow|Refresh|History|Settings|Introduction|Disconnect all|Manage guests|No guest requests yet|Invite viewers or friends to join LIVE as guests\.)$/i.test(x));
      if (other && other.length > 1) { name = other.slice(0, 80); break; }
      row = row.parentElement;
    }
    b.click();
    out.push(name || label);
  }
  return JSON.stringify({clicked: out});
})()
"""

MULTI_REFRESH = r"""
(() => {
  const btn = [...document.querySelectorAll('button,[role=button]')].find(b => (b.innerText || '').trim() === 'Refresh');
  if (!btn) return JSON.stringify({refreshed: false});
  const r = btn.getBoundingClientRect();
  if (!(r.width > 0 && r.height > 0)) return JSON.stringify({refreshed: false});
  btn.click();
  return JSON.stringify({refreshed: true});
})()
"""

MATCH_AUTO = r"""
(() => {
  const out = [];
  const btns = [...document.querySelectorAll('button,[role=button]')];
  for (const b of btns) {
    const s = (b.innerText || '').trim();
    if (!/^(Accept|Rematch)$/i.test(s)) continue;
    if (b.disabled) continue;
    const r = b.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) continue;
    b.click();
    out.push(s);
  }
  return JSON.stringify({clicked: out});
})()
"""

def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def studio_tab():
    try:
        tabs = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=3))
    except Exception:
        return None
    for t in tabs:
        if 'main/index.html' in (t.get('url') or ''):
            return t
    return None


def popup_tab():
    """The Multi-guest LIVE popup window target, if it is open."""
    try:
        tabs = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=3))
    except Exception:
        return None
    for t in tabs:
        if 'html/popup/index.html' in (t.get('url') or ''):
            return t
    return None


def cohost_tab():
    """The Co-host invite/join popup window target (popupMulti)."""
    try:
        tabs = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=3))
    except Exception:
        return None
    for t in tabs:
        if 'popupMulti/index.html' in (t.get('url') or ''):
            return t
    return None


_popup_empty_since = 0.0


def heal_popup_multi():
    """Co-host window (popupMulti) is a singleton owned by Studio's main process.
    If it ever renders blank (empty #root), clicking Co-host looks dead. Reload it
    once; if it stays blank, the only cure is restarting TikTok LIVE Studio."""
    global _popup_empty_since
    tab = cohost_tab()
    if not tab:
        _popup_empty_since = 0.0
        return False
    ws = None
    probe = "JSON.stringify({txt:(document.body?(document.body.innerText||'').trim().length:0), kids:(document.querySelector('#root')||{childElementCount:0}).childElementCount})"
    try:
        ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=5, suppress_origin=True)
        info = json.loads(eval_js(ws, probe, mid=41) or '{}')
        if info.get('txt', 0) > 0 or info.get('kids', 0) > 0:
            _popup_empty_since = 0.0
            return False
        now = time.time()
        if not _popup_empty_since:
            _popup_empty_since = now
        if now - _popup_empty_since < 3.0:
            return False
        log('popupMulti is blank — reloading the Co-host window')
        ws.send(json.dumps({'id': 42, 'method': 'Page.reload'}))
        time.sleep(3.0)
        info2 = json.loads(eval_js(ws, probe, mid=43) or '{}')
        if info2.get('txt', 0) > 0 or info2.get('kids', 0) > 0:
            log('popupMulti recovered by reload')
            _popup_empty_since = 0.0
            return True
        log('popupMulti still blank after reload — restart TikTok LIVE Studio')
        _popup_empty_since = now
    except Exception as e:
        log(f'popupMulti heal error: {type(e).__name__}')
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
    return False


def open_multiguest(ws):
    """Open TikTok Studio's Multi-guest LIVE popup if it is not already open."""
    if popup_tab():
        return True
    js = r"""
    (() => {
      const el = [...document.querySelectorAll('span')].find(e => (e.innerText || '').trim() === 'Multi-guest');
      if (!el) return 'no-multi-guest-button';
      const item = el.closest('.tool-item-mW0BTL') || el.parentElement.parentElement;
      item.click();
      return 'clicked-multi-guest';
    })()
    """
    res = eval_js(ws, js, mid=90)
    if res == 'clicked-multi-guest':
        time.sleep(0.8)
    return res


def manage_multiguest(main_ws=None):
    """Keep Multi-guest popup open, refresh its guest list, and invite everyone listed."""
    opened = ''
    if not popup_tab() and main_ws is not None:
        opened = open_multiguest(main_ws)
        time.sleep(1.0)
    tab = popup_tab()
    if not tab:
        if opened:
            log(f'multi-guest: {opened}')
        return
    try:
        pws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=8, suppress_origin=True)
        try:
            txt = eval_js(pws, "(document.body.innerText||'').slice(0,1200)", mid=91) or ''
            res = eval_js(pws, MULTI_AVAILABLE, mid=92) or '{}'
            try:
                clicked = json.loads(res).get('clicked', [])
            except Exception:
                clicked = []
            if clicked:
                log(f'multi-guest invited: {clicked}')
            if 'No viewers or friends to invite' in txt:
                # periodic refresh so a newly-arrived viewer/friend becomes invitable
                now = time.time()
                if now - getattr(manage_multiguest, '_last_refresh', 0) > 10:
                    pws.send(json.dumps({'id': 93, 'method': 'Runtime.evaluate',
                                         'params': {'expression': MULTI_REFRESH, 'returnByValue': True}}))
                    manage_multiguest._last_refresh = now
            elif 'No guest requests yet' in txt:
                now = time.time()
                if now - getattr(manage_multiguest, '_last_refresh', 0) > 15:
                    pws.send(json.dumps({'id': 93, 'method': 'Runtime.evaluate',
                                         'params': {'expression': MULTI_REFRESH, 'returnByValue': True}}))
                    manage_multiguest._last_refresh = now
        finally:
            try:
                pws.close()
            except Exception:
                pass
    except Exception as e:
        log(f'multi-guest manage error: {type(e).__name__}')


COHOST_JOIN = r"""
(() => {
  const out = [];
  const limit = 2;
  const btns = [...document.querySelectorAll('button,[role=button]')];
  for (const b of btns) {
    if (out.length >= limit) break;
    const s = (b.innerText || '').trim();
    if (!/^Join$/i.test(s)) continue;
    const r = b.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) continue;
    let row = b.parentElement, name = '';
    for (let i = 0; i < 6 && row; i++) {
      const t = (row.innerText || '').split('\n').map(x => x.trim()).filter(Boolean);
      const other = t.find(x => !/^(Join|Invite|Co-hosting|Waiting for others|Followers?|Suggested creators|Refresh|Friends|Live match|Solo match invite)$/i.test(x) && x.length > 1);
      if (other) { name = other.slice(0, 60); break; }
      row = row.parentElement;
    }
    b.click();
    out.push(name || 'Join');
  }
  return JSON.stringify({joined: out});
})()
"""

COHOST_SCROLL = r"""
(() => {
  const sc = [...document.querySelectorAll('div')].filter(e => {
    const st = getComputedStyle(e);
    return (st.overflowY === 'auto' || st.overflowY === 'scroll') && e.scrollHeight > e.clientHeight + 10 && e.clientHeight > 120;
  }).sort((a, b) => b.clientHeight - a.clientHeight);
  for (const e of sc) {
    if (e.innerText && /Co-host|Suggested creators|Friends/i.test(e.innerText)) {
      const before = e.scrollTop;
      e.scrollTop = e.scrollTop + Math.max(220, e.clientHeight * 0.8);
      if (e.scrollTop !== before) return JSON.stringify({scrolled: true, to: Math.round(e.scrollTop)});
    }
  }
  if (sc.length) { sc[0].scrollTop += 220; return JSON.stringify({scrolled: true, fallback: true}); }
  return JSON.stringify({scrolled: false});
})()
"""

COHOST_JOIN_STATE = r"""
(() => {
  const btns = [...document.querySelectorAll('button,[role=button]')];
  const vis = (re, r) => btns.filter(b => re.test((b.innerText || '').trim()) && (() => { const x = b.getBoundingClientRect(); return x.width > 0 && x.height > 0; })()).length;
  return JSON.stringify({join: vis(/^Join$/i), invite: vis(/^Invite$/i), panel: /Suggested creators|Quick invites|Friends/i.test(document.body.innerText || '')});
})()
"""


def join_cohost(ws, loops=6):
    """TikTok Studio join flow: Tools -> Co-host (main window), then in the
    Co-host popup window (popupMulti) click every visible Join button on
    creators who are co-hosting, scrolling for more. The main window's DOM
    does not contain the Co-host buttons — the popup does."""
    joined = []
    names_clicked = set()
    # make sure the Co-host window exists (click the Tools button if not)
    if not cohost_tab():
        _ui_click(ws, 'Co-host')
        time.sleep(1.2)
    tab = cohost_tab()
    if not tab:
        log('co-host join: no Co-host popup window found')
        print(json.dumps({'cohost_joined': []}))
        return []
    pws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
    try:
        for _ in range(loops):
            try:
                res = eval_js(pws, COHOST_JOIN, mid=81) or '{}'
                got = json.loads(res).get('joined', [])
            except Exception:
                got = []
            fresh = []
            for g in got:
                if g not in names_clicked:
                    names_clicked.add(g)
                    fresh.append(g)
            if fresh:
                joined += fresh
                time.sleep(0.8)
            if len(joined) >= 3:
                break
            sc = eval_js(pws, COHOST_SCROLL, mid=82) or '{}'
            try:
                more = json.loads(sc).get('scrolled', False)
            except Exception:
                more = False
            if not got and not more:
                break
            time.sleep(0.4)
    finally:
        try:
            pws.close()
        except Exception:
            pass
    if joined:
        log(f'co-host joined: {joined}')
    else:
        log('co-host join: no Join buttons found')
    print(json.dumps({'cohost_joined': joined}))
    return joined


def eval_js(ws, expr, mid=1):
    ws.send(json.dumps({'id': mid, 'method': 'Runtime.evaluate',
                        'params': {'expression': expr, 'returnByValue': True}}))
    while True:
        m = json.loads(ws.recv())
        if m.get('id') == mid:
            return (m.get('result', {}).get('result', {}) or {}).get('value', '')


def close_live_modal_targets():
    """Studio's "You're on LIVE now" dialog is its own window (html/modal/index.html).
    Close that window itself — never click End LIVE or Continue LIVE inside it."""
    try:
        tabs = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=3))
    except Exception:
        return 0
    modals = [t for t in tabs if 'modal/index.html' in (t.get('url') or '')]
    if not modals:
        return 0
    try:
        ver = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/version', timeout=3))
        bws = websocket.create_connection(ver['webSocketDebuggerUrl'], timeout=8, suppress_origin=True)
        for t in modals:
            bws.send(json.dumps({'id': 1, 'method': 'Target.closeTarget',
                                 'params': {'targetId': t.get('id')}}))
            try:
                while True:
                    m = json.loads(bws.recv())
                    if m.get('id') == 1:
                        break
            except Exception:
                pass
        try:
            bws.close()
        except Exception:
            pass
        log(f'closed LIVE modal window(s): {len(modals)}')
    except Exception as e:
        log(f'modal close error: {type(e).__name__}')
    return len(modals)


UI_CMD = Path('/tmp/blood-live-ui-cmd.txt')
EVENTS = Path('/tmp/blood-live-events.txt')


def _ui_click(tab_ws, label):
    """Click a Studio label using the label -> clickable ancestor path."""
    res = eval_js(tab_ws, CLICK.replace('__LABEL__', json.dumps(label)), mid=71)
    log(f'click {label}: {res}')
    return res


def execute_ui_command(cmd, ws=None):
    """Run one explicit command: click:<label>, invite, cohost, multiguest, refresh."""
    cmd = cmd.strip().lower()
    if not cmd:
        return
    tab = studio_tab()
    if not tab:
        return
    if ws is None:
        ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
        own = True
    else:
        own = False
    try:
        if cmd.startswith('click:'):
            label = cmd.split(':', 1)[1].strip()
            if label in ('multi-guest', 'multiguest', 'multi guest'):
                open_multiguest(ws)
            elif label in ('co-host', 'cohost', 'co host'):
                _ui_click(ws, 'Co-host')
                time.sleep(1)
                try:
                    CH = json.loads(eval_js(ws, COHOST_STATE, mid=72) or '{}')
                    if CH.get('panel'):
                        print(eval_js(ws, QUICK_SEND, mid=73))
                except Exception:
                    pass
            elif label.lower() in ('invite', 'refresh') and popup_tab():
                pt = popup_tab()
                pws = websocket.create_connection(pt['webSocketDebuggerUrl'], timeout=8, suppress_origin=True)
                try:
                    print(eval_js(pws, """(() => { const label = __LABEL__; const b = [...document.querySelectorAll('button,[role=button]')].find(x => (x.innerText||'').trim().toLowerCase() === label.toLowerCase()); if (!b) return JSON.stringify({clicked:false}); b.click(); return JSON.stringify({clicked:true,label}); })()""".replace('__LABEL__', json.dumps(label)), mid=77))
                finally:
                    pws.close()
            else:
                _ui_click(ws, label)
        elif cmd in ('multiguest', 'multi-guest', 'multi guest', 'invite', 'invite all', 'invite everybody'):
            open_multiguest(ws)
            time.sleep(0.8)
            manage_multiguest(ws)
            log(f'ui command {cmd} -> multi-guest open/invite sweep')
        elif cmd in ('cohost', 'co-host', 'co host'):
            _ui_click(ws, 'Co-host')
            time.sleep(1)
            try:
                CH = json.loads(eval_js(ws, COHOST_STATE, mid=74) or '{}')
                if CH.get('panel'):
                    print(eval_js(ws, QUICK_SEND, mid=75))
            except Exception:
                pass
        elif cmd in ('join', 'join cohost', 'join co-host', 'join host', 'join all', 'join creators', 'join suggested'):
            join_cohost(ws)
        elif cmd == 'refresh':
            pt = popup_tab()
            if pt:
                pws = websocket.create_connection(pt['webSocketDebuggerUrl'], timeout=8, suppress_origin=True)
                try:
                    print(eval_js(pws, MULTI_REFRESH, mid=76))
                finally:
                    pws.close()
        else:
            _ui_click(ws, cmd)
    finally:
        if own:
            try:
                ws.close()
            except Exception:
                pass


def drain_ui_commands(ws):
    """Explicit commands from Blood/operator: one command per line in the cmd file."""
    try:
        if not UI_CMD.exists():
            return
        raw = UI_CMD.read_text().strip()
        if not raw:
            return
        UI_CMD.write_text('')
        for line in raw.splitlines():
            if line.strip():
                log(f'ui cmd: {line.strip()}')
                execute_ui_command(line.strip(), ws=ws)
    except Exception as e:
        log(f'ui cmd error: {type(e).__name__}')


BUTTON_RE = r"(?:press|push|click|hit|tap|trigger)\s+(?:the\s+)?(?:button\s+)?([a-z0-9][a-z0-9 _-]{1,40}?)(?:\s+button|\s+now|[.!,?]|$)|(multi[-\s]?guest|co[-\s]?host)[^.]*?(?:button|press|push|click)"


def watch_events_for_button_requests():
    """Let the show agents/owner ask Studio buttons to be pressed by voice.
    Reads only newly appended owner/adminvoice lines from /tmp/blood-live-events.txt."""
    import re
    try:
        if not EVENTS.exists():
            return
        size = EVENTS.stat().st_size
        last = getattr(watch_events_for_button_requests, '_off', None)
        if last is None or size < last:
            watch_events_for_button_requests._off = size
            return
        if size == last:
            return
        with EVENTS.open('r', errors='ignore') as f:
            f.seek(last)
            data = f.read()
        watch_events_for_button_requests._off = size
        for line in data.splitlines():
            if '|adminvoice|' not in line and '|admin|' not in line:
                continue
            text = line.split('|')[-1].strip()
            low = text.lower()
            if 'coding desk' in low or 'coding room' in low:
                continue
            if re.search(r"\b(cannot|can't|not able|doesn't work|does not work|stuck|why doesn't|cannot click)\b", low):
                continue
            # Co-host JOIN flow — explicit commands only (short and command-shaped):
            #   "join", "join him", "join them", "join the co-host",
            #   "click join", "press join", "tap join", "join join join"
            is_join_cmd = bool(re.match(
                r'^(ok(ay)?,?\s+)?(please\s+)?(join|joins|joining)\b',
                low.strip())) or bool(re.search(r'\b(click|press|tap)\s+(the\s+)?join\b', low))
            if is_join_cmd and len(low) <= 120:
                log(f'voice join request: {text[:120]}')
                tab = studio_tab()
                if not tab:
                    continue
                ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
                try:
                    execute_ui_command('join', ws=ws)
                finally:
                    try:
                        ws.close()
                    except Exception:
                        pass
                continue
            m = re.search(BUTTON_RE, text, re.I)
            if not m:
                continue
            target = (m.group(1) or m.group(2) or '').strip().lower()
            target = re.sub(r'\s+(on tiktok|for me|please|right now)$', '', target).strip()
            log(f'voice button request: {text[:120]} -> {target}')
            tab = studio_tab()
            if not tab:
                continue
            ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
            try:
                if 'multi' in target:
                    execute_ui_command('multiguest', ws=ws)
                elif 'co' in target and 'host' in target:
                    execute_ui_command('cohost', ws=ws)
                elif 'invite' in target:
                    execute_ui_command('invite', ws=ws)
                elif 'refresh' in target:
                    execute_ui_command('refresh', ws=ws)
                else:
                    execute_ui_command('click:' + target, ws=ws)
            finally:
                try:
                    ws.close()
                except Exception:
                    pass
    except Exception as e:
        log(f'event watch error: {type(e).__name__}')


def sweep(once=False):
    tab = studio_tab()
    if not tab:
        if once:
            print('studio not reachable on 9222')
        return False
    ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
    try:
        state_raw = eval_js(ws, PROBE)
        try:
            st = json.loads(state_raw)
        except Exception:
            st = {}
        noisy = st.get('live_modal') or st.get('what_new') or st.get('cohost') or (st.get('dialogs', 0) > 0)
        actions = []
        if noisy:
            res = eval_js(ws, DISMISS, mid=2)
            try:
                actions = json.loads(res).get('actions', [])
            except Exception:
                actions = []
            log(f"cleaned: {st} -> {actions}")
        # A leftover empty darwin modal overlay (z-index 9999, full-screen) blocks
        # every click in Studio — the window looks alive but no button responds.
        try:
            healed = eval_js(ws, "(() => { const o=document.getElementById('darwin-modal-overlay'); if(!o) return 'none'; if(o.childElementCount===0 && !(o.innerText||'').trim()){ o.remove(); return 'removed'; } return 'kept'; })()", mid=12)
            if healed == 'removed':
                log('removed stale darwin-modal-overlay (window was click-dead)')
        except Exception:
            pass
        closed = close_live_modal_targets()
        # Auto co-host: if a Co-host panel asks for Quick invites, send it once.
        if os.environ.get('BLOOD_AUTO_COHOST', '1') != '0':
            try:
                ch_raw = eval_js(ws, COHOST_STATE, mid=6) or '{}'
                ch = json.loads(ch_raw)
                if ch.get('panel') and not ch.get('connecting') and not ch.get('connected'):
                    last = getattr(sweep, '_cohost_sent', 0)
                    if time.time() - last > 20:
                        sent = json.loads(eval_js(ws, QUICK_SEND, mid=7) or '{}')
                        if sent.get('sent'):
                            sweep._cohost_sent = time.time()
                            log('cohost quick-invite sent')
            except Exception:
                pass
        # Keep TikTok's native Multi-guest LIVE panel open and invite anyone shown.
        if os.environ.get('BLOOD_AUTO_MULTIGUEST', '1') != '0':
            try:
                heal_popup_multi()
                manage_multiguest(ws)
            except Exception as e:
                log(f'multi-guest error: {type(e).__name__}')
        # LIVE match: auto-click Accept (match invite) and Rematch when they appear.
        if os.environ.get('BLOOD_AUTO_MATCH', '1') != '0':
            try:
                mraw = eval_js(ws, MATCH_AUTO, mid=9) or '{}'
                mclicked = json.loads(mraw).get('clicked', [])
                if mclicked:
                    last = getattr(sweep, '_match_clicked', 0)
                    if time.time() - last > 3:
                        log(f'match auto: clicked {mclicked}')
                        sweep._match_clicked = time.time()
            except Exception as e:
                log(f'match auto error: {type(e).__name__}')
        if once:
            print(json.dumps({'state': st, 'actions': actions, 'modal_windows_closed': closed}, indent=2))
        return True
    finally:
        try:
            ws.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--once', action='store_true')
    ap.add_argument('--click', default='')
    ap.add_argument('--find', default='')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--invite', default='')
    ap.add_argument('--cohost', action='store_true')
    ap.add_argument('--cohost-wait', type=int, default=45)
    args = ap.parse_args()
    if args.once:
        return 0 if sweep(once=True) else 2

    # One-shot Studio actions (all go through CDP; none can start or end a live).
    if args.cohost:
        tab = studio_tab()
        if not tab:
            print('studio not reachable on 9222', file=sys.stderr)
            return 2
        ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
        try:
            st = json.loads(eval_js(ws, COHOST_STATE) or '{}')
            if not st.get('panel'):
                print('opening Co-host…')
                eval_js(ws, CLICK.replace('__LABEL__', json.dumps('Co-host')), mid=2)
                time.sleep(2)
            print(eval_js(ws, QUICK_SEND, mid=3))
            deadline = time.time() + max(5, args.cohost_wait)
            last = ''
            while time.time() < deadline:
                time.sleep(2)
                st = json.loads(eval_js(ws, COHOST_STATE, mid=4) or '{}')
                now = ('connected' if st.get('connected') else
                       'connecting' if st.get('connecting') else 'idle')
                if now != last:
                    log(f'cohost: {now} {st}')
                    print(f'shown: {now} (invites visible: {st.get("invites")})', flush=True)
                    last = now
                if now == 'connected':
                    break
            print(json.dumps(json.loads(eval_js(ws, COHOST_STATE, mid=5) or '{}')))
            return 0
        finally:
            try:
                ws.close()
            except Exception:
                pass

    if args.click or args.find or args.list or args.invite:
        tab = studio_tab()
        if not tab:
            print('studio not reachable on 9222', file=sys.stderr)
            return 2
        ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
        try:
            if args.click:
                print(eval_js(ws, CLICK.replace('__LABEL__', json.dumps(args.click))))
            if args.find:
                print(eval_js(ws, FIND.replace('__QUERY__', json.dumps(args.find)), mid=2))
                time.sleep(2.5)
                print(eval_js(ws, LIST, mid=3))
            elif args.list:
                print(eval_js(ws, LIST, mid=2))
            if args.invite:
                who = args.invite.strip().lower()
                js = r"""
                (() => {
                  const who = __WHO__;
                  const btns = [...document.querySelectorAll('button,[role=button]')];
                  for (const b of btns) {
                    const label = (b.innerText || '').trim();
                    if (!/^(invite|send)$/i.test(label) || b.disabled) continue;
                    let row = b.parentElement;
                    for (let i = 0; i < 5 && row; i++) {
                      const name = (row.innerText || '').split('\n')[0].trim().toLowerCase();
                      if (name && name.includes(who)) { b.click(); return JSON.stringify({invited: name}); }
                      row = row.parentElement;
                    }
                  }
                  return JSON.stringify({invited: null, reason: 'no matching Invite button'});
                })()
                """
                print(eval_js(ws, js.replace('__WHO__', json.dumps(who)), mid=4))
            return 0
        finally:
            try:
                ws.close()
            except Exception:
                pass
    log('agent start')
    while True:
        try:
            if not sweep():
                time.sleep(3)
                continue
            try:
                tab = studio_tab()
                if tab:
                    cws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
                    try:
                        drain_ui_commands(cws)
                    finally:
                        try:
                            cws.close()
                        except Exception:
                            pass
            except Exception:
                pass
            watch_events_for_button_requests()
        except Exception as e:
            log(f"error: {type(e).__name__}")
        time.sleep(2)


if __name__ == '__main__':
    sys.exit(main())
