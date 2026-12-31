#!/usr/bin/env python3
"""panel_sources.py — enumerated, cyclable list of capturable windows.

Blood Live's stage panel shows one window at a time (whatever game_window.txt names).
This module is the single source of truth for *which* windows exist and which one
is active, so the preview's ◀/▶ arrows (and the SHARE button) can rotate through
open windows without editing files by hand.

Usage:
    python3 panel_sources.py            # print the current list + active index
    python3 panel_sources.py next      # advance one (wraps)
    python3 panel_sources.py prev      # go back one (wraps)
    python3 panel_sources.py set "Google Chrome"   # jump to first matching
    python3 panel_sources.py list      # JSON list of {app, title, wid, label}

Files written:
    game_window.txt            first line = app name (read by window_capture.py & live.blood)
    /tmp/blood-live-panel-wid.txt   exact CGWindowID (distinguishes two Chrome windows)
    /tmp/blood-live-panel-name.txt  "TikTok LIVE Studio · 1/4" label for the preview
    /tmp/blood-live-panel-cmd      command channel consumed by window_capture.py
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
GW = os.path.join(ROOT, "game_window.txt")
WID_F = "/tmp/blood-live-panel-wid.txt"
NAME_F = "/tmp/blood-live-panel-name.txt"
CMD_F = "/tmp/blood-live-panel-cmd"
LIST_F = "/tmp/blood-live-panel-list.txt"
LOG = "/tmp/blood-live-panel.log"

# Apps whose windows we never capture (system chrome / our own UI).
SKIP_OWNERS = {
    "Dock", "Window Server", "Control Center", "Spotlight", "Notification Center",
    "SystemUIServer", "Finder", "loginwindow", "screensharingd",
}
SKIP_NAME_SUBSTR = ("blood live", "studio preview", "owner tools", "blood-live")


def _quartz():
    try:
        import Quartz
        return Quartz
    except Exception:
        return None


def enumerate_windows():
    """Return list of dicts: app, title, wid, area, key."""
    Q = _quartz()
    if Q is None:
        return []
    try:
        # On-screen windows (the normal list) PLUS, for any app with no on-screen
        # window, its largest off-screen window (TikTok LIVE Studio is kept hidden
        # in the dock; its main window must stay selectable/shareable). This keeps
        # the list short instead of listing every invisible helper window.
        on_ws = Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements,
            Q.kCGNullWindowID,
        )
        all_ws = Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionAll | Q.kCGWindowListExcludeDesktopElements,
            Q.kCGNullWindowID,
        )
    except Exception:
        return []
    on_ids = set()
    for w in on_ws:
        try:
            on_ids.add(int(w.get("kCGWindowNumber", 0)))
        except Exception:
            pass
    on_owners = {str(w.get("kCGWindowOwnerName", "")).strip() for w in on_ws if int(w.get("kCGWindowNumber", 0)) in on_ids and int(w.get("kCGWindowLayer", 0)) == 0}
    off_best = {}
    for w in all_ws:
        try:
            wid = int(w.get("kCGWindowNumber", 0))
        except Exception:
            continue
        if wid in on_ids or wid <= 0:
            continue
        owner = str(w.get("kCGWindowOwnerName", "")).strip()
        if not owner or owner in SKIP_OWNERS or owner in on_owners:
            continue
        if int(w.get("kCGWindowLayer", 0)) != 0:
            continue
        b = w.get("kCGWindowBounds") or {}
        ww, hh = int(b.get("Width", 0)), int(b.get("Height", 0))
        if ww < 600 or hh < 400:
            continue
        area = ww * hh
        if owner not in off_best or area > off_best[owner][0]:
            off_best[owner] = (area, wid)
    keep_off = {v[1] for v in off_best.values()}
    ws = [w for w in all_ws if int(w.get("kCGWindowNumber", 0)) in on_ids or int(w.get("kCGWindowNumber", 0)) in keep_off]
    out = []
    for w in ws:
        if int(w.get("kCGWindowLayer", 0)) != 0:
            continue
        owner = str(w.get("kCGWindowOwnerName", "")).strip()
        if not owner or owner in SKIP_OWNERS:
            continue
        title = str(w.get("kCGWindowName", "")).strip()
        if any(s in (owner + " " + title).lower() for s in SKIP_NAME_SUBSTR):
            continue
        b = w.get("kCGWindowBounds") or {}
        ww = int(b.get("Width", 0))
        hh = int(b.get("Height", 0))
        if ww < 320 or hh < 200:
            continue
        wid = int(w.get("kCGWindowNumber", 0))
        if wid <= 0:
            continue
        label = owner if not title else f"{owner} — {title}"
        out.append({"app": owner, "title": title, "wid": wid, "area": ww * hh,
                    "label": label, "key": f"{owner}\x00{title}"})
    # Dedup by window id, then sort: TikTok LIVE Studio first, then Chrome/Safari,
    # then everything else by area desc.
    seen = set()
    uniq = []
    for e in out:
        if e["wid"] in seen:
            continue
        seen.add(e["wid"])
        uniq.append(e)

    def rank(e):
        app = e["app"].lower()
        if "tiktok live studio" in app:
            return (0, -e["area"])
        if "chrome" in app or "safari" in app or "firefox" in app or "arc" in app:
            return (1, -e["area"])
        return (2, -e["area"])

    uniq.sort(key=rank)
    return uniq


def _read_active():
    try:
        with open(GW) as f:
            app = f.readline().strip()
    except Exception:
        app = ""
    try:
        with open(WID_F) as f:
            wid = int(f.read().strip())
    except Exception:
        wid = 0
    return app, wid


def _write_active(entry):
    # atomic writes
    tmp = GW + ".tmp"
    with open(tmp, "w") as f:
        f.write(entry["app"] + "\n")
    os.replace(tmp, GW)
    with open(WID_F + ".tmp", "w") as f:
        f.write(str(entry["wid"]) + "\n")
    os.replace(WID_F + ".tmp", WID_F)
    label = f"{entry['label']}  ·  {entry['idx']}/{entry['total']}"
    with open(NAME_F + ".tmp", "w") as f:
        f.write(label + "\n")
    os.replace(NAME_F + ".tmp", NAME_F)
    try:
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} [panel] source -> {entry['label']} ({entry['idx']}/{entry['total']})\n")
    except Exception:
        pass


def current_index(entries):
    app, wid = _read_active()
    for i, e in enumerate(entries):
        if wid and e["wid"] == wid:
            return i
        if not wid and e["app"] == app:
            return i
    # fallback: match by app name
    for i, e in enumerate(entries):
        if e["app"] == app:
            return i
    return 0


def write_list():
    """Write the board's source list: line 1 = active index (0-based), then one label per window."""
    try:
        entries = enumerate_windows()
        cur = current_index(entries) if entries else 0
        lines = [str(cur)]
        for e in entries:
            lab = " ".join(e["label"].split())
            lines.append(lab[:48])
        tmp = LIST_F + ".tmp"
        with open(tmp, "w") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(tmp, LIST_F)
    except Exception:
        pass


def select(i):
    entries = enumerate_windows()
    if not entries:
        return None
    i = i % len(entries)
    for idx, e in enumerate(entries):
        e["idx"] = idx + 1
        e["total"] = len(entries)
    _write_active(entries[i])
    write_list()
    return entries[i]


def next_source():
    entries = enumerate_windows()
    if not entries:
        return None
    i = current_index(entries)
    return select((i + 1) % len(entries))


def prev_source():
    entries = enumerate_windows()
    if not entries:
        return None
    i = current_index(entries)
    return select((i - 1) % len(entries))


def set_source(name):
    entries = enumerate_windows()
    if not entries:
        return None
    low = name.lower()
    for i, e in enumerate(entries):
        if low in e["app"].lower() or low in e["label"].lower():
            for idx, x in enumerate(entries):
                x["idx"] = idx + 1
                x["total"] = len(entries)
            _write_active(entries[i])
            write_list()
            return entries[i]
    return None


def setidx(i):
    entries = enumerate_windows()
    if not entries:
        return None
    return select(i)


def cmd_loop():
    """Consume /tmp/blood-live-panel-cmd (next|prev|set NAME) and apply."""
    last_mtime = None
    while True:
        try:
            if os.path.exists(CMD_F):
                mt = os.stat(CMD_F).st_mtime_ns
                if mt != last_mtime:
                    last_mtime = mt
                    raw = open(CMD_F).read().strip()
                    if raw == "next":
                        next_source()
                    elif raw == "prev":
                        prev_source()
                    elif raw.startswith("set "):
                        set_source(raw[4:].strip())
                    elif raw.startswith("setidx "):
                        try:
                            setidx(int(raw[7:].strip()))
                        except Exception:
                            pass
                    try:
                        os.remove(CMD_F)
                    except Exception:
                        pass
        except Exception as e:
            try:
                with open(LOG, "a") as f:
                    f.write(f"{time.strftime('%H:%M:%S')} [panel] cmd error {e}\n")
            except Exception:
                pass
        time.sleep(0.25)


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("show", "list"):
        entries = enumerate_windows()
        for idx, e in enumerate(entries):
            e["idx"] = idx + 1
            e["total"] = len(entries)
        cur = current_index(entries) if entries else 0
        print(json.dumps({"active": cur, "entries": entries}, indent=2))
        return
    cmd = sys.argv[1].lower()
    if cmd == "next":
        e = next_source(); print(json.dumps(e) if e else "none")
    elif cmd == "prev":
        e = prev_source(); print(json.dumps(e) if e else "none")
    elif cmd == "set":
        name = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else ""
        e = set_source(name); print(json.dumps(e) if e else "none")
    elif cmd == "setidx":
        try:
            e = setidx(int(sys.argv[2])) if len(sys.argv) > 2 else None
        except Exception:
            e = None
        print(json.dumps(e) if e else "none")
    elif cmd == "listfile":
        write_list(); print("ok")
    elif cmd == "watch":
        cmd_loop()
    elif cmd == "init":
        # ensure files exist; pick TikTok LIVE Studio if present
        entries = enumerate_windows()
        if entries:
            i = 0
            for idx, e in enumerate(entries):
                if "tiktok live studio" in e["app"].lower():
                    i = idx; break
            else:
                for idx, e in enumerate(entries):
                    if "chrome" in e["app"].lower():
                        i = idx; break
            for idx, e in enumerate(entries):
                e["idx"] = idx + 1
                e["total"] = len(entries)
            _write_active(entries[i])
        write_list()
        print("init done")
    else:
        print("usage: panel_sources.py [show|list|next|prev|set NAME|watch|init]", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
