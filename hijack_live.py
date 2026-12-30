#!/usr/bin/env python3
"""Permanent Live Studio hijack watcher for one already-active live room.

Attaches to the Electron main process Node inspector (9229), breaks on every
MediaSDK pbCall, and for every `ls_rtmp.StartStream`:
  * extracts the real push URL from the protobuf payload
  * rewrites the payload in-place so the official MediaSDK cannot publish
    (hostname, IP list, stream id, room id, rtc tokens, signs all broken)
  * once, writes the clean URL (no push_session_id) to Blood Live's
    stream_url.txt and launches Blood Live with a long scripted comment loop

Run alongside the app; the app keeps its login session + room heartbeat alive,
Blood Live is the only valid publisher.
"""
import sys, json, time, os, re, base64, subprocess, urllib.request
import websocket

CAP = '/tmp/blood-live-capture'
OUT = os.path.join(CAP, 'hijack_trace.log')
PROJ = os.path.dirname(os.path.abspath(__file__))
BLOODLOG = os.path.join(CAP, 'bloodlive_live.log')
SPAWN_FLAG = os.path.join(CAP, 'hijack_spawned.flag')

HANDLES = ['viewer42', 'nightowl', 'mia', 'zone', 'kim', 'sam', 'alex', 'jules', 'rae', 'leo',
           'ivy', 'max', 'noah', 'zoe', 'eli', 'ava', 'finn', 'luna', 'owen', 'ruby', 'cole',
           'maya', 'dean', 'iris', 'theo', 'nora', 'milo', 'cleo', 'otto', 'sage', 'remy', 'esme']
MSGS = [
    'Hey Dario, what is Blood Live?',
    'Loving the AI host',
    'How long have you been live?',
    'Tell me a joke',
    'Is this AI?',
    'What do you do on stream?',
    'Say hi to everyone',
    'Good luck tonight',
    'What is your favorite color?',
    'Are you real?',
    'Where are you from?',
    'Thanks for the stream',
    'Can you hear me?',
    "What's your favourite movie?",
    'How are you today?',
    'Do you play games?',
    'Nice to meet you Dario',
    "That's so cool",
    'Keep going!',
    'Hello from the UK',
    'What music do you like?',
    "You're funny",
    "How's the weather there?",
    'See you later!',
    'What do you think about AI?',
    'Any advice for creators?',
    'What makes a great live stream?',
    'Do you get bored on stream?',
    'Say something inspiring',
    'This is awesome',
    'Big fan of the show',
    'Talk about your day',
    'Would you ever co-host?',
    'What is your favorite food?',
    'Do you dream?',
    'How smart are you?',
    'What should I watch tonight?',
    'Give me a fun fact',
    'Sing me a song',
    'One more question!',
]
COMMENTS = []
for i in range(90):
    COMMENTS.append(f"{HANDLES[i % len(HANDLES)]}:{MSGS[i % len(MSGS)]}")
SCRIPT = '|'.join(COMMENTS)

def target():
    with urllib.request.urlopen('http://127.0.0.1:9229/json/list', timeout=5) as r:
        ts = json.load(r)
    for t in ts:
        if t.get('type') == 'node':
            return t
    raise SystemExit('no node target')

class CDP:
    def __init__(self, ws):
        self.ws = ws; self.n = 0; self.events = []
    def _read(self):
        m = json.loads(self.ws.recv())
        if 'id' not in m:
            self.events.append(m)
            return None
        return m
    def send(self, method, params=None):
        self.n += 1; i = self.n
        self.ws.send(json.dumps({'id': i, 'method': method, 'params': params or {}}))
        while True:
            m = self._read()
            if m is not None and m.get('id') == i:
                if 'error' in m: raise RuntimeError(f"{method}: {m['error']}")
                return m.get('result', {})
    def wait_event(self):
        while True:
            if self.events:
                return self.events.pop(0)
            self._read()

def logline(obj):
    with open(OUT, 'a') as f:
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')

READ_EXPR = r"""(() => { try {
  var __n = (typeof n === 'string') ? n : '';
  var __arr = (typeof e !== 'undefined' && e) ? e : null;
  var __u = null;
  if (__arr) { try { __u = __arr instanceof Uint8Array ? __arr : new Uint8Array(__arr.buffer ? __arr.buffer : __arr, __arr.byteOffset || 0, __arr.byteLength || __arr.length || 0); } catch(__x) { __u = null; } }
  var __out = {n: String(__n), len: __u ? __u.length : -1, rtmp: false, b64: null};
  if (__u) {
    var __s = ''; for (var __i = 0; __i < Math.min(__u.length, 4000); __i++) __s += String.fromCharCode(__u[__i]);
    __out.rtmp = __s.indexOf('rtmp') >= 0;
    if (__out.rtmp && __u.length <= 200000) {
      var __bin = ''; for (var __j = 0; __j < __u.length; __j += 4096) __bin += String.fromCharCode.apply(null, __u.subarray(__j, __j + 4096));
      __out.b64 = btoa(__bin);
    }
  }
  return JSON.stringify(__out);
} catch (__err) { return 'ERR ' + __err; } })()"""

def parse_full_urls(payload: bytes):
    out = []
    for mm in re.finditer(rb'(rtmps?://[^\x00-\x20]+?/game)', payload):
        base = mm.group(1).decode('latin1')
        rest = payload[mm.end():]
        m2 = re.search(rb'(stream-[!-~]+)', rest[:1400])
        if not m2:
            continue
        out.append(base.rstrip('/') + '/' + m2.group(1).decode('latin1'))
    return out

def make_mutated(payload: bytes):
    mut = bytearray(payload)
    hits = {}
    def repl(old: bytes, new: bytes):
        if len(old) != len(new): return 0
        n = 0; start = 0
        while True:
            i = mut.find(old, start)
            if i < 0: break
            mut[i:i+len(old)] = new; n += 1; start = i + len(old)
        return n
    # hostname -> dead (known TikTok CDN)
    hits['host'] = repl(b'push-rtmp-f5-tt01.tiktokcdn-us.com', b'xush-rtmp-f5-tt01.tiktokcdn-us.com')
    # Generic: break the hostname of EVERY rtmp/rtmps URL in the payload, whatever CDN
    # TikTok (or Studio's own multistream) uses. Only the first hostname character is
    # changed, so lengths and every token/signature stay valid — only DNS dies.
    def bad_any_host(m):
        return m.group(1) + b'x' + m.group(2)[1:]
    any_hosts = list(re.finditer(rb'(rtmps?://)([A-Za-z0-9.-]+)', bytes(mut)))
    mutated = re.sub(rb'(rtmps?://)([A-Za-z0-9.-]+)', bad_any_host, bytes(mut))
    hits['host_any'] = len(any_hosts)
    mut = bytearray(mutated)
    # IPv4 literals -> invalid first char
    def bad_ip(m):
        b = m.group(0)
        return b'x' + b[1:]
    ip_spans = [(m.start(), m.end()) for m in re.finditer(rb'(?<![0-9.])\d{1,3}(?:\.\d{1,3}){3}(?![0-9.])', bytes(payload))]
    for a, b in reversed(ip_spans):
        mut[a:a+1] = b'x'
    hits['ipv4'] = len(ip_spans)
    # Keep the RTC/room tokens valid so the official app stays in LIVE state and keeps
    # the room alive; only break the RTMP host/IPs we don't want MediaSDK to use.
    return bytes(mut), hits

def overwrite_expr(payload_b64: str):
    return ("(() => { try {"
            "var __arr = (typeof e !== 'undefined' && e) ? e : null;"
            "if (!__arr) return 'no-e';"
            "var __u = __arr instanceof Uint8Array ? __arr : new Uint8Array(__arr.buffer ? __arr.buffer : __arr, __arr.byteOffset || 0, __arr.byteLength || __arr.length || 0);"
            "var __bin = atob('" + payload_b64 + "');"
            "if (__bin.length !== __u.length) return 'len ' + __bin.length + ' vs ' + __u.length;"
            "for (var __i = 0; __i < __u.length; __i++) __u[__i] = __bin.charCodeAt(__i);"
            "return 'overwritten ' + __u.length;"
            "} catch (__err) { return 'ERR ' + __err; } })()")

def spawn_bloodlive(url):
    entry = {'t': time.time(), 'ev': 'spawn', 'url_len': len(url), 'head': url[:110]}
    logline(entry)
    env = dict(os.environ)
    env['PATH'] = '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'
    logf = open(BLOODLOG, 'a')
    stamp = time.strftime('%H:%M:%S')
    logf.write(f"\n=== {stamp} Blood Live takeover url_len={len(url)} ===\n"); logf.flush()
    # Current show: continuous pitch from pitch.txt + real chat interrupts only (empty
    # scripted-comment queue), ~4 hours at 30 fps. Default voice (Reed).
    p = subprocess.Popen(['./blood-live', 'live', url, '432000', ''], cwd=PROJ,
                         stdout=logf, stderr=subprocess.STDOUT, start_new_session=True, env=env)
    logline({'t': time.time(), 'ev': 'spawned', 'pid': p.pid})
    print('SPAWNED blood-live pid', p.pid, flush=True)

def main():
    t = target()
    ws = websocket.create_connection(t['webSocketDebuggerUrl'], timeout=10, max_size=100*1024*1024, suppress_origin=True)
    ws.settimeout(None)
    c = CDP(ws)
    c.send('Runtime.enable')
    c.send('Debugger.enable')
    r = c.send('Runtime.evaluate', {'expression': "require.cache['/Applications/TikTok LIVE Studio.app/Contents/Resources/app/electron/sdk/lib/libMediaSDK_Client.node'].exports.pbCall", 'includeCommandLineAPI': True})
    oid = r.get('result', {}).get('objectId')
    if not oid:
        print('cannot find pbCall:', r); return
    r = c.send('Debugger.setBreakpointOnFunctionCall', {'objectId': oid})
    bp = r.get('breakpointId')
    print('STATUS breakpoint set', bp, flush=True)
    spawned = os.path.exists(SPAWN_FLAG)
    seen = 0
    try:
        while True:
            ev = c.wait_event()
            if ev['method'] != 'Debugger.paused':
                continue
            frames = ev['params'].get('callFrames', [])
            chosen = None
            # Prefer frame 1 (U0n) because it owns `e`; fall back to 0.
            order = ([1, 0] if len(frames) > 1 else [0])
            for fi in order:
                fid = frames[fi]['callFrameId']
                try:
                    er = c.send('Debugger.evaluateOnCallFrame', {'callFrameId': fid, 'expression': READ_EXPR, 'returnByValue': True})
                    val = er.get('result', {}).get('value')
                    if isinstance(val, str) and val.startswith('{'):
                        d = json.loads(val)
                        if d.get('n') == 'ls_rtmp.StartStream' and d.get('rtmp') and d.get('b64'):
                            chosen = (fi, fid, d)
                            break
                except Exception:
                    pass
            if chosen is not None:
                fi, fid, d = chosen
                seen += 1
                payload = base64.b64decode(d['b64'])
                urls = parse_full_urls(payload)
                rtmps = [u for u in urls if u.startswith('rtmps://')]
                real = (rtmps or urls or [''])[0]
                # strip any accidental trailing push_session_id; ffmpeg works without it
                real = re.sub(r'&push_session_id=.*$', '', real)
                mut, hits = make_mutated(payload)
                try:
                    er = c.send('Debugger.evaluateOnCallFrame', {'callFrameId': fid, 'expression': overwrite_expr(base64.b64encode(mut).decode()), 'returnByValue': True})
                    mutres = er.get('result', {}).get('value')
                except Exception as ex:
                    mutres = 'ERR ' + str(ex)
                rec = {'t': round(time.time(), 3), 'ev': 'StartStream', 'n': seen, 'fi': fi, 'len': len(payload),
                       'url_len': len(real), 'url_head': real[:120], 'hits': hits, 'mut': mutres}
                logline(rec)
                print('HIJACK StartStream', seen, 'len', len(payload), 'hits', hits, 'mut', mutres, flush=True)
                if real and not spawned:
                    path = os.path.join(PROJ, 'stream_url.txt')
                    with open(path, 'w') as f:
                        f.write(real + '\n')
                    os.chmod(path, 0o600)
                    with open(os.path.join(CAP, 'takeover_url.txt'), 'w') as f:
                        f.write(real + '\n')
                    if os.environ.get('BLOOD_LIVE_DRY') == '1':
                        logline({'t': time.time(), 'ev': 'spawn-suppressed(dry)', 'url_len': len(real)})
                        print('DRY: would spawn blood-live', flush=True)
                    else:
                        open(SPAWN_FLAG, 'w').write(str(time.time()))
                        spawn_bloodlive(real)
                    spawned = True
                else:
                    # Already spawned; only mutate the payload.
                    pass
            try:
                c.send('Debugger.resume')
            except Exception:
                pass
    finally:
        try: c.send('Debugger.removeBreakpoint', {'breakpointId': bp})
        except Exception: pass
        ws.close()

if __name__ == '__main__':
    main()
