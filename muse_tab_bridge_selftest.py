#!/usr/bin/env python3
"""Offline self-test for muse_tab_bridge.py (mock connector HTTP server, fake tab reader)."""
import json
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import muse_tab_bridge as MTB  # noqa: E402

REQS = []
FAIL_NEXT = {'drop': False, 'admin': False}


class MockConnector(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n).decode() or '{}')
        path = self.path.rstrip('/')
        REQS.append({'path': path, 'body': body, 'auth': self.headers.get('Authorization', '')})
        fail = (path.endswith('/api/muse/drop') and FAIL_NEXT['drop']) or (path.endswith('/api/admin') and FAIL_NEXT['admin'])
        if fail:
            out = json.dumps({'ok': False, 'error': 'boom'}).encode()
            self.send_response(500)
        else:
            out = json.dumps({'ok': True}).encode()
            self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def main():
    srv = ThreadingHTTPServer(('127.0.0.1', 0), MockConnector)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_address[1]}'
    tmp = Path(tempfile.mkdtemp(prefix='muse_tab_test_'))
    keyf = tmp / 'key'
    keyf.write_text('k-test')
    state = tmp / 'state.json'
    log = tmp / 'log.txt'
    cur = {'data': {'found': True, 'text': 'old reply', 'streaming': False, 'count': 3}}

    def reader():
        return dict(cur['data'])

    try:
        REQS.clear()
        b = MTB.MuseTabBridge({
            'mode': 'drop', 'match': 'muse.ai', 'poll': '0.1', 'max_chars': '400',
            'api': base, 'key_file': str(keyf), 'state': str(state), 'log': str(log),
        }, reader=reader)
        # 1. baseline: latest Muse text syncs into the drop file (context only, never spoken)
        r = b.poll_once()
        assert r[0] == 'baseline', r
        assert len(REQS) == 1, REQS
        assert REQS[-1]['path'] == '/api/muse/drop'
        assert REQS[-1]['body']['text'] == 'old reply'
        # 2. same text: no request
        r = b.poll_once()
        assert r[0] == 'same', r
        assert len(REQS) == 1
        REQS.clear()
        # 3. new text while streaming: wait
        cur['data'] = {'found': True, 'text': 'new reply from muse', 'streaming': True}
        assert b.poll_once()[0] == 'waiting'
        assert len(REQS) == 0
        # 4. new text not streaming: first poll stabilises, second sends
        cur['data'] = {'found': True, 'text': 'new reply from muse', 'streaming': False}
        assert b.poll_once()[0] == 'waiting'
        assert len(REQS) == 0
        r = b.poll_once()
        assert r[0] == 'sent', r
        assert len(REQS) == 1
        assert REQS[-1]['path'] == '/api/muse/drop'
        assert REQS[-1]['body']['text'] == 'new reply from muse'
        assert REQS[-1]['auth'] == 'Bearer k-test'
        # 5. same again: no resend
        assert b.poll_once()[0] == 'same'
        assert len(REQS) == 1

        # 6. drop failure: not marked as sent, retried next poll
        FAIL_NEXT['drop'] = True
        cur['data'] = {'found': True, 'text': 'second reply with https://example.com link', 'streaming': False}
        assert b.poll_once()[0] == 'waiting'
        assert b.poll_once()[0] == 'error'
        assert len(REQS) == 2
        FAIL_NEXT['drop'] = False
        assert b.poll_once()[0] == 'sent'
        assert len(REQS) == 3
        assert b.last_sig == MTB.signature('second reply with https://example.com link\n')

        # 7. say mode: MUSE speaks the cleaned, truncated text
        REQS.clear()
        b2 = MTB.MuseTabBridge({
            'mode': 'say', 'match': 'muse.ai', 'poll': '0.1', 'max_chars': '30',
            'api': base, 'key_file': str(keyf), 'state': str(tmp / 'state2.json'), 'log': str(log),
        }, reader=lambda: {'found': True, 'text': 'x', 'streaming': False})
        b2.poll_once()  # baseline
        long_text = 'Hello Ioan, this is a very long reply with **markdown** and https://muse.ai link that must be shortened for the voice.'
        b2.reader = lambda: {'found': True, 'text': long_text, 'streaming': False}
        assert b2.poll_once()[0] == 'waiting'
        assert b2.poll_once()[0] == 'sent'
        assert len(REQS) == 1 and REQS[0]['path'] == '/api/admin'
        sent = REQS[0]['body']
        assert sent.get('host') == 'MUSE'
        assert len(sent['text']) <= 31, sent['text']
        assert 'https://' not in sent['text'] and '**' not in sent['text']
        assert sent['text'].endswith('…')

        # 8. both mode: drop then say
        REQS.clear()
        b3 = MTB.MuseTabBridge({
            'mode': 'both', 'match': 'muse.ai', 'poll': '0.1', 'max_chars': '400',
            'api': base, 'key_file': str(keyf), 'state': str(tmp / 'state3.json'), 'log': str(log),
        }, reader=lambda: {'found': True, 'text': 'a', 'streaming': False})
        b3.poll_once()
        REQS.clear()
        b3.reader = lambda: {'found': True, 'text': 'both mode text', 'streaming': False}
        b3.poll_once()
        assert b3.poll_once()[0] == 'sent'
        assert [r['path'] for r in REQS] == ['/api/muse/drop', '/api/admin'], REQS
        assert REQS[-1]['body']['text'] == 'both mode text'

        # 9. no tab found
        b4 = MTB.MuseTabBridge({
            'mode': 'drop', 'api': base, 'key_file': str(keyf), 'state': str(tmp / 'state4.json'), 'log': str(log),
        }, reader=lambda: {'found': False})
        assert b4.poll_once()[0] == 'none'

        # 10. clean_text sanity
        assert MTB.clean_text('  **bold** `code`\nnew line  ', 400) == 'bold code new line'
        assert MTB.clean_text('word ' * 40, 30).endswith('…')

        # 10b. secret phrase extraction joins drop (secret first, latest second)
        d = MTB.build_drop('latest reply', 'The secret phrase.')
        assert d.startswith('SECRET PHRASE (exact words from Muse):\nThe secret phrase.')
        assert 'LATEST MUSE MESSAGE:\nlatest reply' in d
        d2 = MTB.build_drop('reply includes The secret phrase.', 'The secret phrase.')
        assert d2.startswith('SECRET PHRASE (exact words from Muse):\nThe secret phrase.')
        assert 'LATEST MUSE MESSAGE:\nreply includes The secret phrase.' in d2
        assert MTB.build_drop('latest only', '') == 'latest only'

        # 10c. reader secret flows into the drop POST (baseline + new reply)
        REQS.clear()
        rd = {'data': {'found': True, 'text': 'old text', 'secret': 'secret X', 'streaming': False}}
        b6 = MTB.MuseTabBridge({
            'mode': 'drop', 'api': base, 'key_file': str(keyf), 'state': str(tmp / 'state6.json'), 'log': str(log),
        }, reader=lambda: dict(rd['data']))
        assert b6.poll_once()[0] == 'baseline'
        assert 'SECRET PHRASE (exact words from Muse):\nsecret X' in REQS[-1]['body']['text']
        rd['data'] = {'found': True, 'text': 'new text', 'secret': 'secret X', 'streaming': False}
        assert b6.poll_once()[0] == 'waiting'
        assert b6.poll_once()[0] == 'sent'
        assert 'SECRET PHRASE (exact words from Muse):\nsecret X' in REQS[-1]['body']['text']
        assert 'new text' in REQS[-1]['body']['text']

        # 11. config file loader
        cfg = MTB.load_config(tmp / 'no_such_file.txt')
        assert cfg['mode'] == 'drop' and cfg['match'] == 'muse.ai'
        print('muse_tab_bridge selftest: ALL PASS')
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == '__main__':
    main()
