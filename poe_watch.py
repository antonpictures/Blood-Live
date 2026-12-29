#!/usr/bin/env python3
"""Path of Exile 2 -> Blood Live gameplay feed.

Reads the game's *own* client log (Client.txt) and turns it into structured
gameplay knowledge the show can use:

  * where the character is (area / town / hideout),
  * level and level-ups,
  * deaths and respawns,
  * who joins / leaves the area (party),
  * whispers / local chat addressed to the streamer,
  * connection + instance-server lines (server, port, region),
  * content-update progress while the launcher patches.

It never touches the game's network protocol, memory or files it does not
already write itself: only the plain-text log the client keeps on disk.

Outputs
  /tmp/blood-live-game-events.jsonl   one JSON event per line, appended
  /tmp/blood-live-game-state.json     current snapshot (area, level, deaths, ...)

Run
  python3 poe_watch.py                 # follow the log, state updated live
  python3 poe_watch.py --replay        # parse the whole log once, then exit
  python3 poe_watch.py --once          # one pass, then exit
  python3 poe_watch.py --selftest      # parser checks, no game needed
  python3 poe_watch.py --log PATH      # explicit Client.txt
"""
import argparse
import glob
import json
import os
import re
import sys
import time
from pathlib import Path

EVENTS = Path('/tmp/blood-live-game-events.jsonl')
STATE = Path('/tmp/blood-live-game-state.json')
# Tiny key=value snapshot Blood Live reads every frame (see poe.blood).
TEXT = Path('/tmp/blood-live-game.txt')

# The launcher preallocates the content file, so its *logical* size is the full
# install from the first second. Allocated blocks are what has actually been
# written, which gives real patch progress (and a real ETA) while it downloads.
GGPK = [
    '~/Library/Application Support/Path of Exile 2/Content.ggpk',
    '~/Library/Application Support/Path of Exile/Content.ggpk',
]

CANDIDATES = [
    '~/Library/Application Support/Path of Exile 2/Cache/Logs/Client.txt',
    '~/Library/Application Support/Path of Exile 2/logs/Client.txt',
    '~/Documents/My Games/Path of Exile 2/logs/Client.txt',
    '~/Library/Application Support/Path of Exile/logs/Client.txt',
]

# 2026/12/29 15:38:25 3280376026 670f4079 [INFO Client 69556] <message>
LINE = re.compile(r'^(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})\s+\d+\s+\w+\s+\[(\w+)\s+Client\s+(\d+)\]\s?(.*)$')

RE_ZONE = re.compile(r'^:\s*You have entered (.+?)\.?\s*$')
RE_LEVEL = re.compile(r'^:\s*(.+?)\s+is now level\s+(\d+)')
RE_DEATH = re.compile(r'^:\s*(.+?)\s+has been slain')
RE_JOIN = re.compile(r'^:\s*(.+?)\s+has joined the area')
RE_LEAVE = re.compile(r'^:\s*(.+?)\s+has left the area')
RE_WHISPER = re.compile(r'^@From\s+([^:]+):\s*(.*)$')
RE_LOCAL = re.compile(r'^([^:@\s][^:]{0,40}):\s*(.*)$')
RE_GLOBAL = re.compile(r'^#([^:]+):\s*(.*)$')
RE_PARTY = re.compile(r'^%([^:]+):\s*(.*)$')
RE_INSTANCE = re.compile(r'Connecting to instance server at ([0-9a-zA-Z.\-]+):(\d+)')
RE_ASYNC = re.compile(r'Async connecting to ([0-9a-zA-Z.\-]+):(\d+)')
RE_LOGIN = re.compile(r'Got Instance Details from login server')
RE_VERSION = re.compile(r'Client version:\s*(\S+)')
RE_AFK = re.compile(r'AFK mode (?:is now )?(ON|OFF)', re.IGNORECASE)
RE_QUEUE = re.compile(r'Queue file to download')
RE_FINISHED = re.compile(r'Finished checking files')
RE_PATCH = re.compile(r'(?:Downloading|Updating|Checking) (?:files|content)', re.IGNORECASE)

# Hostile/uninteresting log noise we never forward to the show.
NOISE = ('Queue file to download', 'Got file list for', 'Loading', 'Sound',
         'Texture', 'Shader', 'Render', 'D3D', 'Vulkan', 'Metal', 'GGPK')


def find_ggpk():
    for pat in GGPK:
        hits = glob.glob(os.path.expanduser(pat))
        if hits:
            return Path(hits[0])
    return None


def patch_progress(path):
    """(written_bytes, total_bytes, pct) from allocated blocks vs logical size."""
    try:
        st = os.stat(path)
    except OSError:
        return 0, 0, 0.0
    total = st.st_size
    written = st.st_blocks * 512
    if total <= 0:
        return written, total, 0.0
    return written, total, min(100.0, 100.0 * written / total)


def human_gb(n):
    return round(n / 1_000_000_000.0, 2)


def find_log(explicit=None):
    if explicit:
        return Path(os.path.expanduser(explicit))
    for pat in CANDIDATES:
        hits = glob.glob(os.path.expanduser(pat))
        if hits:
            return Path(hits[0])
    return None


def classify(msg):
    """Return (kind, payload) for one log message, or (None, {}) to ignore."""
    msg = msg.strip()
    if not msg:
        return None, {}

    m = RE_ZONE.match(msg)
    if m:
        return 'zone', {'area': m.group(1).strip()}

    m = RE_LEVEL.match(msg)
    if m:
        return 'level_up', {'character': m.group(1).strip(), 'level': int(m.group(2))}

    m = RE_DEATH.match(msg)
    if m:
        return 'death', {'character': m.group(1).strip()}

    m = RE_JOIN.match(msg)
    if m:
        return 'party_join', {'who': m.group(1).strip()}

    m = RE_LEAVE.match(msg)
    if m:
        return 'party_leave', {'who': m.group(1).strip()}

    m = RE_WHISPER.match(msg)
    if m:
        return 'whisper', {'from': m.group(1).strip(), 'text': m.group(2).strip()}

    m = RE_GLOBAL.match(msg)
    if m:
        return 'global_chat', {'from': m.group(1).strip(), 'text': m.group(2).strip()}

    m = RE_PARTY.match(msg)
    if m:
        return 'party_chat', {'from': m.group(1).strip(), 'text': m.group(2).strip()}

    m = RE_INSTANCE.search(msg)
    if m:
        return 'instance', {'host': m.group(1), 'port': int(m.group(2))}

    m = RE_ASYNC.search(msg)
    if m:
        return 'connecting', {'host': m.group(1), 'port': int(m.group(2))}

    if RE_LOGIN.search(msg):
        return 'login_ok', {}

    m = RE_VERSION.search(msg)
    if m:
        return 'client_version', {'version': m.group(1)}

    m = RE_AFK.search(msg)
    if m:
        return 'afk', {'on': m.group(1).upper() == 'ON'}

    if RE_FINISHED.search(msg):
        return 'patch_done', {}

    if RE_QUEUE.search(msg) or RE_PATCH.search(msg):
        return 'patch', {}

    if any(n in msg for n in NOISE):
        return None, {}

    # Chat shapes come last so "Client version: 0.3.1b" and download queue lines
    # are not mistaken for a player talking.
    m = RE_LOCAL.match(msg)
    if m:
        return 'local_chat', {'from': m.group(1).strip(), 'text': m.group(2).strip()}

    return None, {}


def new_state():
    return {
        'present': False,
        'connected': False,
        'patching': False,
        'patch_queued': 0,
        'character': '',
        'level': 0,
        'area': '',
        'deaths': 0,
        'last_event': '',
        'last_event_at': 0,
        'server': '',
        'region': '',
        'log': '',
        'started_at': int(time.time()),
    }


def apply(state, kind, payload, ts):
    """Fold one event into the snapshot. Returns the state (mutated)."""
    state['last_event'] = kind
    state['last_event_at'] = ts

    if kind == 'zone':
        state['area'] = payload['area']
        state['connected'] = True
        state['patching'] = False
    elif kind == 'level_up':
        state['character'] = payload['character']
        state['level'] = payload['level']
    elif kind == 'death':
        state['deaths'] = int(state.get('deaths', 0)) + 1
        if payload.get('character'):
            state['character'] = payload['character']
    elif kind == 'instance':
        state['server'] = payload['host']
        state['connected'] = True
    elif kind == 'connecting':
        state['server'] = payload['host']
    elif kind == 'login_ok':
        state['connected'] = True
    elif kind == 'afk':
        state['afk'] = payload['on']
    elif kind == 'patch':
        state['patching'] = True
        state['patch_queued'] = int(state.get('patch_queued', 0)) + 1
    elif kind == 'patch_done':
        state['patching'] = False
        state['patch_queued'] = 0
    return state


def region_of(host):
    """Rough region tag for an instance host, for the show ("EU / US / AU")."""
    h = (host or '').lower()
    if any(k in h for k in ('eu-', 'eu.', 'frankfurt', 'amsterdam', 'london')):
        return 'EU'
    if any(k in h for k in ('us-', 'us.', 'washington', 'california', 'texas')):
        return 'US'
    if any(k in h for k in ('au-', 'au.', 'sydney')):
        return 'AU'
    if any(k in h for k in ('sg-', 'sg.', 'singapore')):
        return 'SG'
    if any(k in h for k in ('sa-', 'sa.', 'brazil', 'sao')):
        return 'SA'
    return ''


def parse_line(state, raw):
    """Parse one raw log line. Emits events; returns a list of event dicts."""
    m = LINE.match(raw)
    if not m:
        return []
    stamp, level, _pid, msg = m.group(1), m.group(2), m.group(3), m.group(4)
    kind, payload = classify(msg)
    if not kind:
        return []
    try:
        ts = int(time.mktime(time.strptime(stamp, '%Y/%m/%d %H:%M:%S')))
    except Exception:
        ts = int(time.time())
    apply(state, kind, payload, ts)
    if kind in ('instance', 'connecting'):
        reg = region_of(payload['host'])
        if reg:
            state['region'] = reg
            payload['region'] = reg
    ev = {'ts': ts, 'at': stamp, 'kind': kind, 'state': {
        'area': state.get('area', ''),
        'level': state.get('level', 0),
        'character': state.get('character', ''),
        'deaths': state.get('deaths', 0),
    }}
    if payload:
        ev['data'] = payload
    return [ev]


def write_state(state):
    try:
        STATE.write_text(json.dumps(state, separators=(',', ':')) + '\n')
    except Exception:
        pass
    p = state.get('patch') or {}
    kv = [
        f"area={state.get('area', '')}",
        f"level={int(state.get('level', 0) or 0)}",
        f"character={state.get('character', '')}",
        f"deaths={int(state.get('deaths', 0) or 0)}",
        f"patching={1 if state.get('patching') else 0}",
        f"patch_pct={int(p.get('pct', 0) or 0)}",
        f"patch_mbps={int(p.get('mbps', 0) or 0)}",
        f"patch_eta_min={int((p.get('eta_s', 0) or 0) / 60)}",
        f"patch_total_gb={int(p.get('total_gb', 0) or 0)}",
        f"region={state.get('region', '')}",
        f"server={state.get('server', '')}",
    ]
    try:
        TEXT.write_text('\n'.join(kv) + '\n')
    except Exception:
        pass


def emit(events):
    if not events:
        return
    try:
        with open(EVENTS, 'a') as f:
            for ev in events:
                f.write(json.dumps(ev, separators=(',', ':')) + '\n')
    except Exception:
        pass
    for ev in events:
        d = ev.get('data', {})
        bits = ' '.join(f'{k}={v}' for k, v in d.items() if k not in ('region',))
        print(f"{ev['at'][11:]} {ev['kind']:<12} {bits}  "
              f"[{ev['state']['area'] or '-'} lvl {ev['state']['level'] or '-'}]", flush=True)


def selftest():
    samples = [
        ('2026/12/29 15:38:25 3280376026 670f4079 [INFO Client 69556] : You have entered The Mud Burrow.',
         'zone', {'area': 'The Mud Burrow'}),
        ('2026/12/29 15:40:01 3280376026 670f4079 [INFO Client 69556] : George is now level 12',
         'level_up', {'character': 'George', 'level': 12}),
        ('2026/12/29 15:41:09 3280376026 670f4079 [INFO Client 69556] : George has been slain.',
         'death', {'character': 'George'}),
        ('2026/12/29 15:42:00 3280376026 670f4079 [INFO Client 69556] : Tazz has joined the area.',
         'party_join', {'who': 'Tazz'}),
        ('2026/12/29 15:42:30 3280376026 670f4079 [INFO Client 69556] @From Dario: is the suit good?',
         'whisper', {'from': 'Dario', 'text': 'is the suit good?'}),
        ('2026/12/29 15:42:31 3280376026 670f4079 [INFO Client 69556] #Global: anyone running maps?',
         'global_chat', {'from': 'Global', 'text': 'anyone running maps?'}),
        ('2026/12/29 15:43:00 3280376026 670f4079 [INFO Client 69556] Connecting to instance server at eu-frankfurt-1.login.pathofexile2.com:6112',
         'instance', {'host': 'eu-frankfurt-1.login.pathofexile2.com', 'port': 6112}),
        ('2026/12/29 15:43:01 3280376026 670f4079 [INFO Client 69556] Got Instance Details from login server',
         'login_ok', {}),
        ('2026/12/29 15:43:02 3280376026 670f4079 [INFO Client 69556] Client version: 0.3.1b',
         'client_version', {'version': '0.3.1b'}),
        ('2026/12/29 15:43:03 3280376026 670f4079 [INFO Client 69556] Queue file to download: Bundles2/x',
         'patch', {}),
        ('2026/12/29 15:43:04 3280376026 670f4079 [INFO Client 69556] Finished checking files',
         'patch_done', {}),
        ('2026/12/29 15:43:05 3280376026 670f4079 [INFO Client 69556] Loading textures for area',
         None, {}),
    ]
    bad = 0
    for raw, want_kind, want in samples:
        msg = LINE.match(raw).group(4)
        kind, payload = classify(msg)
        if kind != want_kind:
            print(f'FAIL kind {kind!r} != {want_kind!r} :: {msg[:60]}')
            bad += 1
            continue
        for k, v in want.items():
            if payload.get(k) != v:
                print(f'FAIL {k}={payload.get(k)!r} != {v!r} :: {msg[:60]}')
                bad += 1

    st = new_state()
    for raw, _k, _p in samples:
        parse_line(st, raw)
    checks = [
        ('area', st['area'], 'The Mud Burrow'),
        ('level', st['level'], 12),
        ('deaths', st['deaths'], 1),
        ('region', st['region'], 'EU'),
        ('patching', st['patching'], False),
    ]
    for name, got, want in checks:
        if got != want:
            print(f'FAIL state {name}={got!r} != {want!r}')
            bad += 1
    if bad:
        print(f'selftest: {bad} failure(s)')
        return 1
    print(f'selftest: OK ({len(samples)} lines, state folded correctly)')
    return 0


def follow(log, replay=False, once=False):
    state = new_state()
    state['log'] = str(log)
    pos = 0
    if replay:
        # Parse the whole file from the start (state building), then stop.
        with open(log, 'r', errors='replace') as f:
            for raw in f:
                events = parse_line(state, raw)
                emit(events)
        state['present'] = True
        write_state(state)
        print(f'replay: area={state["area"]!r} level={state["level"]} deaths={state["deaths"]}')
        return 0

    # Follow: start at the end so old noise (patches, file lists) is not replayed.
    try:
        pos = os.path.getsize(log)
    except OSError:
        pos = 0
    if once:
        pos = 0
    print(f'watching {log}', flush=True)
    idle = 0
    ggpk = find_ggpk()
    last_pct = -1
    prev = None          # (monotonic ts, written bytes) for the download rate
    while True:
        try:
            size = os.path.getsize(log)
        except OSError:
            size = 0
        if size < pos:            # log rotated / game restarted
            pos = 0
        if size > pos:
            with open(log, 'rb') as f:
                f.seek(pos)
                chunk = f.read(size - pos)
            pos = size
            text = chunk.decode('utf-8', 'replace')
            for raw in text.splitlines():
                emit(parse_line(state, raw))
            write_state(state)
            idle = 0
        else:
            idle += 1
            if idle % 10 == 0:
                write_state(state)
        # Patch progress: real bytes on disk, real rate, real ETA.
        if ggpk is not None and not once:
            written, total, pct = patch_progress(ggpk)
            now = time.monotonic()
            mbps = 0.0
            if prev is not None:
                dt = max(0.001, now - prev[0])
                mbps = max(0.0, (written - prev[1]) / dt / 1_000_000.0)
            if prev is None or now - prev[0] >= 5.0:
                prev = (now, written)
            eta = int((total - written) / (mbps * 1_000_000)) if mbps > 0.5 and written < total else 0
            state['patching'] = pct < 99.5 and written > 0
            state['patch'] = {
                'total_gb': human_gb(total),
                'written_gb': human_gb(written),
                'pct': round(pct, 2),
                'mbps': round(mbps, 1),
                'eta_s': eta,
            }
            ipct = int(pct)
            if pct < 99.5 and ipct != last_pct and written > 0:
                last_pct = ipct
                emit([{'ts': int(time.time()), 'at': time.strftime('%Y/%m/%d %H:%M:%S'),
                       'kind': 'patch_progress', 'state': {'area': '', 'level': 0,
                       'character': '', 'deaths': int(state.get('deaths', 0))},
                       'data': state['patch']}])
                write_state(state)
        if once:
            write_state(state)
            return 0
        time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--log')
    ap.add_argument('--replay', action='store_true')
    ap.add_argument('--once', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--probe', action='store_true')
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    if args.probe:
        g = find_ggpk()
        if not g:
            print(json.dumps({'ggpk': None}))
            return 2
        w, t, p = patch_progress(g)
        print(json.dumps({'ggpk': str(g), 'written_gb': human_gb(w),
                          'total_gb': human_gb(t), 'pct': round(p, 2)}))
        return 0

    log = find_log(args.log)
    if not log or not log.exists():
        print('Path of Exile 2 Client.txt not found. Start the game once, '
              'or pass --log PATH.', file=sys.stderr)
        return 2
    return follow(log, replay=args.replay, once=args.once)


if __name__ == '__main__':
    sys.exit(main())
