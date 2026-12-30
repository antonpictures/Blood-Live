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
    what_new: /What's new/i.test(t),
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
  for (const k of ['Escape', 'Esc']) {
    document.dispatchEvent(new KeyboardEvent('keydown', {key: k, keyCode: 27, which: 27, bubbles: true}));
    document.dispatchEvent(new KeyboardEvent('keyup', {key: k, keyCode: 27, which: 27, bubbles: true}));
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
  // never anything that could take or end the stream
  if (/go live|end live|continue live|start stream|end stream/i.test(want)) {
    return JSON.stringify({clicked: false, refused: want});
  }
  hit.click();
  return JSON.stringify({clicked: true, label: label});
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
                manage_multiguest(ws)
            except Exception as e:
                log(f'multi-guest error: {type(e).__name__}')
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
        except Exception as e:
            log(f"error: {type(e).__name__}")
        time.sleep(2)


if __name__ == '__main__':
    sys.exit(main())
