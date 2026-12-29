#!/usr/bin/env python3
"""Self-test for the Blood Live connector (starts a temp server on an ephemeral port)."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blood_live_connector as C  # noqa: E402


def call(url, method='GET', body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    if data is not None:
        req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def main():
    tmp = tempfile.NamedTemporaryFile('w+', delete=False)
    tmp.close()
    C.EVENTS = Path(tmp.name)
    C.MUSE_DROP_PATH = Path(tmp.name + '.drop')
    key = 'test-key-123'
    srv = C.make_server('127.0.0.1', 0, key)
    port = srv.server_address[1]
    base = f'http://127.0.0.1:{port}'
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        code, body = call(base + '/health')
        assert code == 200 and json.loads(body)['ok'] is True, (code, body)
        code, body = call(base + '/page')
        assert code == 200 and 'GEORGE ANTON LIVE' in body and 'MUSE' in body and 'SUSAN' in body
        code, body = call(base + '/openapi.json')
        spec = json.loads(body)
        assert code == 200 and spec['openapi'] == '3.0.3' and '/api/send' in spec['paths']
        code, body = call(base + '/api/public/station')
        pub = json.loads(body)
        assert code == 200 and any(c['name'] == 'MUSE SPARK' for c in pub['cast']) and any(c['name'] == 'MUSE GLIMMER' for c in pub['cast'])
        assert any(s['name'] == 'muse' for s in pub['shows'])
        # auth gate
        code, _ = call(base + '/api/status')
        assert code == 401, code
        auth = {'Authorization': f'Bearer {key}'}
        code, body = call(base + '/api/status', headers=auth)
        st = json.loads(body)
        assert code == 200 and st['ok'] is True and 'flags' in st
        code, body = call(base + '/api/transcript?limit=5', headers=auth)
        assert code == 200 and json.loads(body)['ok'] is True
        code, body = call(base + '/api/catalog', headers=auth)
        cat = json.loads(body)
        assert code == 200 and cat['items'] and 'ANTON SUITS' in cat['raw']
        code, body = call(base + '/api/schedule', headers=auth)
        sch = json.loads(body)
        assert code == 200 and sch['programming']
        code, body = call(base + '/api/shows', headers=auth)
        shows = json.loads(body)['shows']
        hosts = {s['name']: s['host'] for s in shows}
        assert hosts.get('anton-suits') == 'DARIO' and hosts.get('dell-datacenter-evasion') == 'BENJI'
        assert hosts.get('susan') == 'SUSAN' and hosts.get('muse') == 'MUSE SPARK' and hosts.get('muse-glimmer') == 'MUSE GLIMMER'
        # X-API-Key header accepted
        code, _ = call(base + '/api/status', headers={'X-API-Key': key})
        assert code == 200
        # MCP initialize + tools/list + tools/call
        code, body = call(base + '/mcp', 'POST', {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize'}, auth)
        assert code == 200 and json.loads(body)['result']['serverInfo']['name'] == 'blood-live'
        code, body = call(base + '/mcp', 'POST', {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}, auth)
        names = [x['name'] for x in json.loads(body)['result']['tools']]
        assert 'get_station_status' in names and 'send_to_show' in names, names
        code, body = call(base + '/mcp', 'POST', {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'get_catalog', 'arguments': {}}}, auth)
        res = json.loads(body)['result']
        assert not res['isError'] and 'ANTON SUITS' in res['content'][0]['text']
        code, body = call(base + '/mcp', 'POST', {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'send_to_show', 'arguments': {'text': 'Hey Muse, say hello to the chat!'}}}, auth)
        assert code == 200 and not json.loads(body)['result']['isError']
        # verify event line
        line = Path(tmp.name).read_text().strip()
        assert line.endswith('|adminvoice|igeorgeanton|Hey Muse, say hello to the chat!'), line
        # REST send + admin
        code, body = call(base + '/api/send', 'POST', {'text': 'Hello from REST'}, auth)
        assert code == 200 and json.loads(body)['ok']
        code, body = call(base + '/api/admin', 'POST', {'text': 'start the game'}, auth)
        assert code == 200 and json.loads(body)['ok']
        lines = Path(tmp.name).read_text().strip().splitlines()
        assert lines[-2].endswith('|adminvoice|igeorgeanton|Hello from REST')
        assert lines[-1].endswith('|comment|igeorgeanton|start the game')
        # MUSE guest line: host=MUSE -> musesay event (spoken verbatim as MUSE)
        code, body = call(base + '/api/admin', 'POST', {'text': 'Hi, real Muse here!', 'host': 'MUSE'}, auth)
        assert code == 200 and json.loads(body)['mode'] == 'musesay'
        lines = Path(tmp.name).read_text().strip().splitlines()
        assert lines[-1].endswith('|musesay|muse|Hi, real Muse here!'), lines[-1]
        # Muse context drop (text transferred from another conversation)
        code, _ = call(base + '/api/muse/drop', 'POST', {'text': 'nope'})
        assert code == 401, code
        code, body = call(base + '/api/muse/drop', 'POST', {'text': 'Memory Transport code: ABC123'}, auth)
        assert code == 200 and json.loads(body)['ok']
        code, body = call(base + '/api/muse/drop', headers=auth)
        assert code == 200 and json.loads(body)['text'].strip() == 'Memory Transport code: ABC123'
        code, body = call(base + '/api/muse/drop', 'POST', {'text': 'second line', 'append': True}, auth)
        assert code == 200
        code, body = call(base + '/api/muse/drop', headers=auth)
        assert 'ABC123' in json.loads(body)['text'] and 'second line' in json.loads(body)['text']
        assert 'send_to_muse' in names
        code, body = call(base + '/mcp', 'POST', {'jsonrpc': '2.0', 'id': 6, 'method': 'tools/call', 'params': {'name': 'send_to_muse', 'arguments': {'text': 'via mcp'}}}, auth)
        assert code == 200 and not json.loads(body)['result']['isError']
        code, body = call(base + '/api/muse/drop', headers=auth)
        assert json.loads(body)['text'].strip() == 'via mcp'
        # unknown tool
        code, body = call(base + '/mcp', 'POST', {'jsonrpc': '2.0', 'id': 5, 'method': 'tools/call', 'params': {'name': 'nope'}}, auth)
        assert json.loads(body)['error']['code'] == -32602
        print('connector selftest: ALL PASS')
    finally:
        srv.shutdown()
        srv.server_close()
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


if __name__ == '__main__':
    main()
