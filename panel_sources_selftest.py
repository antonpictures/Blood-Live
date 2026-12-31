#!/usr/bin/env python3
"""Self-test for panel_sources module (no station needed)."""
import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel_sources as ps

# monkeypatch paths into a temp dir
TD = tempfile.mkdtemp()
ps.GW = os.path.join(TD, "game_window.txt")
ps.WID_F = os.path.join(TD, "wid.txt")
ps.NAME_F = os.path.join(TD, "name.txt")
ps.CMD_F = os.path.join(TD, "cmd.txt")
ps.LIST_F = os.path.join(TD, "list.txt")
ps.LOG = os.path.join(TD, "log.txt")

# fake entries
entries = [
    {"app": "TikTok LIVE Studio", "title": "", "wid": 100, "area": 1000, "label": "TikTok LIVE Studio", "key": "a", "idx": 0, "total": 0},
    {"app": "Google Chrome", "title": "Create | Suno", "wid": 200, "area": 900, "label": "Google Chrome — Create | Suno", "key": "b", "idx": 0, "total": 0},
    {"app": "Safari", "title": "", "wid": 300, "area": 800, "label": "Safari", "key": "c", "idx": 0, "total": 0},
]
for i, e in enumerate(entries):
    e["idx"] = i + 1
    e["total"] = len(entries)

# patch enumerate_windows
ps.enumerate_windows = lambda: [dict(e) for e in entries]

# init preference
ps._write_active(entries[0])  # tiktok
# current_index
assert ps.current_index(entries) == 0, ps.current_index(entries)

# next wraps
e = ps.next_source()
assert e["app"] == "Google Chrome", e
assert open(ps.GW).read().strip() == "Google Chrome"
assert open(ps.WID_F).read().strip() == "200"
assert "2/3" in open(ps.NAME_F).read()

# next again
e = ps.next_source()
assert e["app"] == "Safari"
# wrap
e = ps.next_source()
assert e["app"] == "TikTok LIVE Studio"
assert "1/3" in open(ps.NAME_F).read()

# prev
e = ps.prev_source()
assert e["app"] == "Safari"
e = ps.prev_source()
assert e["app"] == "Google Chrome"

# set partial
e = ps.set_source("chrome")
assert e["app"] == "Google Chrome"

# set not found
e = ps.set_source("nope")
assert e is None

# preferred wid fallback: if wid file points to missing window, current_index falls back to app name
ps._write_active(entries[0])
with open(ps.WID_F, "w") as f:
    f.write("999999")
assert ps.current_index(entries) == 0
# reset
ps._write_active(entries[0])
with open(ps.WID_F, "w") as f:
    f.write("999999")
assert ps.current_index(entries) == 0

# setidx selects by index and write_list reflects active index + labels
e = ps.setidx(1)
assert e["app"] == "Google Chrome", e
lines = open(ps.LIST_F).read().splitlines()
assert lines[0] == "1", lines
assert lines[1] == "TikTok LIVE Studio" and "Google Chrome" in lines[2], lines
ps.write_list()
assert open(ps.LIST_F).read().splitlines()[0] == "1"
# setidx wraps out-of-range safely through select
e = ps.setidx(5)
assert e is not None and e["app"] == "Safari", e  # 5 % 3 == 2

print("panel_sources selftest: PASS")
