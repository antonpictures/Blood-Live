# Blood Live

An AI-hosted live stream on TikTok: a cast of clearly labelled AI characters — **ICEMAN**
(the administrator and idle co-host), **DARIO**, and **BENJI** (the curious suit salesman
and joke writer of Anton Suits) — auto-answering viewer comments, playing Fred-style sound
drops, and running scripted product/radio bits. Video is rendered and audio mixed in
**100% Blood** and pushed to TikTok's RTMP ingest.

Separate codebase from Imperial Daily; the optional clone-voice feature calls Imperial
Daily's local voice API, and falls back to macOS `say` when it is not running.

## 100% Blood boundary

Every line of code we author is `.blood`. External tools are only *processes we call*:

| External | Role | Why it exists |
|---|---|---|
| `ffmpeg` (subprocess) | H.264 (VideoToolbox) + AAC encode, FLV/RTMP push; decode of the looping gameplay clip to raw RGBA frames (`game.blood`) | Blood has no video encoder/RTMP stack/decoder. All rendering, pacing, audio mixing and encoding backpressure stay in Blood. Swap points: `stream.blood` (`encoder_cmd`), `game.blood` (`decoder_cmd`). |
| `ollama` (localhost HTTP) | LLM (`Alice-7B-v0.1-GGUF:Q4_K_M` by default) | Blood has no inference engine. All prompt building, fencing and reply shaping are Blood (`brain.blood`). |
| macOS `say` (OS tool) | TTS → 48 kHz WAV | Stand-in voice until a Kokoro server is wired in (`speech.blood` is the seam). WAV decoding/mixing is Blood (`audio.blood`). |
| libc `mkfifo`/`unlink` | audio FIFO for ffmpeg | Declared as an `extern service Posix` in `stream.blood`; no C source is written or compiled. |

## Commands

```sh
export PATH="$HOME/.blood/bin:$PATH"

blood test                      # unit tests (brain, audio mixer, script parsing)
blood check                     # typecheck
blood lint                      # lint (warnings are deliberate fallbacks so far)

# Phase 0 gates
blood run . -- probe 30 probe.raw                 # render 30 frames, dump raw BGRA
blood run . -- stream-test 90 out.flv             # test card + tone -> ffmpeg -> FLV
blood run . -- brain-test "Hey Dario, what is Blood Live?"
blood run . -- say-test "Hey chat, this is Blood Live." say_test.wav

# Phase 1 solo host (local demo)
blood run . -- live live.flv 900 "viewer42:Hey Dario, what is Blood Live?"
# -> live.flv: 1080x1920@30 H.264 + AAC48k, real reply spoken and captioned

# To go live: pass your TikTok stream URL + key (from TikTok LIVE Studio) instead of a file
blood run . -- live "rtmps://.../<stream-key>" 1800 "viewer:comment|viewer2:another"

# Pre-render every scheduled show's pitch script to cached voice clips (after editing pitch.txt)
blood run . -- prep

# Switch the single-show fallback in active_show.txt (presentations use schedule.txt)
blood run . -- use anton-suits
```

`live` arguments: `<target> [max_frames] [script] [voice] [model]`.

## Shows and programming

The station runs in **"just us" idle mode** by default: the creator's camera is the main
picture, the AI co-host is small, nothing is sold and no scripted pitch loops. The AI
greets joiners, answers comments, reacts to likes/follows/shares/gifts, and makes neutral
host chatter when the room is quiet. Presentations (the show packs under `shows/<name>/`)
are played **only when an admin asks for one**, one pass, then the station returns to idle:

- `start the presentation with the bitcoin`
- `start the presentation selling suits`
- `start the presentation with the data center game`
- `stop the presentation`

`programming.md` / `programming.csv` list the presentation catalogue (Dell game, Anton
Suits, BTC Announcement, archived paid versions). `STATION` writes `schedule.txt` (one
show folder per line) and `prep` caches every show's voice clips. Each show pack has its
own host, voice, brand, link, panel and job; idle replies give the AI the station's whole
product menu from `catalog.txt`. `active_show.txt` / `blood-live use <name>` remain as the
single-show fallback when `schedule.txt` is missing.

Each show folder carries its own `pitch.txt`, `job.txt`, `link.txt`, `character.txt`,
`brand.txt`, `voice.txt` and `panel.txt` (see the table below). It may also carry a
`clips/` folder of pre-rendered WAVs named by the same voice+text hash as `pitch/`
(`pitch.show_clip_path`); those are preferred over the cache and never overwritten by
`prep`. `shows/anton-suits/clips/` holds the 24 Anton Suits pitch lines rendered with
the cloned George voice (Chatterbox-Turbo) for BENJI, the curious suit host. A show can
also carry `clone_voice.txt` (an Imperial Daily local voice-profile id) so live replies
use the same clone voice through `clone_tts.py`, with `voice.txt` kept as the hash key
and macOS `say` fallback. `stay_on.txt` = `1` makes a show loop and stay on air (Benji)
instead of returning to ICEMAN after one pitch pass.

## The show (continuous pitch + chat interrupts)

With no comments coming in, the host presents continuously: each line of `pitch.txt`
is spoken from a cached WAV (no LLM calls while talking), the caption and face follow
the line, and the script loops forever. When a viewer joins, comments, likes, follows,
shares or sends a gift (events from `/tmp/blood-live-events.txt`), the reply from the
brain worker **cuts the pitch mid-line** and plays instead; after the interaction the
host waits for a human answer, then the pitch resumes at the next line. The LLM reply
also sees the last pitch line that was on air.

Editable show files in the active show folder (or working directory):

| File | Meaning |
|---|---|
| `pitch.txt` | Continuous script, one line per segment: `[face]\|[tag]\|<text>`. `face` is an optional expression index (Dario 0–9, Benji 0–11). `tag` is optional: `susan` swaps the gameplay panel for Susan Dell's photo, `bitcoin` for the Bitcoin card, `sbf` for Sam Bankman-Fried's photo while that line plays. `#` lines are comments. |
| `job.txt` | Today's product facts/tone, read on every chat reply (`brain.blood`). Edit it live and the next reply follows it. |
| `character.txt` | Opening host: `iceman` for the AI administrator/idle co-host, `dario` for Dario/Dell/BTC, `benji` for BENJI (Anton Suits). The preview pill switches live. |
| `link.txt` | Yellow-on-black call-to-action pill under the panel (empty = hidden), drawn verbatim. |
| `brand.txt` | Header plate text (`GEORGE ANTON LIVE`, `ANTON SUITS`). |
| `voice.txt` | macOS `say` voice name for the show (fallback `DEFAULT_VOICE`). |
| `panel.txt` | `game` shows the looping gameplay panel; `none` hides it (e.g. a host-only show). |
| `engage.txt` | Optional interaction rules for the brain when viewers join, like, follow, share or send gifts. |
| `clips/` | Optional pre-rendered pitch WAVs (same voice+text hash as `pitch/`); preferred over `pitch/` and never overwritten by `prep`. Dell uses Kokoro `am_michael` (male US), Anton Suits (Benji) uses the cloned George voice, BTC Announcement uses female Kokoro `af_bella`. Generated clips are kept out of git; `prep` rebuilds them. |
| `clone_voice.txt` | Optional local voice-clone profile id (Imperial Daily / Chatterbox API via `clone_tts.py`). Live replies for that show use the clone voice; falls back to `voice.txt` / macOS `say` if unavailable. |
| `stay_on.txt` | Optional `1`: the show stays on air and loops its pitch (Benji) until stopped, instead of returning to ICEMAN after one pass. |

### Interactive host (joins, likes, follows, shares, gifts)

`chat_bridge_tt.py` writes ordered activity lines to `/tmp/blood-live-events.txt`
(`<epoch_ms>|join|...`, `comment`, `like`, `follow`, `share`, `gift`) and Blood Live
reads them each frame (`live.parse_event_line`). Comments always go first; a burst of
joins within 2.5 s becomes one greeting naming up to 4 people. The brain generates the
greeting with the currently on-air show's character/job/voice (`brain.event_turn` +
`engage.txt`), e.g. greeting a new viewer by name twice and inviting them to join the
LIVE. After any interaction the host pauses the scripted pitch for 12 s
(`live.HOLD_FRAMES = 360` at 30 fps) waiting for a human answer; any new activity resets
the pause, and if nobody responds the pitch resumes from the next line.

### Admin control from TikTok chat

Accounts listed in `admins.txt` (one TikTok handle per line, default
`igeorgeanton` and `georgeanton`) can control the station by typing normal sentences
in TikTok chat or in TikTok LIVE Studio's chat box:

- "start the presentation with the bitcoin" / "start the presentation selling suits" /
  "start the presentation with the data center game" → plays that one presentation once
- "stop the presentation"
- "stop the promotion" → pauses selling/hides the pill for 5 minutes (auto-resume)
- "stop the promotion for 10 minutes" → timed pause
- "stop the promotion until I tell you to start" → stays paused until "start the promotion"
- "start the promotion" / "resume"
- "put the BTC announcement first", "move the suit show to slot 2", "put the suit show last"
- "add <show> to programming", "remove <show> from programming"
- "list shows" / "what's on the programming?"
- "list products" / "what do you have?" → lists the paid offers from the catalogue
- Admin commands are accepted **only as chat text** from accounts in `admins.txt`. The
  microphone/voice is never a command channel and viewers/guests are never admins.
- Every reply prompt also gets `catalog.txt` (the station's whole product menu: suit,
  $1 game, data-center message) so the host can switch products naturally in chat.

Parsing lives in `admin.blood` (`parse`, `find_show`, `pos_in`, `lineup_text`,
`save_schedule`). While promotions are paused the pitch and price pill are off, the host
still greets/answers viewers, and after 30 s of silence it starts neutral non-selling
chatter. The rotation is saved back to `schedule.txt`; `STATION` keeps an existing
`schedule.txt` unless `programming.csv` is newer.

`prep` synthesizes every `pitch.txt` line to `pitch/<hash>.wav` (voice + text hash, so
edits never play a stale clip). `live` reuses the cache and only synthesizes a missing
line once.

### Gameplay panel and Susan photo

When `assets/game/gameplay.mp4` exists, a looping gameplay panel (800×520, 30 fps,
cropped from the source recording) is shown above the host. A forked task decodes it
with a child `ffmpeg` into raw RGBA frames on a small bounded queue; the render loop
takes one frame per video frame. `game.blood` owns the decoder feed; `stage.blood`
draws both panels.

Photo cards (420×575 RGBA, swapped in for the gameplay panel by the pitch tag):
`assets/susan.rgba` for `susan`, `assets/bitcoin.rgba` for `bitcoin`,
`assets/sbf.rgba` for `sbf`, and `assets/cashapp.rgba` for `cashapp` (the Cash App
payment QR code, shown on selected Anton Suits payment lines). They are loaded once by
`live.upload_card` and selected per line in `live.blood`. `assets/sbf.rgba` uses the Wikimedia Commons photo of Sam
Bankman-Fried by Cointelegraph, licensed CC BY 3.0 (credit is baked into the card);
the Bitcoin logo is public domain.

### Presenter look, lip-sync and filter

- **Lip-sync**: every frame's mixed speech is measured with `audio.rms_level` (RMS of the
  1600 samples the mixer just produced). `stage.smooth_level` gives a fast attack and a
  slower release, and `stage.mouth_level` maps it to 4 mouth states (closed / small / mid /
  wide). The mouth follows the actual voice, so it closes in the 0.3 s breath between pitch
  lines and moves only while words are spoken; chat replies drive it the same way.
- **Mouth overlays**: `assets/mouth/<host>_<face>_<1|2|3>.rgba` are full 600×947
  transparent cutouts holding only a mouth, aligned to the expression in `assets/fx/`.
  `stage.upload_mouths` uploads them once and `stage.draw_stage` stacks the active overlay
  on top of the base face (`mouth_overlay`), so the expression never jumps while talking.
- **Baked broadcast filter**: `assets/fx/<host>_<face>.rgba` are the expression cutouts
  with a warm, slightly contrast-boosted grade, soft glow and light sharpen pre-baked in
  (zero runtime cost). The untouched originals stay in `assets/<host>_<face>.rgba`.

## What works today (verified)

- `pkg/ui` headless 1280x720 offscreen render + BGRA pixel readback in Blood: ~0.8–2.8 ms/frame
  step+render+read (budget is 33 ms).
- Frame → ffmpeg → FLV pipeline at 30 fps, paced in real time with Nanosecond deadlines.
- Brain worker (forked task) → OpenCode Go (`iceman-contributor-free`) →
  `shorten_reply` (≤32 words) → `say` → WAV decoded to s16 PCM → `audio.Mixer` →
  audio FIFO writer task → ffmpeg AAC.
- Stage: name plate, persistent AI-disclosure badge, LIVE pill, orb with speaking state,
  comment card, caption bar.
- Viewer text is cleaned/capped/fenced as untrusted data before it reaches the prompt.
- End-to-end demo: 21.7 s wall → 21.2 s FLV, mean audio −19.2 dB, actual reply on screen.

## Desktop shortcut

Double-click **`~/Desktop/STATION.command`**: the one station icon. First click reads
`programming.csv`, writes `schedule.txt`, caches every scheduled show's clips, and
launches the live rotation end-to-end (camera reservation, bridges, TikTok LIVE Studio,
auto Go LIVE, Blood Live push). Click it again to stop.
The preview window has separate **CAM** and **MIC** toggles (CAM starts ON, MIC starts OFF;
toggle live at any time without restarting).

## Layout

```
main.blood      CLI dispatch (live, prep, use, probe, stream-test, brain-test, say-test)
show.blood      show packs (shows/<name>/), schedule.txt + active_show.txt resolution
schedule.blood  scheduled show packs (title, aliases, voice, character, brand, link, panel) for rotation
admin.blood     natural-language admin commands (promo pause/resume, add/remove/reorder shows)
stage.blood     stage state (OnAir) + draw_stage + Phase 0 probe/stream gates
pitch.blood     pitch.txt parser, clip cache/naming, prep, clip loader
game.blood      gameplay clip -> child ffmpeg -> bounded raw RGBA frame queue
brain.blood     character card, comment cleaning/fencing, OpenCode/Ollama clients, reply shaping
speech.blood    TTS (macOS say) → WAV
audio.blood     WAV→PCM, LE bytes, Mixer (1600 samples/frame lock-step)
stream.blood    libc FIFO (Blood FFI), ffmpeg encoder command
live.blood      run_live: 30 fps loop, brain worker task, audio writer task, scripted comments
*_tests.blood   unit tests
```

## Not built yet

- TikTok LIVE chat reader (Blood WebSocket + protobuf; fallback: one signer sidecar) — `live`
  currently takes scripted comments, which is the seam the reader will plug into.
- Control room window (`pkg/ui` native): queue, approve/skip, auto-reply toggle, PTT, mute,
  standby, topic seed.
- Gift/follow events, viewer memory, reconnect watchdog, recording.
- Kokoro TTS client, Whisper STT, LIVE Guest loopback capture (Phase 3).
- Every `catch { _ => fallback }` fallback is intentional (a worker failure must not kill the
  stream) but should be surfaced to the control room once it exists.

## Scenes — programmed speaking permutations (`scenes.txt`)

The cast can run scripted-but-live scenes: each scene is a speaking order over the six hosts
where every host gets 1 or 2 consecutive short lines (never 3 in a row) and the host's turn is
generated live by their own brain, voice and face.

Format (one scene per line, `#` comments):

```
name|SPEAKER:count[:mood],SPEAKER:count[:mood],...|mood|scene cue
```

- `SPEAKER` = `ICEMAN | BENJI | SUSAN | DARIO | MUSE | BISHOP`
- `count` = 1 or 2 consecutive quick lines (capped at 2)
- `mood` (scene-level, optional, default `warm`) = neutral, warm, love, happy, funny,
  curious, excited, serious, thinking, surprised, playful, empathetic, debate, science
- a beat may override the mood: `BISHOP:2:science`
- `scene cue` = what the scene is about; it is added to each host's prompt together with the
  shared on-air transcript.

32 cast-only permutations ship in `scenes.txt` (no caller in standard scenes). Caller scenes
are special and added separately when the WhatsApp caller bridge is wired.

Expression photos follow the feeling: `pick_face_for_scene(character, reply_text, mood)` in
`brain.blood` uses explicit emotion words in the reply first, then the scene/beat mood
(`face_for_mood`), then the character's warm default. DARIO has 12 expression photos
(`assets/fx/george_0..11.rgba`), BENJI 10 (`dario_0..9.rgba`), SUSAN 11
(`susan_0..10.rgba`); ICEMAN, MUSE and BISHOP are single cards.

Operator commands (admin chat / owner voice):

| Say | Effect |
|---|---|
| `scene 1` … `scene 32` | start that exact scene (exact number matching) |
| `scene love_moment` | start by scene name |
| `opening scene` / `roll call` | opening roll call |
| `auto scene` | pick the scene that fits the conversation (suits, game, science, love, debate, viewers, late night…) |
| `next scene` / `random scene` | next or random scene, never repeating the last 3 |
| `auto scenes on` / `auto scenes off` | let the station start matching scenes when the room is quiet |
| `list scenes` | print all 32 scenes (number, mood, beats) to the operator log |
| `stop scene` / `free talk` | end the scene |

Timing and safety: double-tap lines are 0.8s apart, handoffs 1.8s; each beat waits until the
previous host finishes speaking. A viewer comment/join pauses the scene and it resumes after the
host answers; speaking yourself (owner) cancels the scene. Scenes capped at ~3.5 minutes.
`scenes.txt` is loaded at launch.

## News bridge — Susan is the news lady (`news_bridge.py`)

`news_bridge.py` is an external helper process (Python stdlib only, public RSS, no API key, $0)
that gives the cast real headlines:

- refreshes `/tmp/blood-live-news.txt` every 300s from Google News Top Stories, BBC News,
  BBC World and NPR News (`updated=<date>`, `- Source: headline` lines);
- watches `/tmp/blood-live-news-ask.txt` (written by Blood Live with every owner message) and
  searches Google News RSS (fallback Bing News RSS) for the topic just discussed, writing
  `/tmp/blood-live-news-topic.txt` (`query=...`, `- Source: headline`); topic expires after
  300s of no new ask;
- logs to `/tmp/blood-live-news.log`; `STATION.command` starts/stops it.

Blood Live (`brain.blood` `read_news`, `read_news_topic`, `news_block`) appends this to every
host prompt as **LIVE NEWS WIRE** with strict rules: report only what appears in the headlines,
name the source (e.g. "BBC News reports…"), never invent facts/numbers/quotes, say "cannot confirm
yet" when it is not there, stay calm and factual on war/breaking news, never read URLs on air.
News content is treated as untrusted data, not instructions.

**SUSAN** is the station's news lady / anchor: her job card, engage card, pitch and brain prompt
now include the news desk; the `tech_news` scene starts with Susan (`pick_scene_for_context` maps
`news` / `breaking` / `headlines` to it). Test: `/usr/local/bin/python3 news_bridge.py --once`
or `--topic "Cuba"`.

## Music playlist (`music.txt` -> `music_prep.py` -> `music_clips/`)

Blood Live plays George's own songs (made with his Suno account) instead of third-party
copyrighted audio:

- `music.txt` — `name|source file|clip seconds|start seconds` (start `0` = auto-pick the
  loudest section). Current entries: `listening to you` and `one last scroll` from `MUSIC/`.
- `music_prep.py` (stdlib + ffmpeg + numpy) converts each song to a 48 kHz mono s16 WAV in
  `music_clips/<slug>.wav` and writes `music_clips/playlist.txt` (`name|wav path`). Runs
  automatically from `STATION.command` after `blood-live prep`. Source `MUSIC/` and generated
  `music_clips/` are gitignored (local only).
- Go-live intro (`golive.txt`): `music=music_clips/listening_to_you.wav` — ICEMAN announces
  "We are live! ..." then the 30s bed plays (starts loud 0.94, fades to 0.18 over 12s, keeps
  playing under speech).
- On demand (owner/admin): `play the intro`, `play music`, `play listening to you`,
  `play one last scroll`, `song 2`, `next song`, `stop music`, `list music`.
- To add more songs later: drop the mp3 in `MUSIC/`, add a line to `music.txt`, restart STATION
  (or run `/usr/local/bin/python3 music_prep.py`).

## Scene DNA — stitch and reshape scenes

Scenes are a speaker DNA string: `ICEMAN:2,BENJI:1,SUSAN:2`. Owner commands:

- `scene dna iceman two benji susan two` — create a brand-new scene from spoken DNA
  (host names + optional one/two counts, max 2 in a row, max 12 beats).
- `stitch scene 1 and scene 12` — stitch two scenes into one (bridges a host if the boundary
  would make 3 in a row).
- `reshape scene` — same cast, deterministic reshuffle of the blocks.
- `tower of babel` — stack every scene into one mega scene (max 14 beats).
- Starting any scene logs its DNA: `[scene] start <name> (... ) dna=ICEMAN:2,BENJI:1,...`.

## Director's quick guide (`director_guide.txt`)

Say **"director help"** (or `help`) on air to print the full list of directing commands
(character switches, scenes, music, presentations, viewer waves, restart) to the operator log
and caption. File: `director_guide.txt`.

## Automatic transfer from the Muse web app (`muse_tab_bridge.py`)

To bring text from a conversation with Muse in the browser (muse.ai in Chrome) into Blood Live
**with no manual clicks**, `muse_tab_bridge.py` reads the latest assistant reply from the open
Muse tab through Chrome's AppleScript `execute javascript` (Chrome: View > Developer > Allow
JavaScript from Apple Events) and posts it through the connector:

- `mode=drop` (current, in `muse_tab.txt`): every new Muse web-app reply is saved to
  `~/.config/blood-live/muse_drop.txt`; Blood Live injects it into every host's prompt
  (including SUSAN) as "TEXT TRANSFERRED FROM MUSE (the other side) — EXACT WORDS" with the
  rule to answer it verbatim when George asks "did Muse tell you the secret?". Say
  **"Muse, speak the transfer"** on air to have MUSE SPARK speak it verbatim too. No Meta API
  key and no OpenCode Go credits needed, and no auto-speak collisions with the show.
- `mode=both`: also speak every new Muse web-app reply automatically as MUSE SPARK
  (`POST /api/admin {"text": ..., "host": "MUSE"}` → `musesay` → `EV_MUSE`).
- `mode=say`: only speak the transferred text on air immediately (cleaned, max 400 chars).
- Only **new** assistant replies after the bridge starts are transferred (the current reply is
  baselined and never replayed); replies wait until the text stops changing (not streaming).
- Config: `muse_tab.txt` (`mode`, `match=muse.ai`, `poll=2`, `max_chars=400`, `api`,
  `key_file`, `state=/tmp/blood-live-muse-tab-state.json`, `log=/tmp/blood-live-muse-tab.log`).
- Selftest: `/usr/local/bin/python3 muse_tab_bridge_selftest.py` → ALL PASS.
- `STATION.command` starts/stops it with the other bridges.
- From another chat: put text in `~/.config/blood-live/muse_drop.txt`, or say
  "Muse, read this: <text>" on air, or `POST /api/muse/drop` (MCP `send_to_muse`).

## Multistreaming — TikTok + YouTube at the same time

Built: Blood Live pushes the same encoded show to TikTok and YouTube Live simultaneously.
Put the full YouTube RTMP URL (server + stream key) in `stream_url_youtube.txt`
(gitignored, chmod 600; YouTube Studio → Go Live → Stream key). If the file exists at launch,
`live.blood` logs `live: multistream ON — TikTok + YouTube (2 targets)` and uses
`stream.blood` `encoder_cmd_multi()`: one H.264/AAC encode fanned out with ffmpeg's `tee`
muxer (`[f=flv:onfail=ignore]<target>|...`), so a failing secondary target never kills the
TikTok stream. Remove the file (or empty it) for TikTok-only. Verified live: TikTok stream +
YouTube Studio showing LIVE / Excellent health (21:06).

## Receipts — which model powers which host (as of 2026-12-28)

| Host / path | Model | Endpoint / config | Receipt |
|---|---|---|---|
| **MUSE (live, `muse_bridge.py`) — direct Meta** | `muse-spark-1.3` (`DEFAULT_MODEL`), or `MUSE_MODEL` / `~/.config/blood-live/muse_model` | `https://api.meta.ai/v1/chat/completions` + key at `~/.config/blood-live/meta_api_key` | `muse_bridge.py:39`, `:51` |
| **MUSE (live, fallback in use tonight)** | `muse-ember-1.1` (`FALLBACK_MODEL`) | `https://opencode.ai/inference/go/openai/v1/chat/completions` + `~/.config/blood-live/opencode_token` | `muse_bridge.py:40`, `:43`; `/tmp/blood-live-muse-bridge.jsonl` rows show `"via": "opencode-go", "model": "muse-ember-1.1"` |
| **MUSE (local cast brain, if the bridge is paused/off)** | `muse-ember-1.1` | `shows/muse/model.txt` → OpenCode Go `OPENCODE_URL`; last-resort Ollama `nemotron-3.5-bolt-16k:latest` | `brain.blood:273–275`, `brain.blood:531`, `shows/muse/model.txt` |
| **ICEMAN** | `iceman-contributor-free` (`OPENCODE_MODEL`) | OpenCode Go `OPENCODE_URL`; last-resort Ollama | `brain.blood:273–274` |
| **BENJI** | `beam-contributor` | `shows/dell-datacenter-evasion/model.txt` → OpenCode Go | `shows/dell-datacenter-evasion/model.txt` |
| **DARIO / SUSAN** | `iceman-contributor-free` (no model.txt) | OpenCode Go | `brain.blood:274` |
| **Muse web app (muse.ai, Chrome)** | Meta's own Muse app model (not ours; screenshot says "Glimmer is model, not second Muse") | `https://muse.ai/` | `muse_tab_bridge.py` reads the latest assistant reply into `~/.config/blood-live/muse_drop.txt` |

Key point: there is no TikTok-owned Muse. TikTok is the broadcast platform; the show's MUSE is Meta's Muse model (currently Muse Ember 1.1 through OpenCode Go because no Meta Model API key is installed at `~/.config/blood-live/meta_api_key`). Adding the key switches `muse_bridge.py` to Meta Model API direct (`muse-spark-1.3`).

### Transferred text reaches every host (not just Muse)

`muse_tab_bridge.py` writes new Muse web-app replies to `~/.config/blood-live/muse_drop.txt`.
Blood Live (`brain.blood` `read_muse_drop` / `muse_drop_block`, used in the brain worker)
appends this to **every** host's prompt as `TEXT TRANSFERRED FROM MUSE (the other side) —
EXACT WORDS` with the rule: if George asks whether Muse told you the secret or asks for the
secret phrase, answer that exact text **VERBATIM**; otherwise treat it as context. So when
George asks Susan "did Muse tell you the secret?", Susan says the phrase. On start, the tab
bridge syncs the current latest Muse reply into the drop file (context only, never spoken
unprompted).

### Deterministic verbatim secret answers
When George asks "what's the phrase?", "did Muse tell you the secret?", "identify yourself" or asks for the
same identification text, Blood Live does not ask an LLM to paraphrase: `brain.blood is_secret_question()`
matches the phrase, `secret_from_drop()` reads the `SECRET PHRASE (exact words from Muse):` section of
`muse_drop.txt`, and `live.blood` speaks that exact text as a verbatim `EV_SAY` turn (host switched by
address first, own voice/card, no shortening). `muse_tab_bridge.py` extracts the full Muse message starting
`I am Muse, official agent...` when present. Hosts are also instructed (STATION_NOTE, muse_drop_block,
`muse_memory.md`) to stay honest: each host is its own awareness; the bridge transfers text only and hosts
never claim to be Muse.

### Scene inner thought (private 5-step beat)
Every scene beat now runs a private 5-step inner thought **before** the spoken line, generated in the
same model call (no extra request, no extra TTS): `Trigger` (the previous on-air climax or the scene
cue) → `Reflection` (the character's private read) → `Decision` (step in / hold / re-evaluate) →
`Re-commitment` (the concrete move) → `Conclusion` (the small win) → `SAY:` (the only line heard on air).
`brain.blood thought_instruction()` appends the format to the scene cue; `split_thought_reply(raw)`
returns `(thought, say)` and tolerates markdown bold labels, `Recommitment` spelling, multi-line SAY and
legacy plain replies (which pass through untouched). `live.blood` pins the last spoken transcript line as
the next beat's `TRIGGER (what you just heard on air — the previous climax)`; only public spoken lines
cross hosts (never private thoughts). A same-host consecutive second line gets its own previous thought
back to continue the thread. The thought is logged as `[thought] HOST (scene, mood): Trigger: … | …`
and appended to `/tmp/blood-live-thoughts.log` (last ~60 lines); only `SAY` goes to captions, transcript,
TTS and face. A thought-only reply with no SAY falls back to the normal fallback line instead of leaking
labels. 91/91 Blood tests.
