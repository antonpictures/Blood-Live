#!/usr/bin/env python3
"""Exit 0 when TikTok LIVE Studio's main window has actually rendered its UI.

The blank shell (header only, ~60 chars of text) is not ready: attaching the
inspector/automation during hydration leaves it blank forever. Full lobby/home
UI has 200+ chars of text (Go LIVE, Help Center, ...).
"""
import json
import sys
import urllib.request

try:
    import websocket
except Exception:
    sys.exit(1)

try:
    tabs = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=1))
    main = next((t for t in tabs if 'html/main/index.html' in (t.get('url') or '')), None)
    if not main:
        sys.exit(1)
    ws = websocket.create_connection(main['webSocketDebuggerUrl'], timeout=2, suppress_origin=True)
    ws.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate',
                        'params': {'expression': "(document.body.innerText||'')", 'returnByValue': True}}))
    txt = ''
    while True:
        m = json.loads(ws.recv())
        if m.get('id') == 1:
            txt = m.get('result', {}).get('result', {}).get('value', '') or ''
            break
    ws.close()
    ready = ('Help Center' in txt or 'Studio view' in txt or '3 valid go-LIVE days' in txt) and len(txt) > 300
    sys.exit(0 if ready else 1)
except Exception:
    sys.exit(1)
