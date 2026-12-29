#!/usr/bin/env python3
"""Blood Live Connector — public station page + authenticated REST API + MCP server.

An external helper process (Blood has no HTTP server stdlib). It reads the Blood Live
show packs, catalog, schedule, live log and event queue, and exposes:

  Public (no auth):
    GET /                     station page (HTML)
    GET /page                 station page (HTML)
    GET /health               {"ok": true}
    GET /openapi.json         OpenAPI 3.0 description of the API
    GET /api/public/station   public station summary (JSON)

  Authenticated (Authorization: Bearer <key> or X-API-Key: <key>):
    GET  /api/status          live status, active host/show, flags
    GET  /api/transcript      recent on-air transcript lines
    GET  /api/thoughts        private 5-step inner thoughts from scene beats (operator view)
    GET  /api/catalog         station catalog text + parsed products
    GET  /api/schedule        programming / schedule
    GET  /api/shows           show packs and cast
    POST /api/send            queue an owner line on air  {"text": "..."}  (write)
    POST /api/admin           queue an admin command on air {"text": "..."} (write)
    POST /mcp                 MCP JSON-RPC 2.0 endpoint (tools/list, tools/call)

Key resolution: --api-key, env BLOOD_LIVE_CONNECTOR_KEY, or
~/.config/blood-live/connector_key (created with a random key on first run).
"""
import argparse
import csv
import html
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
EVENTS = Path(os.environ.get('BLOOD_LIVE_EVENTS', '/tmp/blood-live-events.txt'))
SCHEDULE_TXT = ROOT / 'schedule.txt'
KEY_PATH = Path.home() / '.config' / 'blood-live' / 'connector_key'
MUSE_DROP_PATH = Path(os.environ.get('BLOOD_LIVE_MUSE_DROP', str(Path.home() / '.config' / 'blood-live' / 'muse_drop.txt')))
# Private 5-step scene thoughts written by live.blood (never spoken on air, never people memory).
THOUGHTS_PATH = Path(os.environ.get('BLOOD_LIVE_THOUGHTS', '/tmp/blood-live-thoughts.log'))
NET_STATUS_PATH = Path(os.environ.get('BLOOD_LIVE_NET_STATUS', '/tmp/blood-live-platform-status.json'))
NETWORK_LINKS = {
    'tiktok': ('TikTok', 'https://www.tiktok.com/login'),
    'youtube': ('YouTube', 'https://studio.youtube.com'),
    'kick': ('Kick', 'https://dashboard.kick.com/channel/stream'),
    'twitch': ('Twitch', 'https://dashboard.twitch.tv/settings/stream'),
}
# CORS is opt-in: empty by default (server-to-server clients + curl need no CORS,
# and a wildcard on a localhost connector lets any web page call it). Set
# BLOOD_LIVE_CORS_ORIGIN=https://your.ui.example if a browser UI needs it.
CORS_ORIGIN = os.environ.get('BLOOD_LIVE_CORS_ORIGIN', '').strip()
MAX_MUSE_DROP_CHARS = 20000
THOUGHT_STEPS = [
    ('trigger', 'Trigger'),
    ('reflection', 'Reflection'),
    ('decision', 'Decision'),
    ('recommitment', 'Re-commitment'),
    ('conclusion', 'Conclusion'),
]

# Map show folders to the on-screen host name (kept in sync with Blood Live).
SHOW_HOSTS = {
    'iceman': 'ICEMAN',
    'dell-datacenter-evasion': 'BENJI',
    'anton-suits': 'DARIO',
    'susan': 'SUSAN',
    'muse': 'MUSE SPARK',
    'muse-glimmer': 'MUSE GLIMMER',
    'bishop': 'BISHOP',
}
HOST_ORDER = ['ICEMAN', 'DARIO', 'BENJI', 'SUSAN', 'MUSE SPARK', 'MUSE GLIMMER', 'BISHOP']
HOST_ROLES = {
    'ICEMAN': 'AI administrator & default co-host — British, relaxed, runs the station',
    'DARIO': 'Anton Suits host — curious suit salesman and resident joke writer',
    'BENJI': 'Dell Datacenter Evasion host — reluctant game salesman, mumbles, thinks computers are alive',
    'SUSAN': 'Heart and conscience of the show — people first, local AI first — and the news lady',
    'MUSE SPARK': "Meta's witty AI guest host (Muse Spark) — curious, quick, here to riff",
    'MUSE GLIMMER': "Meta's luminous AI guest host (Muse Glimmer) — bright, playful, curious",
    'BISHOP': "SIFTA swarm's oracle outside the skin — quiet, precise, biology-first systems thinker",
}


def normalize_host(name):
    """Map log/display host names to the canonical cast name."""
    low = ' '.join(str(name or '').strip().lower().split())
    if low in ('muse', 'muse spark', 'spark'):
        return 'MUSE SPARK'
    if low in ('glimmer', 'muse glimmer'):
        return 'MUSE GLIMMER'
    if low in ('ice man', 'iceman'):
        return 'ICEMAN'
    return str(name or '').strip().upper()


def resolve_log():
    for cand in (os.environ.get('BLOOD_LIVE_LOG'),
                 '/private/var/folders/gv/83jpzrx56z7153vpzrv43vr80000gn/T/opencode/tiktok_capture/bloodlive_live.log',
                 '/tmp/bloodlive_live.log'):
        if cand and os.path.exists(cand):
            return Path(cand)
    return None


LOG_PATH = resolve_log()


def read_text(path, alt=''):
    try:
        return Path(path).read_text(errors='replace')
    except Exception:
        return alt


def clean_line(s, maxlen=300):
    s = ' '.join(str(s or '').replace('\r', ' ').replace('\n', ' ').split())
    return s[:maxlen].strip()


def parse_shows():
    shows = []
    shows_dir = ROOT / 'shows'
    if not shows_dir.is_dir():
        return shows
    for d in sorted(shows_dir.iterdir()):
        if not d.is_dir():
            continue
        name = d.name
        title = read_text(d / 'title.txt').strip() or name
        aliases = read_text(d / 'aliases.txt').strip()
        character = read_text(d / 'character.txt').strip()
        voice = read_text(d / 'voice.txt').strip()
        model = read_text(d / 'model.txt').strip()
        job_first = (read_text(d / 'job.txt').splitlines() or [''])[0].strip()
        shows.append({
            'name': name,
            'title': title,
            'aliases': [a.strip() for a in aliases.split(',') if a.strip()],
            'character': character,
            'host': SHOW_HOSTS.get(name, character.upper() or name.upper()),
            'voice': voice,
            'model': model,
            'summary': clean_line(job_first, 200),
            'has_clone_voice': (d / 'clone_voice.txt').exists(),
        })
    return shows


def parse_catalog():
    raw = read_text(ROOT / 'catalog.txt').strip()
    items = []
    for line in raw.splitlines():
        l = line.strip()
        if not l.startswith('- '):
            continue
        body = l[2:]
        name, _, desc = body.partition(' — ')
        if not desc:
            name, _, desc = body.partition(' - ')
        items.append({'name': clean_line(name, 80), 'description': clean_line(desc or body, 400)})
    return {'raw': raw, 'items': items}


def parse_schedule():
    rows = []
    p = ROOT / 'programming.csv'
    try:
        with open(p, newline='') as f:
            for r in csv.DictReader(f):
                rows.append({k: clean_line(v, 400) for k, v in r.items()})
    except Exception:
        pass
    order = []
    raw = read_text(SCHEDULE_TXT).strip()
    for line in raw.splitlines():
        l = line.strip()
        if l and not l.startswith('#'):
            order.append(l)
    return {'programming': rows, 'schedule': order}


def station_dirs():
    return {n: ROOT / 'shows' / n for n in SHOW_HOSTS}


def read_flags():
    def flag(p):
        v = read_text(p).strip()
        return v == '1' or v.lower() == 'true'
    return {
        'cam': flag('/tmp/iceman-cam-on'),
        'mic': flag('/tmp/iceman-mic-on'),
        'monitor': flag('/tmp/iceman-monitor-on'),
    }


def station_live():
    try:
        out = subprocess.run(['pgrep', '-f', 'blood-live live'], capture_output=True, timeout=3)
        return out.returncode == 0 and bool(out.stdout.strip())
    except Exception:
        return False


def count_people():
    lines = [l for l in read_text(ROOT / 'people_memory.txt').splitlines() if l.strip() and not l.startswith('#')]
    return len(lines)


def current_log():
    override = globals().get('_LOG_OVERRIDE')
    if override:
        return Path(override)
    return resolve_log()


def session_log_lines():
    """Lines from the current station run only (after the last Blood Live takeover marker)."""
    log = current_log()
    if not log:
        return []
    lines = read_text(log).splitlines()
    for idx in range(len(lines) - 1, -1, -1):
        if 'Blood Live takeover' in lines[idx]:
            return lines[idx + 1:]
    return lines[-4000:]


def parse_transcript(limit=20):
    """Reconstruct on-air lines from the live log (oldest -> newest)."""
    log = current_log()
    if not log:
        return []
    lines = session_log_lines()
    # Walk the current run, tracking the active host from switch/presentation markers.
    tail = lines[-4000:]
    host = 'ICEMAN'
    presentation_host = host
    out = []
    for line in tail:
        l = line.strip()
        m = re.match(r'^\[host\]\s+([A-Za-z ]+?)\s+live\b', l, re.I)
        if m:
            host = normalize_host(m.group(1))
            continue
        m = re.match(r'^\[presentation\]\s+start\s+(\S+)', l)
        if m:
            presentation_host = SHOW_HOSTS.get(m.group(1), host)
            host = presentation_host
            continue
        m = re.match(r'^\[presentation\]\s+finished\s+->\s+([^(]+)', l)
        if m:
            host = 'ICEMAN'
            continue
        m = re.match(r'^\[pitch\]\s+(.+)$', l)
        if m:
            out.append({'speaker': presentation_host, 'kind': 'pitch', 'text': clean_line(m.group(1), 400)})
            continue
        m = re.match(r'^\[(?:engage|reply)\s+@[^\]]*\]\s*(.+)$', l)
        if m:
            text = clean_line(m.group(1), 400)
            if text and not text.startswith('Best regards'):
                out.append({'speaker': host, 'kind': 'reply', 'text': text})
            continue
        m = re.match(r'^\[admin\s+@[^\]]*\]\s+(.+)$', l)
        if m:
            out.append({'speaker': 'GEORGE (owner)', 'kind': 'owner', 'text': clean_line(m.group(1), 400)})
            continue
        m = re.match(r'^\[host\]\s+(.*chatter)\s*$', l)
        if m:
            out.append({'speaker': host, 'kind': 'chatter', 'text': clean_line(m.group(1), 100)})
            continue
    if limit > 0:
        out = out[-limit:]
    return out


def parse_thoughts(limit=20):
    """Parse [thought] HOST (scene, mood): Trigger: ... | Reflection: ... lines.

    Each scene beat's private thought is logged by live.blood and appended to
    THOUGHTS_PATH; it is never spoken on air. Unparsable lines are kept with
    raw=True so the operator still sees them.
    """
    raw = read_text(THOUGHTS_PATH, '')
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    out = []
    for line in lines:
        m = re.match(r'^\[thought\]\s+(.+?)\s+\(([^,]+),\s*mood\s+([^)]+)\):\s*(.*)$', line)
        if not m:
            entry = {'host': '', 'scene': '', 'mood': '', 'text': line, 'raw': True}
            for key, _ in THOUGHT_STEPS:
                entry[key] = ''
            out.append(entry)
            continue
        host = normalize_host(m.group(1))
        scene = m.group(2).strip()
        mood = m.group(3).strip()
        body = m.group(4).strip()
        steps = {}
        for part in body.split('|'):
            piece = part.strip()
            low = piece.lower()
            for key, label in THOUGHT_STEPS:
                if low.startswith(label.lower() + ':') or low.startswith(label.lower().replace('-', '') + ':'):
                    steps[key] = piece.split(':', 1)[1].strip()
        entry = {'host': host, 'scene': scene, 'mood': mood, 'text': body, 'raw': False}
        for key, _ in THOUGHT_STEPS:
            entry[key] = steps.get(key, '')
        out.append(entry)
    out = out[-limit:]
    return out


def live_networks():
    """Networks the current run is live on, from the current-run log.

    TikTok is always the primary target; YouTube is listed only when the encoder
    started with the multistream tee AND ffmpeg has not reported its slave failed.
    """
    if not station_live():
        return []
    lines = session_log_lines()[-4000:]
    tail = '\n'.join(lines)
    nets = ['TikTok']
    last_ms = ''
    for line in lines:
        if 'live: multistream ON' in line:
            last_ms = line
    if last_ms:
        part = last_ms.split('—', 1)[-1].split('(', 1)[0]
        parsed = [n.strip() for n in part.split('+') if n.strip()]
        if parsed:
            nets = [n for n in parsed if f'[net] {n} not connected' not in tail]
            if 'TikTok' not in nets:
                nets.insert(0, 'TikTok')
    return nets


def current_activity():
    log = current_log()
    host = 'ICEMAN'
    showing = ''
    if log:
        tail = session_log_lines()[-600:]
        for line in tail:
            m = re.match(r'^\[host\]\s+([A-Za-z ]+?)\s+live\b', line.strip(), re.I)
            if m:
                host = normalize_host(m.group(1))
            m = re.match(r'^\[presentation\]\s+start\s+(\S+)', line.strip())
            if m:
                showing = m.group(1)
                host = SHOW_HOSTS.get(showing, host)
            m = re.match(r'^\[presentation\]\s+finished\s+->\s+idle', line.strip())
            if m:
                showing = ''
                host = 'ICEMAN'
    flags = read_flags()
    live = station_live()
    return {
        'station_live': live,
        'current_host': host if live else '',
        'current_presentation': showing if live else '',
        'flags': flags,
        'active_show': read_text(ROOT / 'active_show.txt').strip(),
        'networks': [NETWORK_LINKS[k][0] for k, v in verified_networks().items() if v],
    }


def verified_networks():
    """Platform-confirmed LIVE status from net_status_bridge.py (max 45 s old)."""
    try:
        if not NET_STATUS_PATH.exists():
            return {}
        if time.time() - NET_STATUS_PATH.stat().st_mtime > 45:
            return {}
        import json as _json
        data = _json.loads(NET_STATUS_PATH.read_text())
        live = data.get('live') or {}
        return {k: bool(live.get(k)) for k in NETWORK_LINKS}
    except Exception:
        return {}


def public_station():
    shows = parse_shows()
    schedule = parse_schedule()
    catalog = parse_catalog()
    activity = current_activity()
    cast = [{'name': h, 'role': HOST_ROLES.get(h, '')} for h in HOST_ORDER]
    return {
        'brand': read_text(ROOT / 'brand.txt').strip() or 'GEORGE ANTON LIVE',
        'tagline': 'Collaborative live radio/TV for creators, powered by Blood Live — people first, AI showrunner.',
        'station_live': activity['station_live'],
        'current_host': activity['current_host'],
        'current_presentation': activity['current_presentation'],
        'networks': [NETWORK_LINKS[k][0] for k, v in verified_networks().items() if v],
        'networks_verified': verified_networks(),
        'cast': cast,
        'shows': [{'name': s['name'], 'title': s['title'], 'host': s['host'], 'summary': s['summary']} for s in shows],
        'schedule': schedule,
        'catalog': catalog,
        'generated_at': int(time.time()),
    }


FOLLOWER_CACHE = {'at': 0.0, 'data': {}}


def follower_stats():
    """Best-effort follower counts across the four networks (public pages/APIs only)."""
    now = time.time()
    if now - FOLLOWER_CACHE['at'] < 60.0 and FOLLOWER_CACHE['data']:
        return FOLLOWER_CACHE['data']
    out = {'tiktok': None, 'youtube': None, 'kick': None, 'twitch': None, 'checked_at': int(now)}
    # YouTube: channel about page -> subscriberCountText
    try:
        import urllib.request
        req = urllib.request.Request('https://www.youtube.com/@georgeanton/about',
                                     headers={'User-Agent': 'Mozilla/5.0'})
        html = urllib.request.urlopen(req, timeout=10).read().decode('utf-8', 'replace')
        m = (re.search(r'"subscriberCountText":"([^"]+)"', html)
             or re.search(r'"subscriberCountText":\{"simpleText":"([^"]+)"', html))
        if m:
            out['youtube'] = m.group(1)
    except Exception:
        pass
    # Kick: public channel API
    try:
        import urllib.request, json as _json
        req = urllib.request.Request('https://kick.com/api/v2/channels/antonpictures',
                                     headers={'User-Agent': 'Mozilla/5.0'})
        data = _json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        out['kick'] = data.get('followers_count')
        live = data.get('livestream') or {}
        out['kick_viewers'] = live.get('viewer_count')
    except Exception:
        pass
    FOLLOWER_CACHE['at'] = now
    FOLLOWER_CACHE['data'] = out
    return out


def do_send(text, mode='owner'):
    text = clean_line(text, 400)
    if not text:
        return {'ok': False, 'error': 'empty text'}
    if text.startswith(('adminvoice|', 'comment|', 'musesay|')) or '|' in text:
        text = text.replace('|', ' ')
    try:
        with open(EVENTS, 'a') as f:
            if mode == 'musesay':
                f.write(f"{int(time.time() * 1000)}|musesay|muse|{text}\n")
            else:
                f.write(f"{int(time.time() * 1000)}|{mode}|igeorgeanton|{text}\n")
    except Exception as e:
        return {'ok': False, 'error': str(e)}
    return {'ok': True, 'queued': text, 'mode': mode, 'station_live': station_live()}


def muse_drop_save(text, append=False):
    """Save text transferred from another conversation into Muse's context file."""
    text = str(text or '')
    if not text.strip():
        return {'ok': False, 'error': 'empty text'}
    if len(text) > MAX_MUSE_DROP_CHARS:
        text = text[:MAX_MUSE_DROP_CHARS]
    try:
        MUSE_DROP_PATH.parent.mkdir(parents=True, exist_ok=True)
        if append:
            old = MUSE_DROP_PATH.read_text(errors='replace') if MUSE_DROP_PATH.exists() else ''
            MUSE_DROP_PATH.write_text((old.rstrip('\n') + '\n' + text + '\n') if old.strip() else (text + '\n'))
        else:
            MUSE_DROP_PATH.write_text(text + '\n')
        return {'ok': True, 'path': str(MUSE_DROP_PATH), 'chars': len(text), 'appended': bool(append)}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def muse_drop_read():
    try:
        return MUSE_DROP_PATH.read_text(errors='replace') if MUSE_DROP_PATH.exists() else ''
    except Exception:
        return ''


def tool_defs():
    return [
        {
            'name': 'get_station_status',
            'description': 'Get whether GEORGE ANTON LIVE is on air, the active AI host and presentation, camera/mic/monitor flags, and remembered people count.',
            'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
            'classification': 'read',
        },
        {
            'name': 'get_on_air_transcript',
            'description': 'Get the most recent lines spoken on air by the station hosts and owner, oldest first.',
            'inputSchema': {
                'type': 'object',
                'properties': {'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 20}},
                'additionalProperties': False,
            },
            'classification': 'read',
        },
        {
            'name': 'get_inner_thoughts',
            'description': 'Get the most recent private 5-step inner thoughts (Trigger, Reflection, Decision, Re-commitment, Conclusion) of the AI hosts from scene beats, oldest first. These are private thoughts, never spoken on air.',
            'inputSchema': {
                'type': 'object',
                'properties': {'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 10}},
                'additionalProperties': False,
            },
            'classification': 'read',
        },
        {
            'name': 'get_catalog',
            'description': 'Get the station product catalog (Anton Suits, Dell Datacenter Evasion, BTC commentary, YouTube Ad Punisher) with prices and descriptions.',
            'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
            'classification': 'read',
        },
        {
            'name': 'get_schedule',
            'description': 'Get the programmed shows and the current on-air schedule order.',
            'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
            'classification': 'read',
        },
        {
            'name': 'send_to_muse',
            'description': 'Transfer text (code, notes, a message, context from another conversation) to the live Muse bridge so Muse knows it on air. This is context material, not spoken verbatim.',
            'inputSchema': {
                'type': 'object',
                'properties': {'text': {'type': 'string', 'minLength': 1}, 'append': {'type': 'boolean', 'default': False}},
                'required': ['text'],
                'additionalProperties': False,
            },
            'classification': 'write',
        },
        {
            'name': 'send_to_show',
            'description': 'Send a short message/question from the owner to the live show. The active AI host hears it as if George spoke it and answers on air. This is broadcast live and cannot be unsaid.',
            'inputSchema': {
                'type': 'object',
                'properties': {'text': {'type': 'string', 'minLength': 1, 'maxLength': 280}},
                'required': ['text'],
                'additionalProperties': False,
            },
            'classification': 'write',
        },
    ]


def call_tool(name, args):
    args = args or {}
    if name == 'get_station_status':
        a = current_activity()
        return {
            'station_live': a['station_live'],
            'current_host': a['current_host'],
            'current_presentation': a['current_presentation'],
            'flags': a['flags'],
            'active_show': a['active_show'],
            'people_remembered': count_people(),
            'brand': read_text(ROOT / 'brand.txt').strip() or 'GEORGE ANTON LIVE',
        }
    if name == 'get_on_air_transcript':
        try:
            limit = int(args.get('limit', 20))
        except Exception:
            limit = 20
        limit = max(1, min(100, limit))
        return {'lines': parse_transcript(limit)}
    if name == 'get_inner_thoughts':
        try:
            limit = int(args.get('limit', 10))
        except Exception:
            limit = 10
        limit = max(1, min(100, limit))
        return {'thoughts': parse_thoughts(limit), 'path': str(THOUGHTS_PATH)}
    if name == 'get_catalog':
        return parse_catalog()
    if name == 'get_schedule':
        return parse_schedule()
    if name == 'send_to_muse':
        return muse_drop_save(args.get('text', ''), bool(args.get('append', False)))
    if name == 'send_to_show':
        return do_send(args.get('text', ''), 'adminvoice')
    raise KeyError(name)


def openapi_spec(base):
    return {
        'openapi': '3.0.3',
        'info': {
            'title': 'Blood Live Station API',
            'version': '1.0.0',
            'description': 'Read station status/transcript/catalog/schedule and send a short owner message to the live show. Write action broadcasts live.',
        },
        'servers': [{'url': base.rstrip('/')}],
        'components': {
            'securitySchemes': {
                'bearerAuth': {'type': 'http', 'scheme': 'bearer'},
                'apiKeyAuth': {'type': 'apiKey', 'in': 'header', 'name': 'X-API-Key'},
            }
        },
        'security': [{'bearerAuth': []}, {'apiKeyAuth': []}],
        'paths': {
            '/health': {'get': {'summary': 'Health check', 'security': [], 'responses': {'200': {'description': 'ok'}}}},
            '/api/public/station': {'get': {'summary': 'Public station page data', 'security': [], 'responses': {'200': {'description': 'station summary'}}}},
            '/api/public/followers': {'get': {'summary': 'Best-effort follower counts per network (public pages/APIs)', 'security': [], 'responses': {'200': {'description': 'follower counts'}}}},
            '/api/public/networks': {'get': {'summary': 'Platform-confirmed LIVE status and login/connect links', 'security': [], 'responses': {'200': {'description': 'verified networks'}}}},
            '/api/status': {'get': {'summary': 'Live station status', 'responses': {'200': {'description': 'status'}}}},
            '/api/transcript': {'get': {'summary': 'Recent on-air transcript', 'parameters': [{'name': 'limit', 'in': 'query', 'schema': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 20}}], 'responses': {'200': {'description': 'transcript lines'}}}},
            '/api/thoughts': {'get': {'summary': 'Private 5-step inner thoughts from scene beats (not spoken on air)', 'parameters': [{'name': 'limit', 'in': 'query', 'schema': {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 20}}], 'responses': {'200': {'description': 'thoughts'}}}},
            '/api/catalog': {'get': {'summary': 'Station product catalog', 'responses': {'200': {'description': 'catalog'}}}},
            '/api/schedule': {'get': {'summary': 'Programming and schedule', 'responses': {'200': {'description': 'schedule'}}}},
            '/api/shows': {'get': {'summary': 'Show packs and cast', 'responses': {'200': {'description': 'shows'}}}},
            '/api/muse/drop': {
                'get': {'summary': 'Read text currently transferred to Muse', 'responses': {'200': {'description': 'text'}}},
                'post': {'summary': 'Transfer text to Muse (context for on-air replies)', 'requestBody': {'required': True, 'content': {'application/json': {'schema': {'type': 'object', 'properties': {'text': {'type': 'string'}, 'append': {'type': 'boolean'}}, 'required': ['text']}}}}, 'responses': {'200': {'description': 'saved'}, '401': {'description': 'unauthorized'}}},
            },
            '/api/send': {
                'post': {
                    'x-tool-classification': 'write',
                    'summary': 'Send an owner message to the live show (broadcast live)',
                    'requestBody': {'required': True, 'content': {'application/json': {'schema': {'type': 'object', 'properties': {'text': {'type': 'string', 'maxLength': 280}}, 'required': ['text']}}}},
                    'responses': {'200': {'description': 'queued'}, '400': {'description': 'bad request'}, '401': {'description': 'unauthorized'}},
                }
            },
            '/api/admin': {
                'post': {
                    'x-tool-classification': 'write',
                    'summary': 'Queue an admin command, or a verbatim MUSE guest line when host=MUSE',
                    'requestBody': {'required': True, 'content': {'application/json': {'schema': {'type': 'object', 'properties': {'text': {'type': 'string', 'maxLength': 280}, 'host': {'type': 'string', 'enum': ['MUSE']}}, 'required': ['text']}}}},
                    'responses': {'200': {'description': 'queued'}, '400': {'description': 'bad request'}, '401': {'description': 'unauthorized'}},
                }
            },
        },
    }


def page_html():
    st = public_station()
    live = st['station_live']
    e = html.escape
    cast_cards = ''.join(
        f'<div class="card"><div class="avatar">{e(c["name"][:1])}</div><h3>{e(c["name"])}</h3><p>{e(c["role"])}</p></div>'
        for c in st['cast']
    )
    show_rows = ''.join(
        f'<li><strong>{e(s["title"])}</strong> — hosted by <em>{e(s["host"])}</em><br><span>{e(s["summary"])}</span></li>'
        for s in st['shows']
    )
    products = ''.join(
        f'<li><strong>{e(it["name"])}</strong><br><span>{e(it["description"])}</span></li>'
        for it in st['catalog']['items']
    ) or '<li>Station catalog coming soon.</li>'
    schedule_rows = ''.join(
        f'<tr><td>{e(r.get("slot", ""))}</td><td>{e(r.get("block", ""))}</td><td>{e(r.get("host", ""))}</td><td>{e(r.get("status", ""))}</td></tr>'
        for r in st['schedule']['programming'] if r.get('status')
    )
    badge = '<span class="live">● LIVE NOW</span>' if live else '<span class="off">OFFLINE</span>'
    host_line = f'On air now: <strong>{e(st["current_host"])}</strong>' if live else 'Station offline — come back soon.'
    vn = st.get('networks_verified') or {}
    net_badges = ''
    for key, (label, url) in NETWORK_LINKS.items():
        if vn.get(key):
            net_badges += f'<a class="net on" href="{e(url)}" target="_blank" rel="noopener">{e(label)} LIVE</a>'
        else:
            net_badges += f'<a class="net off" href="{e(url)}" target="_blank" rel="noopener">Connect {e(label)}</a>'
    net_line = f'<div class="netrow"><span class="netlbl">NETWORKS</span>{net_badges}</div>'
    thoughts = parse_thoughts(8)
    thought_rows = ''
    for th in reversed(thoughts):
        steps = ''
        for key, label in THOUGHT_STEPS:
            if th.get(key):
                steps += f'<div class="step"><span class="stepname">{e(label)}</span> {e(th[key])}</div>'
        head = f'<strong>{e(th["host"] or "HOST")}</strong>'
        if th.get("scene"):
            head += f' <span class="meta">scene {e(th["scene"])} · mood {e(th["mood"])}</span>'
        body = steps or f'<div class="step">{e(th["text"])}</div>'
        thought_rows += f'<div class="thought">{head}{body}</div>'
    thoughts_section = (
        '<section><h2>Inner thoughts <span class="pill">private — never spoken on air</span></h2>'
        f'{thought_rows or "<p>No scene thoughts yet.</p>"}</section>'
    ) if thoughts else ''
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(st['brand'])} — Blood Live</title>
<style>
:root {{ color-scheme: dark; }}
* {{ box-sizing: border-box; }}
body {{ margin:0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif; color:#eef2ff;
  background: linear-gradient(160deg,#120a2e 0%,#24115f 45%,#0b2a63 100%); min-height:100vh; }}
.wrap {{ max-width: 980px; margin: 0 auto; padding: 36px 20px 60px; }}
header {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; margin-bottom:8px; }}
h1 {{ margin:0; font-size: clamp(28px, 5vw, 48px); letter-spacing:1px; background: linear-gradient(90deg,#a5d8ff,#f0abfc); -webkit-background-clip:text; background-clip:text; color:transparent; }}
.live {{ background:#dc2626; color:white; padding:6px 14px; border-radius:999px; font-weight:700; font-size:14px; }}
.off {{ background:#334155; color:#cbd5e1; padding:6px 14px; border-radius:999px; font-weight:700; font-size:14px; }}
.tag {{ color:#c7d2fe; font-size:18px; margin: 6px 0 26px; }}
section {{ background: rgba(15,23,42,.55); border:1px solid rgba(165,180,252,.22); border-radius:18px; padding:20px 22px; margin:18px 0; backdrop-filter: blur(6px); }}
h2 {{ margin:0 0 14px; font-size:20px; color:#bfdbfe; letter-spacing:.5px; }}
.grid {{ display:grid; grid-template-columns: repeat(auto-fit,minmax(170px,1fr)); gap:14px; }}
.card {{ background: rgba(255,255,255,.05); border:1px solid rgba(165,180,252,.18); border-radius:14px; padding:14px; }}
.avatar {{ width:44px; height:44px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-weight:800; background: linear-gradient(135deg,#7c3aed,#2563eb); margin-bottom:8px; }}
.card h3 {{ margin:0 0 6px; font-size:16px; }}
.card p {{ margin:0; font-size:13px; color:#cbd5e1; line-height:1.35; }}
ul {{ margin:0; padding-left:20px; line-height:1.5; }}
li {{ margin-bottom:10px; }}
span {{ color:#cbd5e1; font-size:14px; }}
table {{ width:100%; border-collapse:collapse; font-size:14px; }}
th,td {{ text-align:left; padding:8px 6px; border-bottom:1px solid rgba(148,163,184,.2); }}
footer {{ margin-top:26px; color:#94a3b8; font-size:13px; text-align:center; }}
.pill {{ display:inline-block; background:rgba(124,58,237,.35); border:1px solid rgba(196,181,253,.4); border-radius:999px; padding:2px 10px; font-size:12px; margin-left:6px; }}
.netrow {{ margin-top:8px; display:flex; gap:8px; align-items:center; }}
.netlbl {{ color:#94a3b8; font-size:12px; letter-spacing:1px; }}
.net {{ border-radius:999px; padding:3px 12px; font-size:13px; font-weight:700; text-decoration:none; display:inline-block; }}
.net.on {{ background:#dc2626; color:#fff; }}
.net.off {{ background:#1e293b; color:#cbd5e1; border:1px solid #475569; }}
.net:hover {{ filter:brightness(1.15); }}
.thought {{ background:rgba(255,255,255,.04); border:1px solid rgba(165,180,252,.16); border-radius:12px; padding:10px 12px; margin-bottom:10px; font-size:14px; line-height:1.45; }}
.thought .meta {{ color:#94a3b8; font-size:12px; margin-left:6px; }}
.thought .step {{ margin-top:4px; color:#e2e8f0; }}
.thought .stepname {{ display:inline-block; min-width:112px; color:#a5b4fc; font-size:12px; text-transform:uppercase; letter-spacing:.5px; }}
</style></head>
<body><div class="wrap">
<header><h1>{e(st['brand'])}</h1>{badge}</header>
<p class="tag">{e(st['tagline'])}</p>
<div>{e(host_line)}</div>
{net_line}
<section><h2>The Cast — humans + AI personalities</h2><div class="grid">{cast_cards}</div></section>
<section><h2>Shows &amp; Presentations</h2><ul>{show_rows}</ul></section>
{thoughts_section}
<section><h2>Schedule</h2><table><tr><th>#</th><th>Block</th><th>Host</th><th>Status</th></tr>{schedule_rows}</table></section>
<section><h2>Catalog</h2><ul>{products}</ul></section>
<footer>Powered by Blood Live<span class="pill">Collaboration, not battle</span><br>Generated {time.strftime('%Y-%m-%d %H:%M:%S')} · <a style="color:#93c5fd" href="/openapi.json">OpenAPI</a></footer>
</div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = 'BloodLiveConnector/1.0'
    sys_version = ''

    def version_string(self):
        # Never advertise the Python runtime version.
        return self.server_version

    def log_message(self, fmt, *args):
        try:
            sys.stderr.write(f"{time.strftime('%H:%M:%S')} {fmt % args}\n")
            sys.stderr.flush()
        except Exception:
            pass

    @property
    def api_key(self):
        return getattr(self.server, 'api_key', '')

    def _send(self, code, body=b'', ctype='application/json', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store')
        if ctype.startswith('text/html'):
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        if CORS_ORIGIN:
            self.send_header('Access-Control-Allow-Origin', CORS_ORIGIN)
            self.send_header('Vary', 'Origin')
            self.send_header('Access-Control-Allow-Headers', 'Authorization, X-API-Key, Content-Type, Accept')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _authed(self):
        key = self.api_key
        if not key:
            # Fail closed: a connector started without a key exposes no data or writes.
            return False
        auth = self.headers.get('Authorization', '')
        if auth.lower().startswith('bearer ') and secrets.compare_digest(auth[7:].strip(), key):
            return True
        if secrets.compare_digest(self.headers.get('X-API-Key', ''), key):
            return True
        return False

    def _json_body(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except Exception:
            n = 0
        n = max(0, min(n, 65536))
        raw = self.rfile.read(n) if n else b''
        try:
            return json.loads(raw.decode('utf-8') or '{}')
        except Exception:
            return None

    def _base(self):
        proto = 'https' if (self.headers.get('X-Forwarded-Proto') or '').strip().lower() == 'https' else 'http'
        host = (self.headers.get('X-Forwarded-Host') or self.headers.get('Host') or '127.0.0.1').strip()
        if not re.match(r'^[A-Za-z0-9.\-:\[\]]+$', host):
            host = '127.0.0.1'
        return f"{proto}://{host}"

    def do_OPTIONS(self):
        self._send(204)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/') or '/'
        qs = parse_qs(parsed.query)
        if path in ('/', '/page'):
            return self._send(200, page_html(), 'text/html; charset=utf-8')
        if path == '/health':
            return self._send(200, {'ok': True, 'station_live': station_live()})
        if path == '/openapi.json':
            return self._send(200, openapi_spec(self._base()))
        if path == '/api/public/station':
            return self._send(200, public_station())
        if path == '/api/public/networks':
            vn = verified_networks()
            return self._send(200, {'ok': True, 'verified': vn,
                                    'networks': [NETWORK_LINKS[k][0] for k, v in vn.items() if v],
                                    'detail': {k: {'label': NETWORK_LINKS[k][0], 'url': NETWORK_LINKS[k][1], 'live': bool(v)} for k, v in vn.items()}})
        if path == '/api/public/followers':
            return self._send(200, {'ok': True, **follower_stats()})
        if path == '/robots.txt':
            return self._send(200, 'User-agent: *\nAllow: /\n', 'text/plain')
        # authenticated API
        if path.startswith('/api/'):
            if not self._authed():
                return self._send(401, {'ok': False, 'error': 'unauthorized'})
            if path == '/api/status':
                a = current_activity()
                a.update({'ok': True, 'people_remembered': count_people(), 'brand': read_text(ROOT / 'brand.txt').strip() or 'GEORGE ANTON LIVE', 'time': int(time.time())})
                return self._send(200, a)
            if path == '/api/transcript':
                try:
                    limit = int((qs.get('limit') or ['20'])[0])
                except Exception:
                    limit = 20
                limit = max(1, min(100, limit))
                return self._send(200, {'ok': True, 'lines': parse_transcript(limit)})
            if path == '/api/thoughts':
                try:
                    limit = int((qs.get('limit') or ['20'])[0])
                except Exception:
                    limit = 20
                limit = max(1, min(100, limit))
                return self._send(200, {'ok': True, 'thoughts': parse_thoughts(limit), 'path': str(THOUGHTS_PATH)})
            if path == '/api/catalog':
                d = parse_catalog()
                d['ok'] = True
                return self._send(200, d)
            if path == '/api/schedule':
                d = parse_schedule()
                d['ok'] = True
                return self._send(200, d)
            if path == '/api/shows':
                return self._send(200, {'ok': True, 'shows': parse_shows()})
            if path == '/api/muse/drop':
                return self._send(200, {'ok': True, 'text': muse_drop_read(), 'path': str(MUSE_DROP_PATH)})
            return self._send(404, {'ok': False, 'error': 'not found'})
        return self._send(404, {'ok': False, 'error': 'not found'})

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/') or '/'
        body = self._json_body()
        if not isinstance(body, dict):
            return self._send(400, {'ok': False, 'error': 'invalid json'})
        if path == '/api/muse/drop':
            if not self._authed():
                return self._send(401, {'ok': False, 'error': 'unauthorized'})
            res = muse_drop_save(body.get('text', ''), bool(body.get('append', False)))
            return self._send(200 if res.get('ok') else 400, res)
        if path == '/mcp':
            if not self._authed():
                return self._send(401, {'ok': False, 'error': 'unauthorized'})
            return self._send(200, handle_mcp(body, self._base()))
        if path in ('/api/send', '/api/admin'):
            if not self._authed():
                return self._send(401, {'ok': False, 'error': 'unauthorized'})
            if path == '/api/send':
                mode = 'adminvoice'
            elif str(body.get('host', '')).strip().upper() == 'MUSE':
                # Real Muse guest reply: speak verbatim as MUSE (TTS, caption, Muse card).
                mode = 'musesay'
            else:
                mode = 'comment'
            res = do_send(body.get('text', ''), mode)
            return self._send(200 if res.get('ok') else 400, res)
        return self._send(404, {'ok': False, 'error': 'not found'})


def handle_mcp(body, base):
    """Minimal MCP JSON-RPC 2.0 handler (stateless Streamable HTTP style)."""
    if isinstance(body, list):
        return [handle_mcp(b, base) for b in body]
    if not isinstance(body, dict):
        return {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'Invalid Request'}}
    rid = body.get('id')
    method = body.get('method', '')
    params = body.get('params') or {}
    if method == 'initialize':
        return {
            'jsonrpc': '2.0', 'id': rid,
            'result': {
                'protocolVersion': params.get('protocolVersion') or '2025-03-26',
                'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': {'name': 'blood-live', 'version': '1.0.0'},
                'instructions': 'Blood Live station connector: read status/transcript/catalog/schedule; send_to_show broadcasts an owner message live.',
            },
        }
    if method in ('notifications/initialized', 'initialized'):
        return {'jsonrpc': '2.0', 'id': rid, 'result': {}}
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': rid, 'result': {}}
    if method == 'tools/list':
        tools = []
        for t in tool_defs():
            tools.append({'name': t['name'], 'description': t['description'], 'inputSchema': t['inputSchema']})
        return {'jsonrpc': '2.0', 'id': rid, 'result': {'tools': tools}}
    if method == 'tools/call':
        name = params.get('name', '')
        args = params.get('arguments') or {}
        try:
            result = call_tool(name, args)
            payload = {'jsonrpc': '2.0', 'id': rid, 'result': {'content': [{'type': 'text', 'text': json.dumps(result)}], 'isError': False}}
            # Include structuredContent when supported by client (MCP 2025-06-18+).
            payload['result']['structuredContent'] = result
            return payload
        except KeyError:
            return {'jsonrpc': '2.0', 'id': rid, 'error': {'code': -32602, 'message': f'Unknown tool: {name}'}}
        except Exception as e:
            return {'jsonrpc': '2.0', 'id': rid, 'result': {'content': [{'type': 'text', 'text': json.dumps({'ok': False, 'error': str(e)})}], 'isError': True}}
    return {'jsonrpc': '2.0', 'id': rid, 'error': {'code': -32601, 'message': f'Method not found: {method}'}}


def load_key(arg_key='', allow_create=True):
    key = (arg_key or os.environ.get('BLOOD_LIVE_CONNECTOR_KEY', '') or read_text(KEY_PATH)).strip()
    if not key and allow_create:
        key = 'bl_' + secrets.token_urlsafe(24)
        try:
            KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
            KEY_PATH.write_text(key + '\n')
            os.chmod(KEY_PATH, 0o600)
        except Exception:
            pass
    return key


def make_server(host='127.0.0.1', port=8787, api_key=''):
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True
    srv.api_key = api_key
    return srv


def main():
    global LOG_PATH
    ap = argparse.ArgumentParser(description='Blood Live connector: station page + API + MCP')
    ap.add_argument('--host', default=os.environ.get('BLOOD_LIVE_CONNECTOR_HOST', '127.0.0.1'))
    ap.add_argument('--port', type=int, default=int(os.environ.get('BLOOD_LIVE_CONNECTOR_PORT', '8787')))
    ap.add_argument('--api-key', default='')
    ap.add_argument('--log', default='')
    ap.add_argument('--print-key', action='store_true')
    args = ap.parse_args()
    if args.log:
        globals()['_LOG_OVERRIDE'] = args.log
    key = load_key(args.api_key)
    srv = make_server(args.host, args.port, key)
    print(f"Blood Live connector listening on http://{args.host}:{args.port}", flush=True)
    print(f"  station page: http://{args.host}:{args.port}/", flush=True)
    print(f"  OpenAPI:      http://{args.host}:{args.port}/openapi.json", flush=True)
    if args.print_key:
        print(f"  API key: {key}", flush=True)
    else:
        print(f"  API key file: {KEY_PATH} (send Authorization: Bearer <key>)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
