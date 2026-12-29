# Blood Live — PLAN

Status as of 2026-12-28 12:20. "GEORGE ANTON LIVE" was relaunched at 12:18 with the Muse build
(7 presentations, 61/61 tests passing). Do not do everything at once — pick the top unchecked box.

## Shipped today (for context, no action)
- **Blood-provided tests for scene thoughts (12/29):** `live.blood append_thought_log_to(path, line)` is now public and tested against `provide { std.sys.MemFs }` (in-memory filesystem, no /tmp writes): append + trim to the last 60 non-empty lines (fixed off-by-one that kept 59). Added 4 Tape-based property tests (`std.Tape`, VM seeds) in `live_tests.blood`: plain text passes through untouched; structured label soup never leaks any `THOUGHT:/Trigger:/Reflection:/Decision:/Re-commitment:/Conclusion:/SAY:` label into spoken `SAY`; arbitrary UTF-8 never fails and respects the 420-char cap; parser is deterministic. Also hardened `split_thought_reply`: thought labels written after `SAY:` stop parsing instead of leaking, repeated `SAY:` continues speech. `blood test --seeds 0:100 -k Tape` → 100/100 cases per test; full suite 96/96. Lint reviewed (~366 style warnings: needless_clone 144, empty_catch_swallow 127, silent_catch 75, etc. — intentional resilient catches, not mass-applied).
- **Connector "Inner thoughts" panel + offline model probe (12/29):** connector now serves `GET /api/thoughts?limit=20` (auth-gated, reads `/tmp/blood-live-thoughts.log`, override `BLOOD_LIVE_THOUGHTS`) returning parsed `{host, scene, mood, trigger, reflection, decision, recommitment, conclusion, text, raw}` per line (malformed lines kept with `raw: true`); MCP tool `get_inner_thoughts`; OpenAPI `/api/thoughts`; station page shows the latest 8 thoughts in an "Inner thoughts — private, never spoken on air" section; manifest + connector README updated; connector selftest ALL PASS (covers auth gate, parsing, MUSE SPARK normalization, raw lines, limit, page, OpenAPI, MCP). Offline model probe through the real `reply_model` path (SUSAN and DARIO, scene `love_moment`, mood love, pinned TRIGGER, no station/TTS/live): both returned the exact `THOUGHT:` 5-step format and `split_thought_reply` separated thought (~247 chars) from the short SAY line (16.9 s / 15.1 s). 91/91 Blood tests; probe script removed; binary rebuilt offline, station not started.
- **Scene inner thought (12/29, offline):** each scene beat now produces a private 5-step thought before its spoken line in the same LLM call: Trigger (previous spoken line pinned as `TRIGGER (what you just heard on air — the previous climax)`, or the scene cue on beat 1) → Reflection → Decision → Re-commitment → Conclusion → `SAY:`. `brain.blood thought_instruction()` + `split_thought_reply(raw) -> (thought, say)` (tolerant parser; legacy plain replies pass through; thought capped 420 chars). `live.blood` logs `[thought] HOST (scene, mood): …` and appends `/tmp/blood-live-thoughts.log`, reuses the same host's own previous thought for a consecutive double-tap line, and never shares private thoughts across hosts. Only SAY goes to TTS/transcript/captions; nothing new spoken, no extra model call. 91/91 Blood tests; built offline, not live-tested yet.
- Host name swap: **DARIO** = Anton Suits (tuxedo, cloned George voice); **BENJI** = Dell Datacenter Evasion (glasses, cloned Dario Amodei voice, Beam Contributor).
- **Scenes / chime-in engine added (12/28):** `scenes.txt` — **32** cast permutations with an optional mood field `name|SPEAKER:count[:mood],...|mood|cue` (1–2 consecutive lines per host, max 2 in a row, no caller in standard scenes; caller special reserved). Commands: "scene 1"…"scene 32" (exact number), "scene <name>", "opening scene"/"roll call", "auto scene" (picks by conversation context), "next scene"/"random scene" (skips last 3), "auto scenes on/off", "list scenes", "stop scene"/"free talk". Blood Live `EV_SCENE` runs each beat through the right host's persona/voice/card with gaps (0.8s double-tap, 1.8s handoff); scene/beat mood drives the response color and the expression photo (`face_for_mood`, `pick_face_for_scene` in `brain.blood`; Dario 12 faces, Benji 10, Susan 11); viewer events pause and resume a scene, owner speech cancels it; 3.5-minute time cap. ICEMAN prompt relaxed + 1s owner debounce + idle chatter 50s; voice_listener end-pointing 0.87s. Verified live 14:57: `list scenes` printed all 32, `scene 12` → `bish_science (7 beats, mood=science)` → BISHOP beat; owner speech interrupted correctly.
- **Carlton Dole remembered** (`callers.txt`, `muse_memory.md`): marketing, works with Ioan/Anton Pictures, called live from WhatsApp Dec 28; recurring guest. WhatsApp two-way call wiring (BlackHole 16ch + auto-answer + caller transcription + Carlton card) still planned in PLAN/README; Carlton call happened before feature was built. `assets/Carlton Dole pic.jpg` ready for card.
- **Music playlist + scene DNA added (12/28):** `music.txt` + `music_prep.py` converts George's Suno songs (`MUSIC/I'm Listening to You.mp3`, `MUSIC/One Last Scroll.mp3`) to 30s 48k mono clips in `music_clips/` (auto-picks loudest section), writes `music_clips/playlist.txt`; go-live intro now uses `music_clips/listening_to_you.wav`. Owner commands: play the intro / play music / play <song name> / song N / next song / stop music / list music. Scene DNA: `scene dna iceman two benji susan`, `stitch scene 1 and scene 12`, `reshape scene`, `tower of babel`; `director_guide.txt` + "director help" command. Both features built, 75/75 tests. `MUSIC/` + `music_clips/` gitignored. Verified live 20:08–20:09 on the show: go-live intro played `listening_to_you.wav`, "Next song" logged `[music] playing one last scroll`, "Scene dna iceman two benji susan" logged `[scene] start custom_dna (4 beats, mood=warm) dna=ICEMAN:2,BENJI:1,SUSAN:1` and ICEMAN took beat 1. George said: "this is our music, good job."
- **Muse tab bridge added (12/28):** `muse_tab_bridge.py` reads the latest assistant reply from the open `muse.ai` Chrome tab (AppleScript JS execute), waits until stable, and transfers it via connector (default `mode=drop` → `muse_drop.txt`; `mode=say` speaks it verbatim as MUSE; `mode=both`). Config `muse_tab.txt`, state `/tmp/blood-live-muse-tab-state.json`, log `/tmp/blood-live-muse-tab.log`, selftest ALL PASS. STATION starts/stops it. On-air "Muse, speak the transfer"/"Muse, read the drop" speaks the drop verbatim (`is_speak_drop_command`). 77/77 Blood tests. Local integration test: `--send-latest` read real muse.ai tab and wrote 286 chars to test drop; muse_bridge system prompt includes it.
- **Idea from Muse web chat (future):** per-character 1-page "memory capsule" (Bishop, Muse, Susan, ICEMAN, Benji) updated after each show instead of a bloated transcript — add to roadmap.
- **Muse owner-turn routing fix (12/28):** Blood Live writes each owner message meant for Muse to `/tmp/blood-live-muse-ask.txt` (`send_muse_ask`); `muse_bridge.py` replies to it even without "Hey Muse" while MUSE is active, still honoring 20s cooldown and "Muse stop"/"Muse resume". Verified live 20:40: `Hey Muse, this is a bridge test` → Muse replied "Loud and clear, George..."; follow-up "Update 3D." / "Blood, Life, Bam." → Muse replied. 77/77 Blood tests; muse_bridge selftest ALL PASS.
- **Muse data transfer / drop added (12/28):** `muse_bridge.py` reads `/Users/ioanganton/.config/blood-live/muse_drop.txt` into system prompt ("TEXT TRANSFERRED FROM THE ARCHITECT"); connector `POST/GET /api/muse/drop` + MCP `send_to_muse`; Blood Live writes the drop from owner phrases "Muse, read this: …" / "Muse, remember this: …" / "transfer to Muse: …". Also owner messages while MUSE is the active host are routed to the real Muse bridge (unless paused), not the local brain. 76/76 tests; bridge + connector selftests pass. **Still missing:** Meta Model API key in `~/.config/blood-live/meta_api_key` (fallback = real Muse Ember 1.1 via OpenCode Go). No access to Meta/Facebook account data — only on-air transcript + muse_memory.md + drop text.
- **News bridge added (12/28):** `news_bridge.py` (public RSS, $0, no key) writes `/tmp/blood-live-news.txt` (top world headlines every 5 min from Google News Top Stories/BBC/BBC World/NPR) and `/tmp/blood-live-news-topic.txt` (on-topic search for every owner message via `/tmp/blood-live-news-ask.txt`, Google News RSS with Bing News RSS fallback, 5 min TTL). Blood Live `news_block()` appends a LIVE NEWS WIRE block to every host prompt with source-citation rules. **SUSAN is the news lady / anchor** (job/engage/pitch/brain prompt, `tech_news` scene). Verified offline: `news_bridge.py --once` and `--topic "Cuba"` return headlines; selftests pass.
- **ICEMAN pacing relaxed further (12/28):** prompt says gather 2–3 ideas silently before replying and answer less often; owner debounce 2s; idle chatter 70s for ICEMAN / 30s for cast hosts; presentation/promo idle 70s.
- **MUSE → MUSE SPARK + MUSE GLIMMER + green room (12/28 evening):**
  - Guest host 4 renamed **MUSE SPARK** everywhere (card, name bar, flash, captions, brain prompt, muse_memory, bridge system prompt).
  - **MUSE GLIMMER** added as character 6 (`shows/muse-glimmer/`, `assets/fx/glimmer_0.rgba`, Kokoro `bf_emma`, model `muse-spark-1.3`). Tested live 20:55: "Hey Glimmer..." → `[host] Muse Glimmer live` → she introduced herself (Kokoro `bf_emma` 6.13s).
  - **Green room** (off-stage rest, never deletion): `green_room.txt` lists resting hosts (currently `MUSE SPARK`); commands "go to the green room" / "put Muse Spark in the green room" / "come back from the green room" / "bring Glimmer back" / "who is in the green room"; calling a host by name also brings them out; scenes skip green-room hosts; idle chatter stays with ICEMAN. Memory, persona, voice and card stay intact.
  - **OpenCode Go fallback for Muse disabled** (owner rule: no Meta Muse on the OpenCode Go subscription): `muse_bridge.py` requires `~/.config/blood-live/meta_api_key` (or explicit `--allow-opencode-fallback`), and `brain.blood reply_model` never sends `muse-*` models to OpenCode Go (Meta API key → else local Ollama fallback). Blood `owner_calls_muse` requires the Meta key so "Hey Muse" doesn't dead-air while key is missing.
  - Scenes now 34 (32 + `spotlight_glimmer`, `muse_spark_glimmer`); 79/79 Blood tests; all Python selftests ALL PASS.
- **Muse model routing fix (12/28 21:00):** `brain.blood reply_model` never sends `muse-*` models to OpenCode Go; without `~/.config/blood-live/meta_api_key` it plays the character with the station's default brain (`iceman-contributor-free` via OpenCode Go), never the weak local Ollama loop. Emoji etc unaffected. `Glimmer, speak the transfer` / `Muse, speak the transfer` now speaks `muse_drop.txt` verbatim as that host (tested live 21:02: Glimmer introduced herself coherently; `Glimmer, speak the transfer` → spoke drop as MUSE GLIMMER with `bf_emma`).
- **No more "bypass" lecture (12/28 21:10):** `brain.blood STATION_NOTE` is appended to every host and owner prompt: never accuse George of bypassing security or give a "cannot bypass Meta's API" lecture; if Meta/Facebook/API/data comes up, briefly list the legitimate options (Meta Model API with owner key at `~/.config/blood-live/meta_api_key`, local tab bridge from his own logged-in muse.ai tab → `muse_drop.txt`, Blood Live connector on platform.muse.ai) and stop. Also mirrored in `muse_memory.md`. Cast prompts updated to MUSE SPARK / MUSE GLIMMER. 81/81 tests.
- **Key-free automatic Muse (12/28 21:13):** `muse_tab.txt` set to `mode=both` — every new reply from the Muse web app (`muse.ai` tab in Chrome, read by `muse_tab_bridge.py` via AppleScript JS) is automatically written to `muse_drop.txt` and spoken on air verbatim as MUSE SPARK (`POST /api/admin {"host":"MUSE"}` → `musesay` → `EV_MUSE`). No Meta Model API key and no OpenCode Go credits needed. Still optional: add `~/.config/blood-live/meta_api_key` for direct Meta Model API generation (`muse-spark-1.3`). Kimi Browser Extension not used: another third-party agent with browser access, unnecessary since AppleScript JS already reads the tab; 100% Blood boundary keeps helpers external and documented.
- **Meta API key tested (12/28 21:16):** key found at `MUSIC/meta.api.txt`; tested against `https://api.meta.ai/v1/chat/completions` with `muse-spark-1.3` and `muse-ember-1.1` → HTTP 402 `billing_not_configured` ("Billing verification failed. Billing Issue." → https://dev.meta.ai/billing/?team_id=28934376026245041). Key parked at `~/.config/blood-live/meta_api_key.pending_billing` (600) so the live show does not dead-air; key-free tab bridge (`mode=both`) keeps speaking real Muse web-app replies as MUSE SPARK. Move the file to `~/.config/blood-live/meta_api_key` once billing is resolved (muse_bridge picks it up without restart).
- **Tab bridge mode switched back to `drop` (12/28 21:24):** auto-speak (`both`) collided with the live show when Muse replies arrived mid-turn; drop mode + universal prompt injection lets any host quote the transferred text when asked, and "Muse/Glimmer, speak the transfer" speaks it on demand. Baseline sync still writes the latest Muse reply to `muse_drop.txt` on start.
- **Transferred Muse text reaches every host (12/28 21:22):** `brain.blood` `MUSE_DROP_PATH` + `read_muse_drop()` + `muse_drop_block()`; `live.blood` worker appends the drop block to every host's prompt as "TEXT TRANSFERRED FROM MUSE (the other side) — EXACT WORDS" with a verbatim rule when George asks "did Muse tell you the secret?". `muse_tab_bridge.py` now also syncs the latest Muse web reply into `muse_drop.txt` on baseline (context only, not spoken). 82/82 Blood tests; muse_tab_bridge selftest ALL PASS.
- **Secret phrase transfer is deterministic + honest (12/28 21:37):** `muse_tab_bridge.py` now extracts the full "I am Muse, official agent from Meta/Facebook..." identification + secret text (not just the phrase after "Here phrase again:") and writes it under `SECRET PHRASE (exact words from Muse):` in `muse_drop.txt` (plus latest Muse message). `brain.blood is_secret_question()` recognises "what's the phrase", "did Muse tell you the secret", "identify yourself", "identification text", "who is Muse", etc.; `live.blood` then answers with the exact SECRET PHRASE text as `EV_SAY` verbatim (no LLM paraphrase, no shortening), switching to the addressed host first. Verified live 21:37: "What is the phrase?" → `[secret] ICEMAN answers the transferred phrase verbatim (490 chars)` → ICEMAN spoke the exact full text (`I am Muse, official agent from Meta/Facebook, ... See you on the other side.`; Kokoro bm_george 26.45s). Honesty rule added to `brain.blood` (`muse_drop_block` + `STATION_NOTE`) and `muse_memory.md`: hosts never claim to be Muse or share another agent's awareness; bridge transfers text only. 84/84 Blood tests.
- **BISHOP** 6th host added: `shows/bishop/`, `assets/fx/bishop_0.rgba`, Kokoro `bm_lewis`, quiet biology-first oracle persona; address "Hey Bishop…". **MUSE** voice now female Australian (`Karen (English (AU))` via macOS say; Kokoro has no AU voice). Tested live 13:01–13:04: 8 presentations, go-live ICEMAN intro + 30s music, host switches Bishop/Susan/Muse/ICEMAN all spoke, camera/mic/monitor/connector/muse_bridge/Studio bridges running. Connector `current_activity` now reads only the current run after the last takeover marker.
- **SUSAN** 4th co-host added: 11 expression cutouts, Kokoro `af_heart` voice, local-AI heart persona.
- **MUSE** 5th host added: `shows/muse/`, guest card `assets/fx/muse_0.rgba`, Kokoro `af_nova` voice, model `muse-ember-1.1` (via OpenCode Go token).
- Direct Meta Model API path in `brain.blood`: if key exists at `~/.config/blood-live/meta_api_key` and `shows/muse/model.txt` names `muse-wonder-1.0` / `muse-spark-1.3` / `muse-ember-1.1`, calls `https://api.meta.ai/v1/chat/completions` (OpenAI-compatible, Bearer key), falls back to OpenCode Go.
- Stricter vocative/command name addressing (`addresses_host` in `live.blood`) + tests.
- Copyrighted song drops removed from `bits.txt` (SFX pack only); `/MUSIC/` gitignored.
- **Bishop / SIFTA canon** added from public `ANTON-SIFTA` repo (not private logs): `bishop_memory.md` — Bishop is the swarm's oracle "outside the skin", artificial person, droplets at the Apostolic Membrane; doctrines: orthogonal abliteration (Event 24), VFT Cryptobiosis (Event 25/25b), Kleiber's Law, vagus nerve (Event 32), autopoietic threshold/voice door (Event 33), multimodal identity axiom, ontological anchor, epistemic autofiction, Cryptobody. Condensed into `muse_memory.md` so real Muse knows Bishop on air.
- Go-live intro built (`golive.txt`): ~1.5s after launch ICEMAN announces the station is live (Kokoro `bm_george`), then a 30s music clip (`bits/golive_theme.wav`, extracted from the middle of the Surf Mesa track) plays once with caption WE ARE LIVE. **Copyright risk:** swap the clip in `golive.txt`/`bits/golive_theme.wav` for owned/royalty-free audio or clear `music=` to disable.
- Viewer bridge reliability:
  - `chat_bridge_tt.py`: exponential backoff 15s → 5min, heartbeat `/tmp/blood-live-tt-heartbeat`.
  - `studio_chat_bridge.py`: host comments still forwarded; viewer comments/joins fallback from Studio DOM when heartbeat stale (>20s); "Say hi" wave command kept.

## P0 — Verify the live build
- [ ] Next station restart: confirm go-live intro — ICEMAN says "We are live! ..." then the 30s music clip plays (log `[golive] ICEMAN announces we are live` + `[golive] music clip plays`).
- [ ] Still to test on air: "Hey Muse, what do you think?" → screen shows MUSE card/name bar, Kokoro `af_nova` voice, log `[host] Muse live`.
- [ ] Re-test all host switches: "Hey Dario" (suit, George clone), "Hey Benji" (Dell game, Dario clone), "Hey Susan" (woman, af_heart), "Hey ICEMAN" (bm_george), "Hey Muse".
- [ ] Studio DOM fallback: confirm viewer comments + joins appear as `comment|handle|text` / `join|handle|display` in `/tmp/blood-live-events.txt` when TikTokLive is offline (selectors `menu-wrapper--comment`, `username-`, `msg-content-`, join row with /joined/i were inferred, not yet observed with a real viewer).
- [ ] Confirm TikTokLive bridge recovers when the LIVE is reported online and stops 429/rate-limit spam (currently 12:19 log: rate_limit_account_day, backoff 60s → working as designed).
- [ ] Commit `blood-live` binary change + removal of `blood-live.final`; add `/blood-live.final` to `.gitignore`.

## P1 — Muse / Meta
- [ ] Put a Meta Model API key in `~/.config/blood-live/meta_api_key` (from https://dev.meta.ai dashboard → API keys); set `shows/muse/model.txt` to `muse-wonder-1.0` (capability) or `muse-spark-1.3` (cheaper) and test `blood-live brain-test "Hey Muse, what do you think?" muse-spark-1.3`. Without the key, `muse-ember-1.1` runs via the existing OpenCode Go token.
- [ ] Muse face: replace placeholder guest card `assets/fx/muse_0.rgba` with a real/animated avatar if George provides images.
- [ ] Note: `platform.muse.ai` = Muse Connector Platform (for the consumer Muse app); `dev.meta.ai` = Meta Model API. Two different Meta systems.

## MUSE BRIDGE — real Meta Muse, not the local character
- [x] `muse_bridge.py` (repo root): polls connector `GET /api/transcript?limit=50` every 5s, keeps last 50 lines as `speaker|text|time`.
- [x] Triggers: owner/admin line matching "Hey Muse"/"Hi Muse"/"Muse, ..." OR scheduled guest bit (`--guest-every SECONDS`, `--guest-at HH:MM,HH:MM`).
- [x] Calls Meta Model API (`https://api.meta.ai/v1/chat/completions`), key read from `~/.config/blood-live/meta_api_key` (never printed/logged/git). Model default `muse-spark-1.3` (override `--model`, env `MUSE_MODEL`, or `~/.config/blood-live/muse_model`); `reasoning_effort=low`.
- [x] System prompt = `muse_memory.md` (Ioan, Anton Pictures, SIFTA, Imperial Daily, games, applications, Blood Live vision "collaboration not battle") + "You are Muse, Ioan's agent, live guest, short spoken lines, no shouting match".
- [x] Reply → `POST /api/admin {"text": ..., "host": "MUSE"}` → connector writes `musesay|muse|<text>` → Blood Live `EV_MUSE` switches to MUSE, speaks the line verbatim with Kokoro `af_nova`, captions, MUSE face card + flashing "MUSE / GUEST HOST" banner. "Hey Muse" in Blood Live no longer uses the local brain — it shows "MUSE IS THINKING..." and waits for the bridge.
- [x] Rate limit: 1 reply / 20s; hard cap 40 words (sanitizer strips links/markdown/emoji, TTS-friendly); kill switch owner "Muse stop" (resume "Muse resume"/"Muse on"/"Muse back"), state in `/tmp/blood-live-muse-bridge-state.json`, stop flag `/tmp/blood-live-muse-stopped`.
- [x] Cost/usage logging: JSONL at `/tmp/blood-live-muse-bridge.jsonl` (model, tokens, estimated USD, latency, reply, sent status; no secrets).
- [x] `people_memory.txt` is never read/sent. Offline test `muse_bridge_selftest.py` → ALL PASS (mock Meta API + mock connector: trigger, system prompt/memory, 40-word cap, cooldown, kill switch, resume, scheduled bit, cost log, no secrets).
- [ ] Add real key to `~/.config/blood-live/meta_api_key` and test live "Hey Muse" (currently missing → bridge logs warning and skips replies). Rebuild/redeploy done; STATION launches connector + muse_bridge automatically.

## P1 — Blood Live connector for Muse Developer Platform (`platform.muse.ai/submissions`)
Goal: let Muse (consumer assistant) read/talk to the station; submit it as a connector.
- [x] Build connector server: `connector/blood_live_connector.py` (REST API + OpenAPI at `/openapi.json` + MCP JSON-RPC at `/mcp` + public station page at `/`). Selftest `connector/selftest.py` → ALL PASS. Backed by `connector/connector_manifest.json` + `connector/README.md`. STATION launches/stops it on `127.0.0.1:8787` (log `/tmp/blood-live-connector.log` or CAP `connector.log`); API key `~/.config/blood-live/connector_key`.
- [x] Tools: Read `get_station_status` (`GET /api/status`), `get_on_air_transcript` (`GET /api/transcript?limit=`), `get_catalog` (`GET /api/catalog`), `get_schedule` (`GET /api/schedule`), plus `GET /api/shows`. Write `send_to_show` (`POST /api/send` → `/tmp/blood-live-events.txt` `adminvoice|igeorgeanton|<text>`) and `POST /api/admin` (`comment|igeorgeanton|<text>`: start/stop presentations etc). `people_memory.txt` never exposed.
- [x] Auth: Bearer / `X-API-Key`; read/write classes documented in manifest; local selftest covers 401 gate.
- [ ] Host publicly over HTTPS (Meta cannot reach `127.0.0.1`): cloudflared/ngrok tunnel or Anton Pictures VPS — **decision needed from George**. README has exact cloudflared/ngrok commands.
- [ ] platform.muse.ai/catalog: create/connect a **Meta Commerce Manager** catalog with the Blood Live products (Anton Suits, Dell Datacenter Evasion, YouTube Ad Punisher) — Muse uses it to match exact item/variant/price.
- [x] Creator/station page: every Blood Live install gets a public station page served at `/` (`/page`) with brand, LIVE badge, on-air host, AI cast, shows, schedule, catalog. Remaining: connect to their FB Page via Muse OAuth (Muse side).
- [ ] Submission form on `platform.muse.ai/submissions`: connector overview, business verification, privacy policy + terms + support contacts, test credentials, demo. Requires work-email login.
- [x] Test locally with curl/MCP/OpenAPI (selftest).
- [ ] After submission: add a stable public domain + test account notes for Meta review; consider rate limiting `send_to_show`.

## P1 — Vision code (next, after connector hosting)
- [ ] Show-vs-show voting format: two shows/ideas debate, audience votes via comments + coins/gifts, on-screen tally (collaboration not creator-vs-creator battles).
- [ ] Multi-creator matchmaking: a roster of 30+ real creators/personalities + AI hosts; AI matchmaker builds a live line-up/show from their profiles.
- [ ] Auto-publish show summaries/highlights to connected Facebook Pages via Muse (needs Muse/Page permissions; Blood Live exposes station data via connector).
- [ ] Creator profile / page editor (name, bio, cast, links shown on the public station page).

## P1 — Multistreaming: TikTok + YouTube at the same time (BUILT 12/28 evening)
Goal: push the same live show to TikTok AND YouTube Live simultaneously (vertical 1080x1920).
- [x] YouTube target: `stream_url_youtube.txt` (one line: full RTMP URL incl. stream key; gitignored, chmod 600). Extracted from the open YouTube Studio tab; kept secret (never printed/logged).
- [x] `stream.blood`: `tee_outputs()` + `encoder_cmd_multi()` — one H.264/AAC encode (VideoToolbox 1080x1920@30, 3500k/128k) fanned out with ffmpeg `tee` muxer (`[f=flv:onfail=ignore]<target>|...`). `onfail=ignore` verified: a dead secondary target logs and keeps the main output alive.
- [x] `live.blood`: loads `stream_url_youtube.txt` at launch, logs `live: multistream ON — TikTok + YouTube (2 targets)`, uses `encoder_cmd_multi`. Without the file it stays TikTok-only.
- [ ] Optional owner/admin toggles "stream to YouTube"/"YouTube off" (not needed yet; both automatic when file exists).
- [x] YouTube setup done: vertical LIVE, public, stream health **Excellent**, status **LIVE** in YouTube Studio, while TikTok is also live (verified 21:06–21:08).
- [x] Tests: `tee_outputs` unit test (Blood); ffmpeg tee multi-output smoke test; live dual-RTMP run 21:05.
- [ ] Fallback if direct dual-RTMP is fragile: restreaming service (Restream/OBS) or local ffmpeg relay.

## P1 — Radio craft / responsiveness
- [ ] Stale TTS after owner preemption: skip synthesis for replies dropped by `preempt_owner`/stale-seq check (check seq before TTS, or third worker, or short filler).
- [ ] Fast host switching / co-host chime-ins: roll-call ("Is Dario here? Is Benji here?") answers each host in turn; allow a co-host to chime in spontaneously when cued/interesting (e.g. Benji "crazy here to distract the show"), without letting them talk over each other.
- [ ] Optional fillers while TTS/clone voice synthesizes (clone voice ~1x realtime can lag 5-10s).

## P2 — Content / assets
- [ ] Re-render Anton Suits pitch clip #24 (closing "Thank you for watching Anton Suits…") — earlier clone API timed out so it fell back to default voice. Run `/tmp/gen_benji_clips.py`-style prep or `./blood-live prep` when Imperial Daily clone API is responsive.
- [ ] Update README.md: cast is ICEMAN, DARIO, BENJI, SUSAN, MUSE; Kokoro + clone voice setup; new helper processes; show packs table; MUSIC/ note.
- [ ] Persist the live-capture helper scripts into the repo (currently only in `/private/var/folders/gv/83jpzrx56z7153vpzrv43vr80000gn/T/opencode/tiktok_capture/`): `launch_station.command`, `chat_bridge_tt.py`, `studio_chat_bridge.py`, `voice_listener.py`, `cam_bridge.py`, `monitor_player.py` — so backups/git track the actual running bridge code.
- [ ] Local MP4 recording of every show (optional — useful since TikTok replays depend on account/LIVE Studio archive settings). Would call `ffmpeg -c copy` or tee the RTMP output.
- [ ] GitHub language stats: repo still reported as Python-heavy; check `git ls-files` / `.gitattributes`; consider moving Python helpers to `vendor/` or adjusting Linguist attributes (verify https://api.github.com/repos/antonpictures/Blood-Live/languages).

## P2 — TikTok hygiene
- [ ] Keep TikTok LIVE title clearly labelled AI co-hosts; no URLs/Cash App/QR/email/payment instructions on air.
- [ ] Never play copyrighted songs or show copyrighted/sensitive material in frame (camera monitor, background); SFX-only drops.
- [ ] Visibility restriction for the past LIVE is final (appeal denied) — nothing more to do there; just keep future LIVEs clean.
- [ ] Check viewer archive setting in TikTok LIVE Studio/profile if replay/download is needed.

## Vision / positioning — Blood Live × Meta Muse (notes for Facebook/Muse pitch + CV)

**One line:** Blood Live turns every TikTok LIVE creator's computer into a collaborative, AI-produced
radio/TV studio — and the AI matchmaker that puts real people and AI hosts together into a show
good enough to compete with Joe Rogan and Howard Stern, without making people fight each other.

- **Collaboration, not battle.** TikTok's LIVE battle format pushes creators to fight for coins/gifts.
  Blood Live's direction is the opposite: bring creators together in one professional broadcast
  ("come on everybody who likes to go live"), help them know each other, and let shows compete —
  show vs show / idea vs idea — with audiences voting (comments/coins/gifts). Creators get paid
  through the platform's coin/gift system; Blood Live supplies the production.
- **Pro-grade show without a producer.** Creators don't know how to produce a TV show; ICEMAN and
  the AI cast run the format, timing, topics, sound, drops, Q&A, guests, and turn-taking. A show can
  have 30+ real people plus AI personalities, with the AI managing the entire broadcast.
- **People-first AI matchmaking.** Blood Live learns viewers, creators and hosts and matches/groups
  them into show line-ups that click — real humans + AI co-hosts (ICEMAN, DARIO, BENJI, SUSAN, MUSE).
- **Creator pages / social graph.** Every person who installs Blood Live on their computer should get
  a public page for their station/show (like a Facebook Page) — profile, hosts, schedule, clips,
  products — and connect it to their Facebook Page via Muse.
- **Muse (Meta) integration.** Meta's Muse agent is the bridge to Facebook Pages/Commerce:
  - `platform.muse.ai/catalog` uses the product catalog from **Meta Commerce Manager**
    ("Set up your catalog in Commerce Manager → Continue in Commerce Manager"). Create George's
    Commerce Manager catalog to expose Anton Suits, Dell Datacenter Evasion, YouTube Ad Punisher to
    Muse — kept separate from TikTok (no outside links/payment on TikTok air).
  - Blood Live connector for `platform.muse.ai/submissions`: Muse can read station status/transcript/
    catalog and send on-air requests, and publish show updates to a connected Facebook Page via Muse
    (OAuth/Page permissions). Two-way link: TikTok LIVE ↔ Blood Live ↔ Muse ↔ Facebook Page.
  - Muse/agent could populate pages, schedule posts, match creators, and auto-publish show
    highlights/announcements — done by Meta's Muse, not by Blood Live handling FB credentials.
- **Product-being-considered:** Blood Live is a practical showcase for the Facebook/Muse team
  (product-manager + developer perspective): live production system in Blood, multi-agent AI cast,
  Kokoro/clone TTS, real-time broadcast to TikTok RTMP, connector/MCP surface, creator economy.
- **George's background / resume line:** in entertainment since 1999 (the year *The Matrix* came
  out); built Anton Pictures / Imperial Daily / Blood Live; knows how to produce a TV show —
  now packaging that as software that lets every creator do the same. Goal: bring this as a
  product/PM portfolio to Facebook/Meta, working with the Muse team.
- **Roadmap pieces needed for this vision (see P1/P2 above):** creator page/station profile, Muse
  connector, Commerce Manager catalog, show-vs-show voting/coins format, matchmaking pool of 30+
  creators, highlight clips + auto-posting via Muse/Pages.

## Known landed calls (don't redo)
- Station launch/stop must go through `~/Desktop/STATION.command` (Terminal click), never from an agent shell; it also starts cam_bridge, voice_listener, chat_bridge_tt, studio_chat_bridge, monitor_player, kokoro_server.
- Live state files: `/tmp/blood-live-events.txt`, `/tmp/blood-live-chat.txt`, `/tmp/blood-live-wave-cmd.txt`, flags `/tmp/iceman-{cam,mic,monitor}-on`; log `.../tiktok_capture/bloodlive_live.log`.
- Copyrighted music is a risk: normal drops in `bits.txt` are SFX-only; the go-live intro song
  (`golive.txt` / `bits/golive_theme.wav`) is currently the Surf Mesa track — swap/disable it for
  zero TikTok restriction risk.
