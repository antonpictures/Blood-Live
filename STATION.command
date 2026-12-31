#!/bin/zsh
# STATION — the one desktop icon for Blood Live.
# Click once: read programming.csv, launch the TV station (TikTok LIVE Studio + Blood Live) live.
# Click again: stop the station.
# Portable: PROJ is wherever this script lives; runtime logs live in $BLOOD_LIVE_CAP.
PROJ="$(cd "$(dirname "$0")" && pwd)"
CAP="${BLOOD_LIVE_CAP:-/tmp/blood-live-capture}"
mkdir -p "$CAP"
export BLOOD_LIVE_CAP="$CAP"
VENV="${BLOOD_LIVE_VENV:-$HOME/.local/share/blood-live/venv/bin/python}"
if [[ ! -x "$VENV" && -x "/private/var/folders/gv/83jpzrx56z7153vpzrv43vr80000gn/T/opencode/mitmvenv/bin/python" ]]; then
  VENV="/private/var/folders/gv/83jpzrx56z7153vpzrv43vr80000gn/T/opencode/mitmvenv/bin/python"
fi
PY="/usr/local/bin/python3"
STUDIO="/Applications/TikTok LIVE Studio.app/Contents/MacOS/TikTok LIVE Studio"
export PATH="$HOME/.blood/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
if [[ ! -x "$VENV" ]]; then VENV="/usr/local/bin/python3"; fi

# ---------------------------------------------------------------- STOP mode
if pgrep -f '^\./blood-live live' >/dev/null 2>&1 || pgrep -f "hijack_live.py" >/dev/null 2>&1 || pgrep -f "auto_go_live.py" >/dev/null 2>&1; then
  clear
  echo "=============================================================="
  echo "  STATION  —  STOPPING"
  echo "=============================================================="
  pkill -f "auto_go_live.py" >/dev/null 2>&1
  pkill -f "hijack_live.py" >/dev/null 2>&1
  pkill -f '^\./blood-live live' >/dev/null 2>&1
  pkill -f "ffmpeg.*bgra" >/dev/null 2>&1
  pkill -f "cat /tmp/blood-live-game.fifo" >/dev/null 2>&1
  sleep 0.8
  printf '0' > /tmp/iceman-cam-on
  printf '0' > /tmp/iceman-mic-on
  pkill -f "cam_bridge.py" >/dev/null 2>&1
  pkill -f "chat_bridge_tt.py" >/dev/null 2>&1
  pkill -f "youtube_chat_bridge.py" >/dev/null 2>&1
  pkill -f "kick_chat_bridge.py" >/dev/null 2>&1
  pkill -f "twitch_chat_bridge.py" >/dev/null 2>&1
  pkill -f "net_status_bridge.py" >/dev/null 2>&1
  pkill -f "brb_stream.py" >/dev/null 2>&1
  pkill -f "youtube_auto_live.py" >/dev/null 2>&1
  pkill -f "poe_watch.py" >/dev/null 2>&1
  pkill -f "window_capture.py" >/dev/null 2>&1
  pkill -f "bin/gametap" >/dev/null 2>&1
  pkill -f "muse_voice.py" >/dev/null 2>&1
  pkill -f "muse_caption.py" >/dev/null 2>&1
  pkill -f "gametap.*--app Muse" >/dev/null 2>&1
  pkill -f "gametap.*--stream /tmp/blood-live-game-stream.raw" >/dev/null 2>&1
  pkill -f "muse_tap.py" >/dev/null 2>&1
  pkill -f "muse_win_cap.py" >/dev/null 2>&1
  pkill -f "muse_in_feed.py" >/dev/null 2>&1
  pkill -f "video_caption.py" >/dev/null 2>&1
  pkill -f "panel_vision.py" >/dev/null 2>&1
  pkill -f "caller_bridge.py" >/dev/null 2>&1
  pkill -f "caller_caption.py" >/dev/null 2>&1
  pkill -f "watch_control.py" >/dev/null 2>&1
  pkill -f "monitor_bridge.py" >/dev/null 2>&1
  rm -f /tmp/blood-live-panel-vision.txt /tmp/blood-live-cast-speaking
  rm -f /tmp/blood-live-game-live.txt /tmp/blood-live-game-audio.on /tmp/blood-live-game-chunk.pcm
  rm -f /tmp/blood-live-muse-chunk.pcm /tmp/blood-live-muse-live.txt /tmp/blood-live-muse-caption.txt
  pkill -f "studio_chat_bridge.py" >/dev/null 2>&1
  pkill -f "studio_ui_agent.py" >/dev/null 2>&1
  pkill -f "voice_listener.py" >/dev/null 2>&1
  pkill -f "owner_voice_onboard.py" >/dev/null 2>&1
  pkill -f "owner_voice_onboard.py" >/dev/null 2>&1
  pkill -f "monitor_player.py" >/dev/null 2>&1
  pkill -f "ffplay.*blood-live-monitor" >/dev/null 2>&1
  pkill -f "monitor_bridge.py" >/dev/null 2>&1
  pkill -f "kokoro_server.mjs" >/dev/null 2>&1
  pkill -f "clone_server.mjs" >/dev/null 2>&1
  pkill -f "blood_live_connector.py" >/dev/null 2>&1
  pkill -f "muse_bridge.py" >/dev/null 2>&1
  pkill -f "muse_tab_bridge.py" >/dev/null 2>&1
  printf '0' > /tmp/iceman-monitor-on
  pkill -f "TikTok LIVE Studio" >/dev/null 2>&1
  pkill -f "MediaSDK_Server" >/dev/null 2>&1
  rm -f /tmp/iceman-camera.rgba /tmp/iceman-mic-chunk.pcm /tmp/iceman-mic-stream.raw /tmp/blood-live-monitor.fifo /tmp/blood-live-monitor-ff.fifo /tmp/blood-live-monitor-muse.fifo
  echo "STATION STOPPED — offline."
  echo "Click STATION again to launch."
  sleep 1.5
  exit 0
fi

# ---------------------------------------------------------------- LAUNCH mode
cd "$PROJ" || exit 1

# Single-launch lock: two overlapping clicks must not start two stations
# (duplicate window_capture writers scrambled the preview / duplicated bridges).
LOCK="$CAP/launch.lock"
if [[ -d "$LOCK" ]]; then
  LAGE=$(( $(date +%s) - $(stat -f %m "$LOCK" 2>/dev/null || echo 0) ))
  if [[ $LAGE -lt 90 ]]; then
    echo "STATION is already launching ($LAGE s ago) — wait a moment."
    sleep 2
    exit 0
  fi
  rmdir "$LOCK" 2>/dev/null
fi
mkdir "$LOCK" 2>/dev/null || { echo "STATION is already launching."; sleep 2; exit 0; }
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

SHOW=$("$PY" - "$PROJ/programming.csv" "$PROJ/shows" "$PROJ/schedule.txt" <<'PY'
import csv, os, sys
try:
    rows = list(csv.DictReader(open(sys.argv[1], newline='')))
except Exception:
    rows = []
shows_dir = sys.argv[2]
schedule_path = sys.argv[3]
def st(r): return (r.get('status') or '').strip().upper()
def folder(r): return (r.get('show_folder') or '').strip()
def slot(r):
    try: return int((r.get('slot') or '').strip())
    except Exception: return 10**9
rows = sorted(rows, key=slot)
def ok(f): return f and f != '-' and os.path.isdir(os.path.join(shows_dir, f))
use_existing = os.path.exists(schedule_path) and os.path.getsize(schedule_path) > 0 and os.path.getmtime(schedule_path) > os.path.getmtime(sys.argv[1])
active = []
if use_existing:
    for line in open(schedule_path):
        f = line.strip()
        if f and not f.startswith('#') and ok(f):
            active.append(f)
else:
    live = [folder(r) for r in rows if ok(folder(r)) and ('ON AIR' in st(r) or st(r) == 'LIVE')]
    if not live:
        live = [folder(r) for r in rows if ok(folder(r)) and 'NEXT' in st(r)][:1]
    if not live:
        live = [folder(r) for r in rows if ok(folder(r)) and 'OFF' not in st(r) and 'TBD' not in st(r)][:1]
    # de-dupe while preserving slot order
    seen = set()
    for f in live:
        if f not in seen:
            seen.add(f); active.append(f)
    if active:
        open(schedule_path, 'w').write('\n'.join(active) + '\n')
print(' '.join(active))
PY
)
SHOW_LIST="$SHOW"
SHOW="${SHOW%% *}"
if [[ -z "$SHOW" || ! -d "$PROJ/shows/$SHOW" ]]; then
  clear
  echo "STATION: no valid ON AIR show in programming.csv (got '$SHOW')."
  echo "Fix the LIVE/ON AIR row's show_folder and click STATION again."
  sleep 4
  exit 1
fi

clear
echo "=============================================================="
echo "  STATION  —  LAUNCHING"
echo "  Presentations: $SHOW_LIST"
echo "=============================================================="

# build if binary stale
NEED_BUILD=0
[[ -x "$PROJ/blood-live" ]] || NEED_BUILD=1
if [[ $NEED_BUILD -eq 0 ]] && [[ -n "$(find "$PROJ" -maxdepth 1 -name '*.blood' -newer "$PROJ/blood-live" -print -quit 2>/dev/null)" ]]; then
  NEED_BUILD=1
fi
if [[ $NEED_BUILD -eq 1 ]]; then
  echo "› Building blood-live…"
  ( cd "$PROJ" && blood build blood_live.main -o blood-live ) || { echo "  BUILD FAILED"; sleep 5; exit 1; }
fi

./blood-live use "$SHOW" >/dev/null || { echo "› use $SHOW failed"; sleep 4; exit 1; }
echo "› Caching voice clips for scheduled shows…"
./blood-live prep > /tmp/station_prep.log 2>&1
tail -6 /tmp/station_prep.log
# Prepare the show music playlist (music.txt -> music_clips/*.wav + playlist.txt)
/usr/local/bin/python3 "$PROJ/music_prep.py" >> "$CAP/music_prep.log" 2>&1
# Prepare the Winamp MP3 player playlist (winamp.txt -> winamp_clips/*.wav + playlist.txt)
/usr/local/bin/python3 "$PROJ/winamp_prep.py" >> "$CAP/winamp_prep.log" 2>&1

# clean slate: no old watcher / Studio holding the camera, no BRB standby publisher
pkill -f "brb_stream.py" >/dev/null 2>&1
pkill -f "hijack_live.py" >/dev/null 2>&1
pkill -f "auto_go_live.py" >/dev/null 2>&1
pkill -f "TikTok LIVE Studio" >/dev/null 2>&1
pkill -f "MediaSDK_Server" >/dev/null 2>&1
rm -f "$CAP/hijack_spawned.flag"
: > /tmp/blood-live-chat.txt
: > /tmp/blood-live-events.txt
rm -f /tmp/blood-live-muse-ask.txt
printf '1' > /tmp/iceman-mic-on
printf '1' > /tmp/iceman-cam-on
printf '1' > /tmp/iceman-monitor-on
sleep 1.2

# camera/mic bridge first: reserve the MacBook camera BEFORE Studio opens, so Studio
# cannot lock it. The CAM switch only decides whether Blood Live shows the picture.
pkill -f "cam_bridge.py" >/dev/null 2>&1
sleep 0.2
nohup /usr/local/bin/python3 -u "$PROJ/cam_bridge.py" >> "$CAP/cam_bridge.log" 2>&1 &
for i in {1..30}; do
  [[ -s /tmp/iceman-camera.rgba ]] && break
  sleep 0.25
done
if [[ -s /tmp/iceman-camera.rgba ]]; then
  echo "› Camera reserved for the live show."
else
  echo "› Warning: camera not captured yet (CAM switch may show gradient)."
fi
# Owner voice -> text -> admin commands / conversation with ICEMAN (local mic only).
pkill -f "voice_listener.py" >/dev/null 2>&1
sleep 0.2
nohup /usr/local/bin/python3 -u "$PROJ/voice_listener.py" >> "$CAP/voice_listener.log" 2>&1 &
echo "› Voice listener started (your mic only)."
# First-install owner voice bootstrap: if Dario has no clone profile yet, clone the
# owner's own voice automatically and give it to DARIO (shows/anton-suits/clone_voice.txt).
if [[ ! -s "$PROJ/shows/anton-suits/clone_voice.txt" ]]; then
  pkill -f "owner_voice_onboard.py" >/dev/null 2>&1
  nohup /usr/local/bin/python3 -u "$PROJ/owner_voice_onboard.py" >> "$CAP/owner_voice.log" 2>&1 &
  echo "› First-time owner voice clone started — speak a few words; Dario will sound like you."
fi
if pgrep -f "chat_bridge_tt.py" >/dev/null 2>&1; then
  echo "› Chat bridge already running."
else
  nohup "$VENV" -u "$PROJ/chat_bridge_tt.py" >> "$CAP/chat_bridge_tt.log" 2>&1 &
  sleep 0.5
fi

# Cross-network viewers: YouTube (key-free pop-out chat or Data API with YOUTUBE_API_KEY),
# Kick (Centrifugo realtime feed) and Twitch (anonymous IRC). Every bridge tags its events
# so the cast greets viewers with the network they joined from.
pkill -f "youtube_chat_bridge.py" >/dev/null 2>&1
pkill -f "kick_chat_bridge.py" >/dev/null 2>&1
pkill -f "twitch_chat_bridge.py" >/dev/null 2>&1
sleep 0.2
nohup "$PY" -u "$PROJ/youtube_chat_bridge.py" >> "$CAP/youtube_chat.log" 2>&1 &
nohup "$PY" -u "$PROJ/kick_chat_bridge.py" >> "$CAP/kick_chat.log" 2>&1 &
nohup "$PY" -u "$PROJ/twitch_chat_bridge.py" >> "$CAP/twitch_chat.log" 2>&1 &
echo "› Network chat bridges started (YouTube, Kick, Twitch)."

# Verified LIVE status: only platforms that confirm live light their badge / show a link.
pkill -f "net_status_bridge.py" >/dev/null 2>&1
sleep 0.2
nohup "$PY" -u "$PROJ/net_status_bridge.py" >> "$CAP/net_status.log" 2>&1 &
echo "› Network LIVE status monitor started (badges light only when confirmed)."

# Host's own chat lines from TikTok LIVE Studio (TikTokLive skips host comments).
pkill -f "studio_chat_bridge.py" >/dev/null 2>&1
sleep 0.2
nohup /usr/local/bin/python3 -u "$PROJ/studio_chat_bridge.py" >> "$CAP/studio_chat_bridge.log" 2>&1 &
echo "› Studio host chat bridge started."

# Local monitor (program minus mic) -> default output (headphones): hear ICEMAN with no stream delay.
# Blood Live writes two separate FIFOs: ff.fifo -> ffplay (headphones), muse.fifo -> muse_in_feed.py.
pkill -f "monitor_player.py" >/dev/null 2>&1
pkill -f "monitor_bridge.py" >/dev/null 2>&1
pkill -f "ffplay.*blood-live-monitor" >/dev/null 2>&1
rm -f /tmp/blood-live-monitor.fifo /tmp/blood-live-monitor-ff.fifo /tmp/blood-live-monitor-muse.fifo
sleep 0.2
nohup /usr/local/bin/python3 -u "$PROJ/monitor_player.py" >> "$CAP/monitor.log" 2>&1 &
echo "› Local monitor started (ICEMAN plays in your headphones)."

# Kokoro TTS server for ICEMAN's British voice (fast, natural; falls back to say).
pkill -f "kokoro_server.mjs" >/dev/null 2>&1
sleep 0.2
nohup /opt/homebrew/bin/node "$PROJ/kokoro_server.mjs" >> "$CAP/kokoro_server.log" 2>&1 &
echo "› Kokoro voice server starting."

# Standalone clone-voice server (Blood Live owns its voice engine now).
pkill -f "clone_server.mjs" >/dev/null 2>&1
sleep 0.2
nohup /opt/homebrew/bin/node "$PROJ/voice/clone_server.mjs" >> "$CAP/clone_server.log" 2>&1 &
echo "› Clone voice server starting (127.0.0.1:8877)."
for i in {1..40}; do
  curl -s --max-time 1 http://127.0.0.1:8877/health 2>/dev/null | grep -q "ok" && break
  sleep 0.5
done
if curl -s --max-time 1 http://127.0.0.1:8877/health 2>/dev/null | grep -q "ok"; then
  echo "› Clone voice server ready."
else
  echo "› Warning: clone voice server not ready; clone hosts will fall back to Kokoro."
fi

# Station page + Muse connector on 127.0.0.1:8787 (public page, REST API, MCP).
pkill -f "blood_live_connector.py" >/dev/null 2>&1
sleep 0.2
nohup /usr/local/bin/python3 -u "$PROJ/connector/blood_live_connector.py" --host 127.0.0.1 --port 8787 >> "$CAP/connector.log" 2>&1 &
echo "› Station page + Muse connector on http://127.0.0.1:8787/"

# Real Muse guest bridge: polls transcript, calls Meta Model API, speaks as MUSE.
pkill -f "muse_bridge.py" >/dev/null 2>&1
sleep 0.2
nohup /usr/local/bin/python3 -u "$PROJ/muse_bridge.py" >> "$CAP/muse_bridge.log" 2>&1 &
echo "› Muse bridge starting (real Meta Muse; key at ~/.config/blood-live/meta_api_key)."

sleep 0.2

# Muse tab bridge: latest reply from muse.ai in Chrome -> muse_drop.txt (automatic transfer).
pkill -f "muse_tab_bridge.py" >/dev/null 2>&1
sleep 0.2
nohup /usr/local/bin/python3 -u "$PROJ/muse_tab_bridge.py" >> "$CAP/muse_tab_bridge.log" 2>&1 &
echo "› Muse tab bridge starting (muse.ai Chrome tab -> Blood Live drop, no clicks)."

# open TikTok LIVE Studio with debug ports.
# Always start from a clean Studio: a leftover hidden Studio from a failed launch
# holds the single-instance profile lock, and a second instance opens a BLANK
# main window (no Go LIVE button, so auto_go_live waits forever).
if pgrep -f "TikTok LIVE Studio.app/Contents/MacOS/TikTok LIVE Studio" >/dev/null 2>&1; then
  echo "› Closing leftover TikTok LIVE Studio…"
  pkill -f "TikTok LIVE Studio" >/dev/null 2>&1
  for i in {1..24}; do
    pgrep -f "TikTok LIVE Studio.app/Contents/MacOS/TikTok LIVE Studio" >/dev/null 2>&1 || break
    sleep 0.5
  done
  sleep 1
fi
echo "› Opening TikTok LIVE Studio…"
nohup "$STUDIO" --inspect=9229 --remote-debugging-port=9222 >> "$CAP/studio.out" 2>&1 &
for i in {1..60}; do
  curl -s --max-time 1 http://127.0.0.1:9222/json/list 2>/dev/null | grep -q "main/index.html" && break
  sleep 1
done
if ! curl -s --max-time 1 http://127.0.0.1:9222/json/list 2>/dev/null | grep -q "main/index.html"; then
  echo "Studio did not open. Try clicking STATION again."
  sleep 4
  exit 1
fi

# Wait until the Studio main window has actually RENDERED its UI (lobby/home text),
# not just opened its DevTools target: attaching the inspector/automation while the
# React app is still hydrating leaves the window permanently blank with no Go LIVE
# button, and the launch then hangs at "Starting broadcast…".
STUDIO_READY=0
for i in {1..90}; do
  if "$PY" "$PROJ/studio_ready.py" >/dev/null 2>&1; then
    STUDIO_READY=1
    break
  fi
  sleep 1
done
if [[ $STUDIO_READY -eq 1 ]]; then
  echo "› Studio UI ready."
  # Let the lobby finish loading its camera/source widgets before clicking Go LIVE:
  # clicking during the first paint can leave the Go-LIVE setup view blank.
  sleep 6
else
  echo "› Warning: Studio UI still blank — continuing anyway."
fi

# Studio UI agent: dismisses "You're on LIVE now", What's new and promo cards.
# Escape / close X only — it never presses Continue LIVE, End LIVE or Go Live.
pkill -f "studio_ui_agent.py" >/dev/null 2>&1
nohup "$PY" -u "$PROJ/studio_ui_agent.py" >> "$CAP/studio_ui_agent.log" 2>&1 &
echo "› Studio UI agent started (clears popups, never touches the LIVE buttons)."

# arm StartStream watcher
ARMED=0
for i in {1..30}; do
  pkill -f "hijack_live.py" >/dev/null 2>&1
  sleep 0.2
  nohup "$PY" -u "$PROJ/hijack_live.py" > "$CAP/hijack_live.out" 2>&1 &
  sleep 1.2
  if grep -q "STATUS breakpoint set" "$CAP/hijack_live.out" 2>/dev/null; then
    ARMED=1
    break
  fi
  sleep 0.6
done
if [[ $ARMED -eq 0 ]]; then
  echo "Could not arm the stream watcher."
  tail -3 "$CAP/hijack_live.out" 2>/dev/null
  sleep 4
  exit 1
fi

echo "› Starting broadcast…"
"$PY" "$PROJ/auto_go_live.py"
for i in {1..40}; do
  pgrep -f '^\./blood-live live' >/dev/null 2>&1 && break
  sleep 0.5
done
if ! pgrep -f '^\./blood-live live' >/dev/null 2>&1; then
  echo "Blood Live did not start. Click STATION to clean up, then try again."
  sleep 4
  exit 1
fi

# Studio is hidden only AFTER the broadcast is up: hiding it while it is still
# loading makes Electron throttle the main window and it renders blank forever
# (no Go LIVE button, so the launch waits at "Starting broadcast…").
for i in {1..10}; do
  if osascript -e 'tell application "System Events" to set visible of process "TikTok LIVE Studio" to false' 2>/dev/null; then break; fi
  sleep 0.5
done
echo "› Studio running hidden (not on screen)."

# YouTube auto-live watchdog: clicks Go live when Studio shows encoder data,
# opens the Studio tab if it was closed, never touches End LIVE/Continue LIVE.
pkill -f "youtube_auto_live.py" >/dev/null 2>&1
sleep 0.2
nohup "$PY" -u "$PROJ/youtube_auto_live.py" >> "$CAP/youtube_auto_live.log" 2>&1 &
echo "› YouTube auto-live watchdog started."

# Path of Exile 2 knowledge feed: the game's own client log -> stage pill + host context.
pkill -f "poe_watch.py" >/dev/null 2>&1
sleep 0.2
nohup "$PY" -u "$PROJ/poe_watch.py" >> /tmp/blood-live-poe.log 2>&1 &
echo "› PoE2 watcher started (Client.txt -> /tmp/blood-live-game.txt)."

# Panel source list (◀/▶ cycling): enumerate open windows, pick TikTok LIVE Studio
# (or Chrome) as the default, write game_window.txt + wid + name files.
"$PY" -u "$PROJ/panel_sources.py" init >/dev/null 2>&1 || true

# Window capture: whatever game_window.txt names goes into the 16:9 stage panel.
if [ -s "$PROJ/game_window.txt" ]; then
  if [ ! -x "$PROJ/bin/screencap" ] && [ -f "$PROJ/screencap.swift" ]; then
    echo "› Building the ScreenCaptureKit helper (first run)…"
    mkdir -p "$PROJ/bin"
    swiftc -O "$PROJ/screencap.swift" -o "$PROJ/bin/screencap" \
      -framework ScreenCaptureKit -framework CoreMedia -framework CoreVideo \
      -framework Accelerate -framework AppKit -framework Foundation >/tmp/blood-live-screencap-build.log 2>&1
  fi
  pkill -f "window_capture.py" >/dev/null 2>&1
  sleep 0.2
  nohup "$PY" -u "$PROJ/window_capture.py" --app-file "$PROJ/game_window.txt" >> /tmp/blood-live-wincap.log 2>&1 &
  echo "› Window capture started: $(head -1 "$PROJ/game_window.txt")."
  # Game audio: tap the game process only (no BlackHole, no device switching).
  # Mixed into the stream, kept out of the local monitor so George hears the game
  # straight from the game.
  pkill -f "bin/gametap" >/dev/null 2>&1
  sleep 0.2
  : > /tmp/blood-live-game-stream.raw
  nohup "$PROJ/bin/gametap" --app "$(head -1 "$PROJ/game_window.txt")" --stream /tmp/blood-live-game-stream.raw >> /tmp/blood-live-gametap.log 2>&1 &
  printf '1' > /tmp/blood-live-game-audio.on
  pkill -f "video_caption.py" >/dev/null 2>&1
  pkill -f "panel_vision.py" >/dev/null 2>&1
  pkill -f "caller_bridge.py" >/dev/null 2>&1
  pkill -f "caller_caption.py" >/dev/null 2>&1
  pkill -f "watch_control.py" >/dev/null 2>&1
  rm -f /tmp/blood-live-panel-vision.txt /tmp/blood-live-cast-speaking
  nohup /usr/local/bin/python3 -u "$PROJ/video_caption.py" >> /tmp/blood-live-video-caption.log 2>&1 &
  nohup /usr/local/bin/python3 -u "$PROJ/panel_vision.py" >> /tmp/blood-live-panel-vision.log 2>&1 &
  nohup /usr/local/bin/python3 -u "$PROJ/watch_control.py" >> /tmp/blood-live-watch-control.log 2>&1 &
  nohup /usr/local/bin/python3 -u "$PROJ/caller_bridge.py" >> /tmp/blood-live-caller-tap.log 2>&1 &
  nohup /usr/local/bin/python3 -u "$PROJ/caller_caption.py" >> /tmp/blood-live-caller-caption.log 2>&1 &
  echo "› Game/YouTube audio tap + video captions + watch pause + caller bridge started."
else
  echo "› Window capture off (game_window.txt is empty)."
fi

# Muse channel: the real Muse on Ioan's phone as her own voice track.
# muse_voice.py captures the input device named in muse_voice.txt (auto picks the
# iPhone mic / BlackHole / external mic, never George's MacBook mic unless chosen);
# muse_caption.py captions her speech with the local whisper model.
pkill -f "muse_voice.py" >/dev/null 2>&1
pkill -f "muse_caption.py" >/dev/null 2>&1
sleep 0.2
# Real Muse: the Muse desktop app (Muse.app) is tapped by process (CoreAudio
# process tap) straight into the Muse channel — no iPhone mic, no device switch.
pkill -f "muse_tap.py" >/dev/null 2>&1
pkill -f "gametap.*--app Muse" >/dev/null 2>&1
nohup "$PY" -u "$PROJ/muse_tap.py" >> /tmp/blood-live-muse-voice.log 2>&1 &
nohup "$PY" -u "$PROJ/muse_caption.py" >> /tmp/blood-live-muse-caption.log 2>&1 &
pkill -f "muse_win_cap.py" >/dev/null 2>&1
nohup "$PY" -u "$PROJ/muse_win_cap.py" >> /tmp/blood-live-muse-win.log 2>&1 &
# Blood's program audio INTO the Muse call: dedicated monitor-muse FIFO -> BlackHole 2ch
# (the Mac's default input is BlackHole 2ch, so Muse hears the show clean).
pkill -f "muse_in_feed.py" >/dev/null 2>&1
nohup "$PY" -u "$PROJ/muse_in_feed.py" >> /tmp/blood-live-muse-in.log 2>&1 &
echo "› Muse channel started (muse_tap.py: taps Muse.app audio when it is open)."

echo
echo "=============================================================="
echo "  STATION LIVE  —  $SHOW"
echo "  CAM / MIC switches are in the small STUDIO PREVIEW window."
echo "  Click the STATION icon again to STOP."
echo "=============================================================="
# stay in this window while live; exit when station is stopped
while pgrep -f '^\./blood-live live' >/dev/null 2>&1; do
  sleep 2
done
# Station is gone: make sure its encoder goes too, or it keeps the RTMP slots
# and the next broadcast fails with "tiktok slave failed" / "No data".
pkill -f "ffmpeg.*bgra" >/dev/null 2>&1
pkill -f "cat /tmp/blood-live-game.fifo" >/dev/null 2>&1
echo "STATION OFF AIR."
sleep 1.5
