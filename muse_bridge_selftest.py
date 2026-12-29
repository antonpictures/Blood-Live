#!/usr/bin/env python3
"""Offline self-test for muse_bridge.py (mock Meta Model API + mock Blood Live connector)."""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import muse_bridge as MB  # noqa: E402

STATE = {
    'lines': [],
    'meta_requests': [],
    'meta_auth': [],
    'sent': [],
}
META_KEY = 'test-meta-key-DO-NOT-LEAK'
CONN_KEY = 'test-conn-key-DO-NOT-LEAK'


class MockMeta(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b'{}'
        body = json.loads(raw.decode())
        STATE['meta_auth'].append(self.headers.get('Authorization', ''))
        STATE['meta_requests'].append(body)
        long_reply = 'Muse here live on air! ' + ' '.join(f'word{i}' for i in range(1, 60)) + ' https://example.com 😀'
        resp = {
            'id': 'chatcmpl-test',
            'model': body.get('model', 'muse-spark-1.3'),
            'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': long_reply}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 1200, 'completion_tokens': 400, 'total_tokens': 1600},
        }
        out = json.dumps(resp).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)


class MockConnector(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _auth_ok(self):
        return self.headers.get('Authorization', '') == f'Bearer {CONN_KEY}'

    def do_GET(self):
        if not self._auth_ok():
            self.send_response(401)
            self.end_headers()
            return
        if self.path.startswith('/api/transcript'):
            out = json.dumps({'ok': True, 'lines': STATE['lines']}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if not self._auth_ok():
            self.send_response(401)
            self.end_headers()
            return
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n).decode() or '{}')
        if self.path.rstrip('/') == '/api/admin':
            STATE['sent'].append(body)
            out = json.dumps({'ok': True, 'queued': body.get('text'), 'mode': 'musesay'}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return
        self.send_response(404)
        self.end_headers()


def start(server):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), server)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}'


def add_owner(text):
    STATE['lines'].append({'speaker': 'GEORGE (owner)', 'kind': 'owner', 'text': text})
    # keep only last 50 like the real connector
    STATE['lines'] = STATE['lines'][-50:]


def add_host(text, speaker='ICEMAN'):
    STATE['lines'].append({'speaker': speaker, 'kind': 'reply', 'text': text})
    STATE['lines'] = STATE['lines'][-50:]


def main():
    meta_srv, meta_url = start(MockMeta)
    conn_srv, conn_url = start(MockConnector)
    tmp = Path(tempfile.mkdtemp(prefix='muse_bridge_test_'))
    mem = tmp / 'muse_memory.md'
    mem.write_text('# memory\nSIFTA_MARKER Ioan is in entertainment since 1999 and Anton Pictures makes games. Collaboration not battle.')
    state = tmp / 'state.json'
    log = tmp / 'bridge.jsonl'
    drop = tmp / 'muse_drop.txt'
    ask = tmp / 'muse_ask.txt'
    ask.write_text('')
    drop.write_text('MEMORY_TRANSPORT_CODE_42')
    person_handle = 'vicky_live_handle'
    try:
        add_host('Welcome to GEORGE ANTON LIVE, everybody!')
        b = MB.MuseBridge(
            connector_url=conn_url, connector_key=CONN_KEY, meta_key=META_KEY,
            meta_url=meta_url + '/v1/chat/completions', model='muse-spark-1.3',
            memory_path=mem, state_path=state, log_path=log,
            cooldown_s=20.0, max_words=40, drop_path=drop, ask_path=ask,
        )
        # baseline poll: old transcript must NOT trigger
        b.poll_once(now=1000.0)
        assert len(STATE['meta_requests']) == 0, 'baseline must not trigger'
        assert len(b.lines) == 1 and b.lines[0]['speaker'] == 'ICEMAN' and b.lines[0]['time'], b.lines

        # 1) "Hey Muse" in owner/admin chat -> Meta call -> POST /api/admin host MUSE
        add_owner('Hey Muse, what do you think about our show?')
        add_host('We are live with humans and AI.', 'SUSAN')
        b.poll_once(now=1001.0)
        assert len(STATE['meta_requests']) == 1, STATE['meta_requests']
        req = STATE['meta_requests'][0]
        assert STATE['meta_auth'][-1] == f'Bearer {META_KEY}'
        assert req['model'] == 'muse-spark-1.3'
        sysmsg = req['messages'][0]['content']
        usermsg = req['messages'][1]['content']
        assert "You are Muse Spark, Ioan's agent, live guest, short spoken lines, no shouting match." in sysmsg
        assert 'SIFTA_MARKER' in sysmsg and 'Anton Pictures' in sysmsg and 'Collaboration not battle' in sysmsg
        assert 'TEXT TRANSFERRED FROM THE ARCHITECT' in sysmsg and 'MEMORY_TRANSPORT_CODE_42' in sysmsg, 'drop text missing from system prompt'
        assert 'GEORGE (owner)|Hey Muse, what do you think about our show?|' in usermsg, usermsg
        assert 'SUSAN|We are live with humans and AI.|' in usermsg
        assert '1200' not in json.dumps(STATE['sent'])  # sanity
        assert len(STATE['sent']) == 1
        sent = STATE['sent'][0]
        assert sent.get('host') == 'MUSE', sent
        reply = sent.get('text', '')
        words = reply.split()
        assert 0 < len(words) <= 40, (len(words), reply)
        assert 'https://' not in reply and 'word35' in reply and 'word36' not in reply, reply
        # log has cost + token usage, no secrets
        logs = [json.loads(x) for x in log.read_text().strip().splitlines()]
        rep = [x for x in logs if x.get('type') == 'reply'][-1]
        assert rep['prompt_tokens'] == 1200 and rep['completion_tokens'] == 400
        assert rep['cost_usd'] > 0 and rep['sent_to_show'] is True and rep['truncated'] is True
        rawlog = log.read_text()
        assert META_KEY not in rawlog and CONN_KEY not in rawlog, 'secrets leaked into log'
        assert 'people_memory' not in sysmsg and person_handle not in sysmsg
        assert b.last_reply_at > 0

        # 2) rate limit 1 reply / 20s
        add_owner('Hey Muse, one more question right away?')
        b.poll_once(now=1005.0)
        assert len(STATE['meta_requests']) == 1, 'rate limit failed'
        logs = [json.loads(x) for x in log.read_text().strip().splitlines()]
        assert any(x.get('type') == 'skip' and 'cooldown' in x.get('reason', '') for x in logs)

        # 3) kill switch "Muse stop"
        add_owner('Muse stop')
        b.poll_once(now=1006.0)
        assert b.paused is True
        assert Path('/tmp/blood-live-muse-stopped').exists()
        add_owner('Hey Muse, can you hear me now?')
        b.poll_once(now=1100.0)
        assert len(STATE['meta_requests']) == 1, 'paused bridge must not call Meta'

        # 4) resume "Muse start"
        add_owner('Muse start')
        b.poll_once(now=1101.0)
        assert b.paused is False
        add_owner('Hey Muse, welcome back — what is next?')
        b.poll_once(now=1102.0)
        assert len(STATE['meta_requests']) == 2, 'resume failed'
        assert len(STATE['sent']) == 2 and STATE['sent'][-1].get('host') == 'MUSE'

        # 5) scheduled guest bit
        b.guest_every_s = 30.0
        b.last_guest_at = 0.0
        b.poll_once(now=1200.0)
        assert len(STATE['meta_requests']) == 3, 'scheduled guest bit failed'
        logs = [json.loads(x) for x in log.read_text().strip().splitlines()]
        assert any(x.get('type') == 'reply' and x.get('trigger') == 'scheduled' for x in logs)

        # 6) direct ask file: owner line without "Hey Muse" while Muse is the active host
        b.guest_every_s = 0.0
        ask.write_text('We need to be one')
        b.poll_once(now=1300.0)
        assert len(STATE['meta_requests']) == 4, 'ask file trigger failed'
        assert STATE['sent'][-1].get('host') == 'MUSE'
        assert 'We need to be one' in STATE['meta_requests'][-1]['messages'][1]['content']
        assert b.last_ask == 'We need to be one'
        # same ask is not repeated
        b.poll_once(now=1400.0)
        assert len(STATE['meta_requests']) == 4, 'ask file re-triggered'

        # 7) ask file kill switch "Muse stop" and resume "Muse start"
        ask.write_text('Muse stop')
        b.poll_once(now=1500.0)
        assert b.paused is True
        ask.write_text('Hey Muse, are you there?')
        b.poll_once(now=1600.0)
        assert len(STATE['meta_requests']) == 4, 'paused ask must not call Meta'
        ask.write_text('Muse start')
        b.poll_once(now=1601.0)
        assert b.paused is False
        ask.write_text('Now answer me please')
        b.poll_once(now=1602.0)
        assert len(STATE['meta_requests']) == 5, 'ask after resume failed'

        # 8) owner rule: no OpenCode Go fallback for Muse when Meta key is missing
        REQS_BEFORE = len(STATE['meta_requests'])
        b5 = MB.MuseBridge(
            connector_url=conn_url, connector_key=CONN_KEY, meta_key='',
            opencode_token='should-not-be-used',
            opencode_url=meta_url + '/should-never-be-called',
            meta_url=meta_url + '/v1/chat/completions', model='muse-spark-1.3',
            memory_path=mem, state_path=tmp / 'state5.json', log_path=tmp / 'bridge5.jsonl',
            cooldown_s=20.0, max_words=40, drop_path=drop, ask_path=tmp / 'ask5.txt',
        )
        r = b5.reply_to('hey_muse', 'Hello Muse', now=2000.0)
        assert r is None, 'missing Meta key must not fall back to OpenCode Go'
        assert len(STATE['meta_requests']) == REQS_BEFORE
        log5 = (tmp / 'bridge5.jsonl').read_text()
        assert 'missing_meta_api_key' in log5 and 'should-not-be-used' not in log5

        # 9) Meta API key added later (file appears) is picked up without restarting
        keyf = tmp / 'meta_key.txt'
        keyf.write_text('')
        b6 = MB.MuseBridge(
            connector_url=conn_url, connector_key=CONN_KEY, meta_key='',
            meta_key_file=str(keyf),
            meta_url=meta_url + '/v1/chat/completions', model='muse-spark-1.3',
            memory_path=mem, state_path=tmp / 'state6.json', log_path=tmp / 'bridge6.jsonl',
            cooldown_s=20.0, max_words=40, drop_path=drop, ask_path=tmp / 'ask6.txt',
        )
        assert b6.reply_to('hey_muse', 'no key yet', now=3000.0) is None
        keyf.write_text(META_KEY)
        r6 = b6.reply_to('hey_muse', 'key is here now', now=3100.0)
        assert r6 is not None and r6.get('sent_to_show') is True, 'late key file was not picked up'

        # clean up stop flag so a real run is not stuck paused
        try:
            if Path('/tmp/blood-live-muse-stopped').exists():
                Path('/tmp/blood-live-muse-stopped').unlink()
        except Exception:
            pass
        print('muse_bridge selftest: ALL PASS')
    finally:
        try:
            if Path('/tmp/blood-live-muse-stopped').exists():
                Path('/tmp/blood-live-muse-stopped').unlink()
        except Exception:
            pass
        meta_srv.shutdown(); meta_srv.server_close()
        conn_srv.shutdown(); conn_srv.server_close()


if __name__ == '__main__':
    main()
