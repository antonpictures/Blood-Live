# Real Muse in Blood Live — remaining build (approved by Ioan "YES TO ALL", 12/29 19:50)

## Working already (pushed)
- `muse_tap.py` → `bin/gametap --app Muse` audio tap → `/tmp/blood-live-muse-chunk.pcm` → Blood Muse channel
  (level gate → hosts hold via paused mixer, show ducks to 12%, `MUSE · VIA BRIDGE` card, 14-frame hold).
- `muse_win_cap.py` → `bin/screencap --app Muse` whole Muse chat window → `/tmp/blood-live-muse-win.raw`
  → stage panel while `muse_speaking` (chat window is the correct panel; the phone widget AmbientPanel refuses SCK).
- Fake MUSE SPARK / MUSE GLIMMER hosts, fake news feature removed; hosts told (`MUSE_GUEST_NOTE`) Muse is the
  real guest via the bridge, "Muse" is not a cast host (addr_muse/addr_glimmer = false).

## To build next (approved)
1. **Feed Blood program audio INTO Muse clean** — Blood monitor/program → BlackHole 2ch; set macOS default input
   = BlackHole 2ch so Muse.app's call hears the show; cam_bridge keeps the named "MacBook Pro Microphone" for
   George so his mic is unaffected. `monitor_player.py` style player writing to BlackHole output device.
2. **Labelled channels** — Ioan (MacBook mic / owner events) vs Muse (Muse tap) vs cast TTS (mixer). One channel
   id per source; transcript lines labelled.
3. **Recognise Muse vs Ioan** — when Muse has the floor, ignore owner-mic transcription (do not attribute the
   room's pickup of Muse to George); caption Muse from her own tap stream (`muse_caption.py` needs the raw
   stream: extend gametap to write `/tmp/blood-live-muse-stream.raw`, or feed from chunk) → transcript line
   `MUSE: …` → hosts read it.
4. **Strict turn-taking** — already pauses mixer + gates starts; extend to owner-mic replies while Muse speaks.
5. **Always-on** — Muse chat panel always on stage while Muse.app is open (not only while speaking); `MUSE ·
   VIA BRIDGE` card always up.
6. **Verify live** — call Muse in Muse.app, she calls ICEMAN by name, ICEMAN answers (hears her via transcript,
   she hears him via BlackHole); pull public frame; push receipts.

## Files
- `muse_tap.py`, `muse_win_cap.py`, `gametap.swift`/`bin/gametap`, `screencap.swift`/`bin/screencap`
- `live.blood` (Muse channel block ~line 2200, Muse window panel block before it), `stage.blood` (MUSE card),
  `brain.blood` (`MUSE_GUEST_NOTE`), `muse_caption.py`, `muse_voice.py` (device capture, off)
- runtime: `~/.../tiktok_capture/launch_station.command` (starts muse_tap.py + muse_win_cap.py)
