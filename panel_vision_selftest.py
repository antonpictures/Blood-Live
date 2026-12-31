#!/usr/bin/env python3
"""Self-test for panel_vision (no station, no window capture needed)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import panel_vision as pv

# summarize() with a real Mirage-shaped payload
inner = {
    "scene": {"background": "black", "style": "screenshot"},
    "text": [{"string": "Lets Go LIVE! · Chat & Interview"}, {"string": "LIVE Center"},
             {"string": "A"}, {"string": "LIVE Center"}],
}
outer = {"ok": True, "text": json.dumps(inner), "quality": "very dark, little detail"}
line = pv.summarize(outer)
assert "Lets Go LIVE!" in line and "LIVE Center" in line, line
assert "Scene:" in line and "Picture: very dark, little detail" in line, line
assert len(line) <= pv.MAX_LINE, len(line)
assert line.count("LIVE Center") == 1, line  # deduped
assert " A" not in line.split("|")[0].split(":")[-1].strip(), line  # single chars dropped

# long text is capped
long_inner = {"scene": {"setting": "studio"}, "text": [{"string": "X" * 500}]}
line2 = pv.summarize({"ok": True, "text": json.dumps(long_inner), "quality": "normal brightness"})
assert len(line2) <= pv.MAX_LINE and line2.count("X") < 200, (len(line2), line2)

# non-JSON raw text falls back gracefully
line3 = pv.summarize({"ok": True, "text": "raw reading here", "quality": ""})
assert "raw reading here" in line3, line3

# disabled flag
TD = tempfile.mkdtemp()
pv.DISABLE = os.path.join(TD, "panel_vision.txt")
assert pv.disabled() is False
open(pv.DISABLE, "w").write("off\n")
assert pv.disabled() is True

# mirage_env finds both the blood-live config copy and the cache
env = pv.mirage_env()
assert "ALICE_MIRAGE_WEIGHTS" in env and os.path.exists(env["ALICE_MIRAGE_WEIGHTS"]), env.get("ALICE_MIRAGE_WEIGHTS")
assert os.path.exists(pv.BIN), pv.BIN

print("panel_vision selftest: PASS")
