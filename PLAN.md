# Blood Live — PLAN

Status as of 2026-12-28 12:20. "GEORGE ANTON LIVE" was relaunched at 12:18 with the Muse build
(7 presentations, 61/61 tests passing). Do not do everything at once — pick the top unchecked box.

## Shipped today (for context, no action)
- Host name swap: **DARIO** = Anton Suits (tuxedo, cloned George voice); **BENJI** = Dell Datacenter Evasion (glasses, cloned Dario Amodei voice, Beam Contributor).
- **SUSAN** 4th co-host added: 11 expression cutouts, Kokoro `af_heart` voice, local-AI heart persona.
- **MUSE** 5th host added: `shows/muse/`, guest card `assets/fx/muse_0.rgba`, Kokoro `af_nova` voice, model `muse-ember-1.1` (via OpenCode Go token).
- Direct Meta Model API path in `brain.blood`: if key exists at `~/.config/blood-live/meta_api_key` and `shows/muse/model.txt` names `muse-wonder-1.0` / `muse-spark-1.3` / `muse-ember-1.1`, calls `https://api.meta.ai/v1/chat/completions` (OpenAI-compatible, Bearer key), falls back to OpenCode Go.
- Stricter vocative/command name addressing (`addresses_host` in `live.blood`) + tests.
- Copyrighted song drops removed from `bits.txt` (SFX pack only); `/MUSIC/` gitignored.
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

## P1 — Blood Live connector for Muse Developer Platform (`platform.muse.ai/submissions`)
Goal: let Muse (consumer assistant) read/talk to the station; submit it as a connector.
- [ ] Build connector server (MCP server or REST API + OpenAPI per platform docs; Blood has no server std yet, so this is an external helper process like `kokoro_server.mjs`/bridge scripts — document in README).
- [ ] Tools (draft):
  - Read: `get_station_status` (live/offline, active host, show, flags), `get_on_air_transcript` (last N lines from live log/transcript), `get_catalog` (`catalog.txt` — products/prices, TikTok-safe), `get_schedule` (`programming.csv` summary).
  - Write: `send_to_show` (queue owner line → `/tmp/blood-live-events.txt` `adminvoice|igeorgeanton|<text>`), maybe `start_presentation` / `stop_presentation` (admin actions; mark as sensitive writes).
  - Do NOT expose `people_memory.txt` viewer handles/PII through the connector.
- [ ] Auth: API key (or OAuth) + dedicated test account; document read/write/sensitive classes, errors, rate limits.
- [ ] Host publicly over HTTPS (Meta cannot reach `127.0.0.1`): need a server or tunnel (cloudflared/ngrok or Anton Pictures host) — **decision needed from George**.
- [ ] platform.muse.ai/catalog: create/connect a **Meta Commerce Manager** catalog with the Blood Live products (Anton Suits, Dell Datacenter Evasion, YouTube Ad Punisher) — Muse uses it to match exact item/variant/price.
- [ ] Creator/station pages: every Blood Live install gets a public page (like a Facebook Page) for the creator's show, connected to their FB Page via Muse.
- [ ] Submission form on `platform.muse.ai/submissions`: connector overview, business verification, privacy policy + terms + support contacts, test credentials, demo. Requires work-email login.
- [ ] Test locally with MCP client/curl before submitting.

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
