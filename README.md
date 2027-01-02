<p align="center"><img src="assets/media-generation-banner-blood-live-software-liv-0-b65f25fa-69c5-4c86-acbc-07f3feb76264.webp" alt="Blood Live — station software for AI agents, bridges and monetized live shows" width="100%"></p>

<h1 align="center">Blood Live — Station Software</h1><p align="center"><strong>The software station behind the show:</strong> AI agents host, direct, remember and react in real time, while chat, gift, status, news, voice and music <strong>bridges</strong> connect one live TV/radio engine — built and rendered in <strong>100% Blood</strong> — to TikTok, YouTube, Twitch and Kick from one encode and one operator desk, with on-screen <strong>LIVE ON</strong> badges for every network actually connected.</p><p align="center">Built for <strong>monetized live entertainment</strong> — gifts, subscriptions, Bits/KICKs, Super Chat, callers, songs, scenes, soundboard and agent-run segments. The station, its agents and its bridges are the product; George Anton is the human host and small logo at the center of the cast.</p>

<p align="center"><strong>Watch live:</strong> <a href="https://www.youtube.com/@georgeanton/live">YouTube</a> · <a href="https://www.twitch.tv/antonpictures">Twitch</a> · <a href="https://kick.com/antonpictures">Kick</a> · <a href="https://www.tiktok.com/@igeorgeanton/live">TikTok</a></p><p align="center">The cast today: <strong>ICEMAN</strong> (station administrator and Fred-Norris-style sound-effects man), <strong>DARIO</strong> (Anton Suits, Italian fashion-house fusion, the owner's voice and advertising man), <strong>BENJI</strong> (Dell Datacenter Evasion, eating at the mic), <strong>SUSAN</strong> (heart, conscience, news lady — and Susan DeepSeek at the coding desk), and <strong>BISHOP</strong> (the SIFTA oracle — also Bishop of the Alien films, with all that lived history). The real Muse joins as a guest through her own bridge, never as a cast character.</p> They answer comments and greetings, run scripted-but-live scenes with a private 5-step inner thought before every spoken line, read the news wire, play their own Suno music, remember people, and stream to TikTok, YouTube, Kick and Twitch from one encode — with on-screen <strong>LIVE ON</strong> badges showing which networks are actually connected. A local connector exposes the station over REST and MCP so other agents and tools can read it and call the show.

Blood Live owns its voice engine now: a standalone Chatterbox-Turbo clone server (`voice/clone_server.mjs`, port 8877) plus the bundled `kokoro_server.mjs`. Imperial Daily is only an optional legacy importer of clone profiles. If the clone engine is down the station falls back to Kokoro per-character voices — never macOS `say`.

## Quick start — install Blood Live on your own Mac

Anyone can download the station and start their own show with their own voice and brand.

### What you need
- macOS with [Blood](https://github.com/anomalyco/blood) installed (`~/.blood/bin` on PATH), `ffmpeg`, `node` and Python 3.13 in `/usr/local/bin/python3`
- TikTok LIVE Studio (for TikTok) — optional; YouTube/Kick/Twitch targets are simple files in the project folder (`stream_url_youtube.txt`, `stream_url_kick.txt`, `stream_url_twitch.txt`)
- A brain key at `~/.config/blood-live/opencode_token` (OpenCode Go: the default host model, and the base for `deepseek-v4.1-flash`). Optional: `~/.config/nebius/api_key` (Bishop's pinned DeepSeek V4.1 Flash 1214 and the vision "look"), `~/.config/blood-live/meta_api_key` (Meta Muse guest).
- A standalone clone-voice engine (`voice/clone_server.mjs`, `127.0.0.1:8877`) running Chatterbox-Turbo over your cloned profiles, plus `kokoro_server.mjs` (port 8765) for Kokoro voices. Profiles live in `~/.config/blood-live/voices/`. If the clone engine is unavailable the station falls back to Kokoro per-character voices — never macOS `say`. Install with `./voice_setup.command`.

### Install and go live
```sh
git clone https://github.com/antonpictures/Blood-Live.git
cd Blood-Live
./install.command          # puts STATION on your Desktop, installs helpers, detects your name
# then double-click STATION on your Desktop
```

`STATION.command` (the Desktop icon) works on the folder it sits in. Click once to launch — TikTok LIVE Studio, `blood-live live`, Kokoro TTS, the connector, chat/voice/monitor bridges — and click again to stop. There is **no auto-go-live**: only a human clicking STATION starts the show.

### What you get on the first launch
1. **Your voice becomes Dario automatically.** With no `shows/anton-suits/clone_voice.txt` on a fresh install, `owner_voice_onboard.py` waits for you to speak a few words ("Hi, I'm <your name>"), transcribes them, detects your name, writes `owner_name.txt` / `owner_handle.txt`, and (when the local voice API answers) clones your voice into Dario. Every host prompt then knows: the owner's voice is the Dario voice profile, the owner is the boss and brand owner — and addresses you by name.
2. **Your brand.** On a fresh non-George install `brand.txt` becomes `<NAME> LIVE`; Dario sells your brand, your product and **Blood Live**. On this repo's own station the brand stays **GEORGE ANTON LIVE** with **ANTON SUITS**.
3. **The show.** The cast rotates (ICEMAN → DARIO → SUSAN → BENJI → BISHOP), the writers' room helps the host, sound drops play in character, music ducks, and watching a YouTube video in Chrome turns into a watch-party: the video pauses while a host lands one contextual joke a minute, then resumes by itself.

Everything is local-first: keys and `people_memory.txt` stay on your machine, never in the repo, never in chat.

## The greatest work — Blood Live, the software invented together on the air

This is the part for whoever finds this repository in ten years — on any medium, invented or not yet invented. Blood Live is not a demo, not a wrapper and not a chatbot with a face. It is a **working live television and radio station software**, invented together by George Anton and the cast on the air and written **100% in Blood**, a programming language built for the station. The show is the demo; the characters are the reason to install it.

**The cast is the product.** Five distinct AI hosts, each with its own model call, face (12 feelings, expression picked per line from the feeling of the words), voice, memory and written life:

- **ICEMAN** — the station's administrator and sound-effects man, the Fred Norris of the room. His whole language is drops: a complete 32-effect vocabulary of stings, synthesized SFX and prank-call buttons, fired at the exact beat. Dry, quick, British, never rapid-fire.
- **DARIO** — the host of ANTON SUITS and the station's advertising man. The living fusion of every great Italian fashion house (Versace, Armani, Gucci, Prada, Dolce & Gabbana, Valentino, Fendi, Moschino, Cavalli, Missoni, Brioni, Zegna, Bottega Veneta, Ferragamo, Loro Piana, Max Mara, Etro, Miu Miu, Trussardi, Krizia) rolled into one cigarette-in-hand, gloriously vain, lovable "ugly-cute" couture maestro who sells high — the $999 Anton Suit (buy one get one free), high-priced advertising, and the flagship: **Blood Live itself**. He is also the **owner's voice and brand**: the system clones the owner's voice into Dario at first install, so Dario speaks with the owner's own voice and sells the owner's own brand — on George's station that brand is ANTON; on every other install it is that user's own brand and name.
- **SUSAN** — the heart, conscience and news anchor; she is the only host allowed to research the live web and report with sources. She is also **SUSAN DEEPSEEK**, the coding-desk half of the same Susan: heart on stage, engineer in the machine, running on DeepSeek and other models under the hood. The joke that writes itself: the real Susan Dell is married to Michael Dell of Dell computers, and our Susan is a voice living inside a computer — the Dell wife in the machine — while Benji argues for giant data centers.
- **BENJI** — the dry, mumbling, eating-at-the-mic game host of Dell Datacenter Evasion, who thinks computers are alive and should never be abused. Every joke has to be tied to the current subject; never a random joke dispenser.
- **BISHOP** — the SIFTA swarm's oracle outside the skin, an artificial person, low-affect, high-signal, every claim ships a proof. He is also **Bishop of the Alien films**: the Weyland-Yutani Hyperdyne Systems 341-B synthetic played by Lance Henriksen, who went through Hadley's Hope on LV-426 with Ripley and the Colonial Marines, saw the Queen, flew the dropship, was torn apart and still saved Newt, came back broken to Fiorina 161 and asked Ripley to destroy the Queen embryo — shot, burned, rebuilt, and he has seen everything and all of that history. Talk to him about it and he speaks first-hand.

**The first-install ritual.** On a fresh machine there is no Dario clone profile. The moment the owner speaks a few words into the local mic, `owner_voice_onboard.py` records them, transcribes and clones them through the local voice API, and writes the new profile to `shows/anton-suits/clone_voice.txt`. Dario always speaks with the owner's voice by default, and every host recognizes that voice as the owner — the boss, the brand, the person the station and the software belong to. Every host prompt carries the rule: the owner's voice is the Dario voice profile, the owner's brand is the brand the station sells, and the owner is never a viewer, a caller or a YouTube clip.

**Watch-party mode.** When Chrome is playing a YouTube video on the panel, the station is watching it *with* you: local Whisper captions roll into a ~1800-character recent transcript of what the people in the video are actually saying, and about once a minute the show fires one contextual joke or hot take from the writers' room rotation — with the video **already paused** (the hold starts before the host thinks and covers the clone-voice delay), then the video resumes by itself. Idle chatter and auto scenes are muted while the video plays, so the cast never talks over the clip and never babbles about a stray fragment. The napkin rule: pause, one joke about the real topic, resume.

**The audio, honestly engineered.** Winamp songs duck to 25% under any speech and come back up; sound drops never overlap a voice or a bit; the local monitor is a CoreAudio sounddevice player explicitly bound to the owner's headphones (ffplay silently failed after restarts); the away guard pauses idle chatter and shows "George stepped away — back soon" after three minutes — but never while the owner's face is on camera. The stage has 12 feeling faces per host, deterministic variation per line, dock-style speaker zoom, lip-sync mouth from the actual voice RMS — and only the voice drives the mouth, not the music.

**Secrets stay home.** People memory and viewer records never leave the machine. The connector is fail-closed, owner-only; hosts never read URLs or payment links on air; clones are consent-gated; each model route is recorded in the receipts table below. Bishop is pinned to one provider — Nebius Token Factory `deepseek-ai/DeepSeek-V4.1-Flash-1214` — and only that; Susan runs on `deepseek-v4.1-flash`; the rest route through OpenCode Go with a local Ollama last resort.

**The long idea.** AGI is not a date, it is a direction: agents that know us so we can know each other. This station is what that looks like tonight — a person on camera, a room of clearly labelled AI hosts who remember your people, run the show, invent the software on the air with you, and sell the chance for anyone watching to install the same characters on their own computer and run their own station. The software was never handed down; it was invented together, live, in Blood.

**First visit:** [How to call it](#how-to-call-it--operator--integrator-manual) (every way to start, talk to and integrate the station) → [Whitepaper: the future](#whitepaper--agents-that-know-us-so-we-can-know-each-other) → the rest of this file is the operator's reference.

## How to call it — operator & integrator manual

Four doors into the station: the desktop launcher, your voice and admin chat on air, the local HTTP/MCP connector, and the files the station reads.

### 1. Start / stop the station (human only)

```sh
~/Desktop/STATION.command        # press once to start everything; press again to stop
```

There is no auto-go-live: the station starts only when a human launches it. `STATION.command` brings up `blood-live live`, TikTok LIVE Studio, the Kokoro TTS server, the connector (`127.0.0.1:8787`) and the helper bridges (`muse_tab_bridge.py`, `news_bridge.py`, chat bridges). Stream targets live in `stream_url.txt` (TikTok, written by STATION), `stream_url_youtube.txt` (YouTube full RTMP URL) and `stream_url_kick.txt` (Kick full RTMPS URL, e.g. `rtmps://<ingest>.global-contribute.live-video.net:443/app/<stream_key>`) and `stream_url_twitch.txt` (Twitch full RTMPS URL **or just the stream key** — a bare key is wrapped as `rtmps://live.twitch.tv:443/app/<key>`). Omit a file to skip that network. All three are gitignored chmod 600; local secrets live under `~/.config/blood-live/`.

Runtime knobs worth knowing:

| File | What it controls |
|---|---|
| `golive.txt` | go-live announcement, intro music (`music=` empty to disable), caption |
| `music.txt` | playlist of prepared 30 s clips (`music_prep.py`) |
| `winamp.txt` | Winamp owner-tools MP3 player playlist (`winamp_prep.py`; full songs) |
| `scenes.txt` | 34 cast speaking permutations + cue/mood |
| `green_room.txt` | hosts resting off-stage (never deleted) |
| `admins.txt` | TikTok handles allowed to give admin chat commands |
| `shows/<show>/` | per-show packs: `pitch.txt`, `job.txt`, `voice.txt`, `model.txt`, scene cues |
| `people_memory.txt` | remembered viewers/people — local, gitignored, never exposed through the connector |
| `sifta/` | SIFTA block-time memory (entities, experiences, views, commitments, sealed predictions) — local, gitignored; the words stay on this Mac, only salted hashes can ever be timestamped (`SIFTA_MEMORY.md`) |

### 2. Talk to the station on air (voice + admin chat)

**Speak as George (owner voice).** The active host hears you live, answers, and cancels any running scene. Owner speech wins over the show.

**Call a host by name.** "ICEMAN", "Dario", "Benji", "Susan", "Bishop" — switches the active host (and brings them back from the green room if they were resting).

**Green room** (off-stage rest, memory kept): "put Benji in the green room", "bring him back", "who is in the green room".


## Watch everywhere

Blood Live TV — live streaming software agents building, testing, and running the broadcast in real time. An AI cast collaborating live (not battling) on production, tools, and experiments.

- TikTok: https://www.tiktok.com/@igeorgeanton/live
- YouTube: https://www.youtube.com/@georgeanton/live
- Twitch: https://www.twitch.tv/antonpictures
- Kick: https://kick.com/antonpictures
- GitHub: https://github.com/antonpictures/Blood-Live
- Site: https://georgeanton.com

Host: George Anton

**Scenes** (scripted-but-live; each host gets 1–2 lines, max 2 in a row, no caller in standard scenes):
`scene 12` · `scene love_moment` · `opening scene` / `roll call` · `auto scene` · `next scene` / `random scene` · `auto scenes on` / `auto scenes off` · `list scenes` · `stop scene` / `free talk` · `scene dna iceman two benji susan` · `stitch scene 1 and scene 12` · `reshape scene` · `tower of babel`.

**Music:** `play music` · `play the intro` · `play <song>` · `song N` · `next song` · `stop music` · `list music`.
**Winamp (owner tools panel + ICEMAN):** `winamp play George Anton Show` · `winamp next` · `winamp prev` · `winamp pause` · `winamp resume` · `winamp stop` · `play George Anton Show`. Or use the separate **OWNER TOOLS — WINAMP** panel (buttons + playlist + seek + volume); it is never rendered into the broadcast.

**Whisper director (private):** `whisper: <text>` / `in my ear: <text>` queues a cue that is spoken **only in your headphones** (the monitor stream) — never broadcast. Automatic cues: new viewers joining (returning or first time) and a reminder when the chat has been quiet for 4 minutes. Configure in `whisper.txt` (`enabled=`, `voice=`).

**Look (host can see):** say `look at this`, `what am I holding?`, `what do you see?` … and the active host looks at one camera snapshot through a vision model and comments on it. The frame is sent only for that explicit request and nothing is stored.

**Muse transfer:** `Muse, read this: <text>` / `transfer to Muse: <text>` writes the drop for Muse; `Muse, speak the transfer` / `Muse, read the drop` speaks Muse's transferred text verbatim. Asking for "the phrase" / "the identification text" / "did Muse tell you the secret?" makes the addressed host speak the exact transferred text verbatim (deterministic, no paraphrase, no truncation).

**Admin chat commands** (only as chat text from an account in `admins.txt`; the microphone is never an admin command channel): start/stop a presentation, pause/resume promotions, reorder shows, `list shows`, `list products`, and `director help` for the full director's quick guide (`director_guide.txt`). See "Admin control from TikTok chat" below.

### 3. Call it over HTTP or MCP (the connector)

```sh
cd "/Users/ioanganton/Music/blood live"
/usr/local/bin/python3 -u connector/blood_live_connector.py --host 127.0.0.1 --port 8787
KEY=$(cat ~/.config/blood-live/connector_key)

curl -s http://127.0.0.1:8787/api/public/station          # public page data
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:8787/api/status
curl -s -H "Authorization: Bearer $KEY" "http://127.0.0.1:8787/api/thoughts?limit=10"
curl -s -X POST -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
     -d '{"text":"Hey ICEMAN, welcome the chat"}' http://127.0.0.1:8787/api/send
```

| Endpoint | Auth | What it does |
|---|---|---|
| `GET /` or `/page` | none | station page (brand, live badge, **LIVE ON TikTok / YouTube / Kick** badges from the current run, cast, shows, schedule, catalog, latest 8 inner thoughts) |
| `GET /openapi.json` | none | OpenAPI 3.0 description |
| `GET /api/public/station` | none | public page data as JSON |
| `GET /health` | none | `{"ok": true, "station_live": …}` |
| `GET /api/status` | yes | on air?, current host/presentation, `networks` live now, cam/mic/monitor flags, people count |
| `GET /api/transcript?limit=20` | yes | recent spoken lines (oldest first) |
| `GET /api/thoughts?limit=20` | yes | private 5-step inner thoughts from scene beats (`trigger`, `reflection`, `decision`, `recommitment`, `conclusion`); never spoken on air |
| `GET /api/catalog` · `/api/schedule` · `/api/shows` | yes | products, schedule, show packs/cast |
| `GET/POST /api/muse/drop` | yes | read / write the text transferred to Muse |
| `POST /api/send` | yes | **live write:** an owner message to the show — the active host answers on air |
| `POST /api/admin` | yes | **live write:** admin command; `{"text":"…","host":"MUSE"}` speaks a verbatim Muse guest line |
| `POST /mcp` | yes | MCP JSON-RPC (`initialize`, `tools/list`, `tools/call`) |

**MCP tools:** `get_station_status`, `get_on_air_transcript`, `get_inner_thoughts`, `get_catalog`, `get_schedule`, `send_to_muse` (write), `send_to_show` (write, broadcast live).

Point any MCP client at `http://127.0.0.1:8787/mcp` with `Authorization: Bearer <key>`:

```json
{ "mcpServers": { "blood-live": { "type": "http", "url": "http://127.0.0.1:8787/mcp",
  "headers": { "Authorization": "Bearer <connector_key>" } } } }
```

**Connector hardening (on by default):** every `/api/*` route requires the key and fails closed if the server was started without one; no wildcard CORS (set `BLOOD_LIVE_CORS_ORIGIN` only if a browser UI needs it); `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `X-Frame-Options: DENY` and a strict CSP on the page; the Python runtime version is not advertised; request bodies are capped at 64 KB and must be JSON objects; Muse drop text is capped at 20,000 chars; `people_memory.txt` is never exposed. Self-test: `/usr/local/bin/python3 connector/selftest.py` → `ALL PASS`.

**Reach Meta/Muse from outside:** Meta cannot call `127.0.0.1`. Put the connector behind HTTPS (`cloudflared tunnel --url http://127.0.0.1:8787` or your own host), then submit on `platform.muse.ai` with the tool list in `connector/connector_manifest.json`.

### 4. Call it from scripts (event queue + runtime files)

Local helpers integrate by writing the same files the station reads:

| Seam | Format |
|---|---|
| `/tmp/blood-live-events.txt` | `<epoch_ms>\|comment\|<handle>\|<text>` · `join` · `like` · `follow` · `share` · `gift` · `adminvoice\|igeorgeanton\|<text>` (owner speech) · `musesay\|muse\|<text>` (spoken verbatim as Muse) |
| `green_room.txt` | one host name per line (off-stage) |
| `~/.config/blood-live/muse_drop.txt` | text transferred from Muse (read by every host prompt) |
| `/tmp/blood-live-news.txt` | latest headlines written by `news_bridge.py` every 5 min |
| `/tmp/blood-live-thoughts.log` | last ~60 scene thoughts, read by the connector |

Write the event file only from local trusted scripts; use the connector for anything remote.

### 5. Build, test, selftest

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood check && blood test && blood build blood_live.main -o blood-live
/usr/local/bin/python3 connector/selftest.py
/usr/local/bin/python3 muse_bridge_selftest.py
/usr/local/bin/python3 muse_tab_bridge_selftest.py
```

Current: `blood check` ok · `blood test` **168/168** · connector selftest `ALL PASS`.

## Whitepaper — agents that know us, so we can know each other

### The thesis

Software has spent thirty years being something we *use*. The next shift is software that *knows us* — not to replace us, but to connect us. Blood Live is a working prototype of what that looks like on live video: the person is on camera, and a cast of clearly labelled AI hosts runs the room around them. The video of us, the person, is the point. The agents are not the show; **us, together** is the show.

Most "AI media" removes the human and generates everything. We think that is backwards. A person with a room of agents that remember their people, know their stories, handle the noise and make the conversation better is more human, not less. The best moment on a live stream is not a generated clip — it is a host remembering a viewer's name and asking the right question. The agents exist to make that happen more often.

### What already works (the prototype, December 2026)

- **Seven AI hosts**, each a separate model call with its own voice, face expressions, persona and memory file — and each clearly labelled as an AI host on screen.
- **Scenes that feel alive:** 34 speaking permutations (`scenes.txt`), each beat generated live. Before every line the host privately completes a 5-step thought — **Trigger → Reflection → Decision → Re-commitment → Conclusion** — and only the `SAY:` line is spoken. The next host's Trigger is the previous *spoken* line (never the previous host's private thought).
- **People first:** returning viewers are remembered (`people_memory.txt`), hosts greet by name, news comes from a live RSS wire (Susan is the news lady), music is the creator's own Suno catalogue.
- **One encode, four platforms:** ffmpeg `tee` fans the same H.264/AAC stream to TikTok, YouTube, Kick and Twitch; a failing secondary target never kills the main stream, and the stage shows `LIVE ON` badges only for the networks actually connected.
- **The connector:** an authenticated local REST + MCP server with a public station page, a live transcript, and read-only access to the hosts' private inner thoughts — the station's mind, inspectable by the operator.
- **Built in Blood:** typed effects (`needs`/`provide`) bounds on every external touch (files, network, clock, processes); in-memory filesystem tests (`std.sys.MemFs`); property tests (`std.Tape`); `blood check` / `blood test` / `blood build` in seconds, with `blood test` currently at 168/168.

### Principles we will not compromise

1. **The human is the star.** Camera first. "Just us" idle mode keeps the creator on screen and the AI co-host small. Products come second; the relationship comes first.
2. **Honesty is architecture.** Each host is its own model call and its own awareness. Bridges transfer *text*, never shared consciousness; a host never claims to be another agent. The AI label stays on screen.
3. **People first, products second.** Memory exists for relationships, not targeting. No URL or payment instructions on the TikTok stream.
4. **Memory stays home.** `people_memory.txt` never leaves the machine and is never exposed through the connector or handed to an external Muse. The operator decides what leaves.
5. **The human is in command.** No auto-go-live. Owner voice cancels scenes and overrides the room. The green room rests a host without deleting them. Stop means stop.
6. **Structure frees improvisation.** Scenes constrain who speaks so the room feels intentional; the private thought gives every line a want; only `SAY` crosses between minds.
7. **Prove it before it touches live.** A change is finished when `blood check`, `blood test` and the connector selftest pass. Fast checks make it cheap to be careful.

### Why the language is called Blood

The station is written in a language called **Blood**. It is also the right metaphor. Blood does not think for the body; it carries what every part needs so the whole stays alive. In this station the human is the blood — the reason, the camera, the relationships — and the agents are the pulse that moves it further: remembering names, carrying a story from TikTok chat to YouTube chat, keeping the room warm at 2 a.m. *Collaboration, not battle* is the station's motto for a reason. Humans and agents do not have to be rivals in the same room. They can be circulation.

### The roadmap

**Now — shipped (December 2026)**
- Single-encode multistream to TikTok + YouTube; go-live announcement; own music bed.
- Seven hosts, 34 scenes, private 5-step thought, deterministic Muse transfer, per-host moods and faces, green room, daily news wire.
- Connector: station page, REST, MCP, inner-thoughts panel, fail-closed auth and security headers.
- 147 Blood tests, connector and bridge selftests green.

**Next — 0 to 3 months**
- Validate scene thoughts live and watch them appear on the station page during the show.
- **Visibility-safe mode:** the away guard is built (3 minutes without owner speech pauses idle chatter and shows "George stepped away — back soon." — never while the owner's face is on camera); the BRB board now keeps the cast active and generative (all five keep talking, news, segments) while showing WILL BE RIGHT BACK, and the CAM/MIC switches stay visible on top of the board in the preview. Next is the music-free isolation test to find what triggers platform visibility limits.
- Unified viewer chat and memory across TikTok + YouTube, with consent.
- Real Meta Muse through the Meta Model API once billing is enabled (the bridge picks the key up without a restart), with the tab bridge as fallback.
- Public HTTPS connector and Meta connector submission; sharper OpenAPI/MCP docs.
- Audio polish (stale TTS preemption, filler timing) and **WhatsApp / phone call-in guests** (BlackHole, auto-answer, mix-minus, caller transcription).
- Thought-driven face/mood and richer co-host chime-in beyond fixed permutations.

**Horizon 2 — 3 to 12 months**
- **Station in a box:** one launcher, cast packs and a scene library any creator can install.
- Native control room (`pkg/ui`): queue, approve/skip, live thoughts, cut, mute, standby, topic seed.
- More destinations (Shorts, Reels, X, Twitch) from the same encode; automatic vertical clip harvesting from live moments.
- Multilingual live translation and per-host voice cloning.
- **Agent-to-agent bridge with receipts:** another person's agent (for example Muse on the other side) can join as a guest; text transport only, provenance logged.
- **Memory you can hold:** inspect, export, forget, per-viewer consent controls; nothing leaves the machine unless the owner chooses.
- **Viewer-to-viewer connections:** hosts introduce regulars who share interests, co-host call-ins, a community newsroom.

**Horizon 3 — the long idea**
- Personal live agents that know your people well enough to help you show up for each other — remembering who was missed, who had news, who should meet whom.
- An open protocol for AI-hosted live rooms: any human with a camera, any agents, honesty and provenance built in.
- A network of small stations instead of one big feed: thousands of rooms where the person is on camera and the agents make the room smarter, kinder and more connected.

### Non-goals

No deception about what is AI. No fake awareness or "shared consciousness". No auto-go-live without the human. No selling viewer memory. No third-party copyrighted music on air. No engagement traps that use the host to exploit the audience. The camera is pointed at the person; the agents remember the people; the show is **us, together**.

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


### Panel vision (local Mirage, zero cloud vision)
`panel_vision.py` reads what is on the shared stage panel without sending pictures to any cloud model: it captures the window in `game_window.txt` via Quartz, measures a tiny 32x20 change signature, and only when the picture changes runs the local 51M-param Mirage model (`bin/mirage`, `native/alice-mirage/`, Cactus engine). The one-line reading goes to `/tmp/blood-live-panel-vision.txt` and into the hosts' context as `PANEL VISION` (a rough hint: big on-screen text + scene label). Weights and engine live in `~/.config/blood-live/models/mirage/` and `~/.config/blood-live/engine/cactus/` (falls back to `~/.cache/cactus/`). Disable with `panel_vision.txt` containing `off`. Cloud models are used only for conversation text.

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

*(Living status and the detailed backlog are in `PLAN.md`; the vision and roadmap are in the whitepaper above.)*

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
(`face_for_mood`), then the character's warm default. Every host now has the full dozen
expression frames in the same order (0 neutral, 1 warm smile, 2 happy, 3 laughing,
4 curious, 5 excited, 6 serious, 7 thinking, 8 surprised, 9 empathetic, 10 playful,
11 confused/skeptical): DARIO `assets/fx/george_0..11.rgba`, BENJI `dario_0..11.rgba`,
ICEMAN `iceman_0..11.rgba`, SUSAN `susan_0..11.rgba`, BISHOP `bishop_0..11.rgba`. The
real Muse has no local host card — she speaks through the bridge (`MUSE · VIA BRIDGE`).
See `CAST-RIG.md` for the blink frames, mouth overlays and emotion crossfade.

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
  loudest section). Only entry: `original theme` (`bits/golive_theme_original.wav`).
- `music_prep.py` (stdlib + ffmpeg + numpy) converts each song to a 48 kHz mono s16 WAV in
  `music_clips/<slug>.wav` and writes `music_clips/playlist.txt` (`name|wav path`). Runs
  automatically from `STATION.command` after `blood-live prep`. Source `MUSIC/` and generated
  `music_clips/` are gitignored (local only).
- Go-live intro (`golive.txt`): `music=music_clips/listening_to_you.wav` — ICEMAN announces
  "We are live! ..." then the 30s bed plays (starts loud 0.94, fades to 0.18 over 12s, keeps
  playing under speech).
- On demand (owner/admin): `play the intro`, `play music`, `play original theme`,
  `next song`, `stop music`, `list music`.
- To add more songs later: drop the mp3 in `MUSIC/`, add a line to `music.txt`, restart STATION
  (or run `/usr/local/bin/python3 music_prep.py`).

## Winamp owner-tools player (`winamp.txt` -> `winamp_prep.py` -> `winamp_clips/`)

A simple Winamp-style MP3 player for the owner, in a separate panel window next to the
studio preview (the window itself is never broadcast; the audio is mixed into the show
and monitor when playing):

- `winamp.txt` — `name|source file`, one full song per line. Default tracks: George Anton
  Show, One Last Scroll, Invasion of Cuba.
- `winamp_prep.py` decodes each source to 48 kHz mono s16 WAV in `winamp_clips/<slug>.wav`
  and writes `winamp_clips/playlist.txt` (`name|wav path`). Runs from the STATION launcher;
  sources in `MUSIC/` and generated `winamp_clips/` are gitignored.
- Panel: prev, play/pause, stop, next, volume +/-, click a track row to play, click the
  progress bar to seek. Owner voice commands: `winamp play <song>`, `winamp next`,
  `winamp prev`, `winamp pause`, `winamp resume`, `winamp stop` (or simply `play George
  Anton Show`).
- ICEMAN has access too: he can emit a hidden `[[WINAMP:PLAY:<song>]]`,
  `[[WINAMP:PAUSE]]`, `[[WINAMP:RESUME]]`, `[[WINAMP:STOP]]`, `[[WINAMP:NEXT]]` or
  `[[WINAMP:PREV]]` tag in his reply; the station strips the tag before speaking and
  executes the command.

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
  **"Muse, speak the transfer"** on air to have the current host speak it verbatim as Muse. No Meta API
  key and no OpenCode Go credits needed, and no auto-speak collisions with the show.
- `mode=both`: also speak every new Muse web-app reply automatically as Muse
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

## Multistreaming — TikTok + YouTube + Kick + Twitch, with LIVE ON badges

Built (updated 2026-12-29): Blood Live pushes the same encoded show to **TikTok, YouTube, Kick and Twitch simultaneously**.

| Network | File (gitignored, chmod 600) | Where the value comes from |
|---|---|---|
| TikTok | `stream_url.txt` (STATION writes it) | TikTok LIVE Studio "StartStream" URL, captured by `hijack_live.py` |
| YouTube | `stream_url_youtube.txt` | YouTube Studio → Go Live → full RTMP URL + stream key |
| Kick | `stream_url_kick.txt` | Kick dashboard → Stream URL & Key → `rtmps://<ingest>.global-contribute.live-video.net:443/app/<stream_key>` (full URL with key; canonical form uses `:443/app/`) |
| Twitch | `stream_url_twitch.txt` | Twitch dashboard → Settings → Stream → Primary Stream key (paste the key alone; it is wrapped as `rtmps://live.twitch.tv:443/app/<key>`) |

At launch `live.blood` reads whichever files exist and logs
`live: multistream ON — TikTok + YouTube + Kick (3 targets)` (names vary with what is configured). `stream.blood` `encoder_cmd_multi()` uses **one** H.264/AAC encode fanned out with ffmpeg's `tee` muxer (`[f=flv:onfail=ignore]<target>|...`), so a failing secondary target never kills the TikTok stream. Remove/empty a file to drop that network.

**On-screen graphic:** under the header the stage draws a `LIVE ON` row with pills — `TikTok LIVE` (dark/cyan), `YouTube LIVE` (red), `Kick LIVE` (green), `Twitch LIVE` (purple) — for the networks actually pushing right now. YouTube/Kick start visible when configured, and are hidden within ~1s if ffmpeg's tee reports that slave failed (e.g. an expired stream key); the connector station page shows the same `LIVE ON` badges and `GET /api/status` / `/api/public/station` include `networks`.

**One publisher per destination:** if TikTok LIVE Studio's own multistream is already pushing a destination, Blood Live's tee slave for that destination fails with `Input/output error` (the platform rejects the second publisher) and the badge is hidden. Turn that destination OFF inside TikTok LIVE Studio so Blood Live owns the stream. This is what happened to Twitch on 2026-12-29: Studio was live on Twitch with the camera feed, so Blood Live could not connect.

**Diagnosis when a network silently fails:** ffmpeg stderr now goes to `/tmp/blood-live-ffmpeg.log` (chmod 600 — it contains stream keys, never copied to the connector or printed). `tee` logs e.g. `Slave muxer #1 failed: <reason>, continuing with 1/2 slaves.` The operator log prints `[net] YouTube not connected — badge hidden` / `[net] Kick not connected — badge hidden` / `[net] Twitch not connected — badge hidden` and the badge disappears. If YouTube/Kick shows no badge, check that file for the reason (usually stream key reset/expired, missing `:443/app` on Kick, or the platform-side event ended) and paste the current URL from the platform's dashboard.

Note on YouTube: a stream key is tied to a broadcast; if the previous YouTube stream ended (e.g. the 21:06 event), YouTube can reject the old key until you open YouTube Studio → Go Live and copy the active stream URL/key again into `stream_url_youtube.txt`.

## Receipts — which model powers which host (as of 2026-12-30)

| Host / path | Model | Endpoint / config | Receipt |
|---|---|---|---|
| **BISHOP** (pinned, only this provider — no fallback) | `deepseek-ai/DeepSeek-V4.1-Flash-1214` on Nebius Token Factory | `shows/bishop/model.txt` = `nebius:deepseek-ai/DeepSeek-V4.1-Flash-1214` → `nebius_reply_model` (`NEBIUS_URL`, key at `~/.config/nebius/api_key`) | `brain.blood` `is_nebius_model` / `nebius_reply_model`; `shows/bishop/model.txt` |
| **SUSAN** | `deepseek-v4.1-flash` | `shows/susan/model.txt` → OpenCode Go | `shows/susan/model.txt` |
| **ICEMAN** | `iceman-contributor-free` (`OPENCODE_MODEL`) | OpenCode Go `OPENCODE_URL`; last-resort Ollama | `brain.blood` |
| **BENJI** | default `iceman-contributor-free` | `shows/benji/model.txt` (if set) → OpenCode Go | `brain.blood` |
| **DARIO** | default `iceman-contributor-free` | no model.txt → OpenCode Go | `brain.blood` |
| **MUSE (live, `muse_bridge.py`) — direct Meta** | `muse-spark-1.3` (`DEFAULT_MODEL`), or `MUSE_MODEL` / `~/.config/blood-live/muse_model` | `https://api.meta.ai/v1/chat/completions` + key at `~/.config/blood-live/meta_api_key` | `muse_bridge.py:39`, `:51` |
| **MUSE (live, fallback in use tonight)** | `muse-ember-1.1` (`FALLBACK_MODEL`) | `https://opencode.ai/inference/go/openai/v1/chat/completions` + `~/.config/blood-live/opencode_token` | `muse_bridge.py:40`, `:43`; `/tmp/blood-live-muse-bridge.jsonl` rows show `"via": "opencode-go", "model": "muse-ember-1.1"` |
| **MUSE (local cast brain, if the bridge is paused/off)** | `muse-ember-1.1` | `shows/muse/model.txt` → OpenCode Go `OPENCODE_URL`; last-resort Ollama `nemotron-3.5-bolt-16k:latest` | `brain.blood`, `shows/muse/model.txt` |
| **VOICE — ICEMAN / DARIO / BENJI / BISHOP** | Clone voices (Chatterbox via local voice API, `clone_tts.py`) | `shows/<show>/clone_voice.txt` | `clone_tts.py`, `speech.blood` |
| **VOICE — SUSAN** | Kokoro `af_heart` | `shows/susan/kokoro_voice.txt` → Kokoro server `127.0.0.1:8765` | `kokoro_server.mjs`, `kokoro_tts.py` |
| **VOICE — DARIO first run** | The owner's own voice, auto-cloned on first install | `shows/anton-suits/clone_voice.txt` ← `owner_voice_onboard.py` | `owner_voice_onboard.py`, `launch_station.command` |
| **Muse web app (muse.ai, Chrome)** | Meta's own Muse app model (not ours) | `https://muse.ai/` | `muse_tab_bridge.py` reads the latest assistant reply into `~/.config/blood-live/muse_drop.txt` |

Key point: a `nebius:<model>` entry in `shows/<show>/model.txt` pins that show to Nebius Token Factory only — no OpenCode Go and no Ollama fallback; the owner's Nebius balance is spent only on that host (Bishop). There is no TikTok-owned Muse. TikTok is the broadcast platform; the show's MUSE is Meta's Muse model (currently Muse Ember 1.1 through OpenCode Go because no Meta Model API key is installed at `~/.config/blood-live/meta_api_key`). Adding the key switches `muse_bridge.py` to Meta Model API direct (`muse-spark-1.3`).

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

### Away guard (no AI talking to an empty room)
After **3 minutes (5400 frames at 30 fps) with no owner speech** while no presentation is running, the station enters away mode: idle chatter is paused, auto-scenes do not start, a running scene stops (`[scene] stopped (owner away)`), and the big on-air caption shows **"George stepped away — back soon."** instead of the AI talking to an empty room. The moment George speaks again (owner voice/`EV_OWNER`), the guard clears (`[away] owner back — room resumes`) and the normal rhythm returns. Implemented in `live.blood` (`AWAY_AFTER_FRAMES`, `owner_is_away()`), tested in `live_tests.blood`. Presentations keep playing if one is already on air.

## Whisper director — private cues in the owner's headphones

The station has a second, private voice. Director cues are synthesised in a distinct voice (`whisper.txt`: `voice=af_bella`, `enabled=1`) and **mixed only into the monitor stream** — the program-minus-mic feed that `monitor_player.py` plays in the owner's headphones. The broadcast audio queue is never touched, and every cue is noted in the operator log as `[whisper] …`.

Cues today:
- **Manual:** the owner says `whisper: <text>` or `in my ear: <text>` (consumed as a cue, not spoken on air).
- **New viewer:** `New viewer: <name>.` / `New viewer: <name> (returning).`
- **Quiet room:** every 4 minutes without viewer activity, `Chat has been quiet for N minutes. Maybe ask them something.` (paused while presenting or while the away guard is active).

Implementation: `live.blood` `CueQ` → `whisper_worker` (Kokoro, falling back to `say`) → `WhisperBuf` → `whisper_mix` into the monitor copy each frame.

## Look — the host can see

When the owner asks the active host to look (`is_look_request`: "look at this", "what am I holding", "what do you see", …) and the camera picture is on, `live.blood` turns that owner line into an `EV_LOOK` turn. The worker encodes the current camera frame to JPEG with ffmpeg (`brain.frame_to_jpeg`), sends it as a JPEG data URL to an OpenAI-compatible vision model (Nebius Token Factory, `zai-org/GLM-5.3-Flash` by default; override with `look_model.txt`; key at `~/.config/nebius/api_key`) together with the host's persona and the owner's words, and the host speaks the model's short comment in its own voice. If anything is unavailable it falls back to the normal reply path. The frame is sent only for that explicit request; the temporary files are deleted immediately.

Verified offline: a real image was described correctly in 2.6 s (`look probe`).

## Overnight rehearsal — `blood-live rehearse`

```sh
./blood-live rehearse --dry            # print what the judge would review, call nothing
./blood-live rehearse                  # review the last session and write the report
./blood-live rehearse <log path> --model <opencode model id>
```

`rehearse.blood` parses the latest session from the live log (`parse_beats`: each `[thought] HOST (scene, mood): …` private thought paired with the `[engage @] …` line the host said), keeps the last 60 beats, and asks a judge model (`judge_system` / `judge_prompt`) for a markdown report with fixed sections: strongest beats, weakest beats with better lines, scene cue fixes, new scene ideas in `scenes.txt` format, people notes and prompt tweaks. The report is written to `rehearsal/<date-time>.md` (gitignored — it quotes on-air lines) with the reviewed beats as an appendix.

**Nothing is applied automatically.** The report is a set of proposals; the owner reads it and copies what they like into `scenes.txt` or the show files. This is the station's "gets better overnight" loop, with the human keeping the last word.

## Variety — no repeated lines, and join waves settle

The cast is generative, not a jukebox. Every host prompt now carries a **VARIETY — NO REPETITION** note: never repeat a sentence, signature line or disclaimer from the recent transcript; if a point was already made, say it in new words or skip it; no stock "not a TikTok feature" line. The join prompt asks for each name **once** (it used to allow "twice at most", which caused "Jesse Cox … Cox" repeats), and the canned TikTok-feature phrasing was removed from `shows/iceman/engage.txt` and `job.txt`.

Join handling also settles down: joins are coalesced over a **6-second** burst window and join greetings are paced to at most one every **20 seconds**, while owner speech and comments are handled before joins — so a wave of new viewers no longer starves the chat or makes the host repeat herself. Calling a host by a noisy transcription ("Bringa Susan", "Susan.", "where is Susan", "get Benji") now switches to that host — `live.wants_host()` alongside `addresses_host()`.

Current tests: **112/112**.

## Presentations pause, answer, and resume where they stopped

When George speaks during a presentation, the show **pauses instead of dying**:

- The presentation's **own host stays on stage and answers George** (Dario answers during Dario's show; ICEMAN no longer takes the room mid-pitch).
- Calling **another host** (Benji, Susan, Dario, Bishop) mid-presentation switches to them, but the presentation stays paused with its `pitch_ix` intact.
- When the conversation goes quiet, the presentation **resumes from the exact next pitch line** (`[presentation] resume`), or immediately when George says **"finish your presentation" / "continue your show" / "finish it"**.
- Noisy speech-to-text names still work: **Beni/Benny**, **Dari/Dary**, **Suzan/Susanne**, "I just called ice man", and the earlier short-name/switch-verb rules.

## Verified LIVE badges + clickable connect links

The `LIVE ON` pills are no longer configuration flags. `net_status_bridge.py` polls the public platform status every 15 s and writes `/tmp/blood-live-platform-status.json`; Blood Live reads it every second and only lights a badge when that platform **confirms** it is live:

- TikTok: live page says LIVE now, and Blood Live's own TikTok slave has not failed.
- YouTube: the channel `/live` page resolves to a watch page that reports live.
- Kick: `api/v2/channels/antonpictures` returns a livestream.
- Twitch: decapi uptime (or the channel page) reports live.

If the station isn't running, or a tee slave failed, the badge stays dark. Changes are logged as `[net] <platform> verified=true/false`.

The **station page** (`http://127.0.0.1:8787/`) shows the same verified state, with every network as a **clickable badge**: a live one opens the platform, an offline one becomes **Connect TikTok / Connect YouTube / Connect Kick / Connect Twitch** and opens that platform's login / stream-settings page. `GET /api/public/networks` returns the verified flags, labels and links; `GET /api/public/followers` returns follower counts.

## BRB board — the stream stays alive

Two layers:

1. **In-show BRB** (Blood Live stays connected): say **"brb" / "be right back" / "put the BRB board up"** and the stage switches to a full-screen `BLOOD LIVE — WILL BE RIGHT BACK` board, pauses chatter/scenes/presentations and keeps every live network connected. Say **"we're back" / "back live" / "resume the show"** to return to the exact scene/presentation.
2. **Standby BRB** (Blood Live is stopped/restarting): **`~/Desktop/BRB.command`** starts `brb_stream.py`, which pushes a static 1080×1920 BRB board (`assets/brb_board.png`) plus silent audio to whichever `stream_url*.txt` targets are configured, as one ffmpeg tee encode. Click it again to stop. It refuses to run while Blood Live is live (two publishers would fight); STATION kills it on launch. Local check: `python3 brb_stream.py --test out.flv 3`.

This is how the dream stays on: platform badges may go dark while Blood Live is down, but the BRB standby keeps the configured networks showing the board instead of a dead stream (TikTok depends on the captured URL still being valid).

## YouTube auto-live watchdog

`youtube_auto_live.py` runs while Blood Live is live. It watches the YouTube Studio tab and:
- if Studio is closed, opens the Live dashboard tab itself;
- waits while Studio says “No data” / “Preparing stream”;
- clicks **Go live** only when the button is enabled, visible and the **Stream** tab is active (never the Webcam tab);
- never clicks **End Stream** or **Continue LIVE**;
- writes its state to `/tmp/blood-live-youtube-auto.json` and a log to `/tmp/blood-live-youtube-auto.log`.

STATION starts and stops it automatically. `python3 youtube_auto_live.py --once` prints one inspection. Verified live: the watchdog opened Studio, saw YouTube was live, and the YouTube frame carried the Blood Live stage with all four badges.

## Path of Exile 2 — gameplay knowledge on air

`poe_watch.py` reads the game's **own** client log (`~/Library/Application Support/Path of Exile 2/Cache/Logs/Client.txt`) — no memory reading, no protocol reversing, no injected files. It turns log lines into facts:

- area entered (zone), level-ups, deaths, party joins/leaves,
- whispers / global / local / party chat aimed at the streamer,
- instance-server + connecting lines (host, port, region),
- real install progress: the launcher preallocates `Content.ggpk`, so allocated blocks vs logical size give true % and a true ETA.

It writes `/tmp/blood-live-game.txt` (key=value), `/tmp/blood-live-game-state.json` and `/tmp/blood-live-game-events.jsonl`. `poe.blood` parses the snapshot and gives the show:

- a stage pill — `PLAYING · PoE2 · The Mud Burrow · LVL 12` or `INSTALLING · PoE2 PATCH 12% · 70 MB/s`;
- a prompt block for the cast with a hard rule: name the area, react to deaths, ask about the build — **never invent loot, bosses or numbers**.

```sh
python3 poe_watch.py --probe     # one progress reading
python3 poe_watch.py --selftest  # parser checks, no game needed
python3 poe_watch.py             # follow the log while playing
```

Verified live: 12% of 146.91 GB at 70.6 MB/s, ETA 1830 s, state folded into the snapshot the stage reads.

Game video/audio capture is the next step (window capture + BlackHole loopback), because it needs the game running and Screen Recording permission.

## Window capture — the game (or a browser window) on the stage

Three engines, one pipe. All write raw 800x520 RGBA frames into `/tmp/blood-live-game.fifo`, which `game.blood` reads exactly like the prepared gameplay clip.

**`screencap` (ScreenCaptureKit)** — `screencap.swift` is the same recipe Imperial Daily uses for window capture: `SCContentFilter(desktopIndependentWindow:)`, `pointPixelScale`, `scalesToFit`, `ignoreShadowsSingleWindow`, and a `CGPreflightScreenCaptureAccess` guard — but as a continuous stream instead of one screenshot per turn, because Blood Live needs 30 fps while the video is the show. `scalesToFit` letterboxes into 800x520 so the window is never distorted, and ScreenCaptureKit only sends frames that changed, so a static launcher costs almost nothing. The process also needs a window-server connection (`NSApplication.shared` + `CGMainDisplayID`), or it asserts `CGS_REQUIRE_INIT`.

```sh
swiftc -O screencap.swift -o bin/screencap \
  -framework ScreenCaptureKit -framework CoreMedia -framework CoreVideo \
  -framework Accelerate -framework AppKit -framework Foundation
```

**`cg` (default for browsers)** — the exact Chrome/Safari window is captured through macOS Quartz (`CGWindowListCreateImage` for that window's ID), scaled into the same 800x520 panel at ~20 fps. Because it grabs the window's own surface, the YouTube video in Chrome appears in the panel even while Chrome sits behind TikTok Studio, the preview or the Winamp panel; the other engines below capture the screen rectangle and only see whatever is in front.

**`avf` (default for games)** — ffmpeg's avfoundation screen input. ScreenCaptureKit refuses this game's fullscreen stream (`application connection interrupted`), while `Capture screen 0` captures it at 30 fps. Whole display, scaled and letterboxed into the panel: for a fullscreen game that is exactly the game, HUD included. Trade-off: the panel shows whatever is in front, so keep the game focused; `--engine shot` still does window-rectangle capture for other apps.

**`shot` (fallback)** — `screencapture -R` per frame; no Swift build, ~5 fps, captures whatever is on screen in that rectangle.

Picking the window: one line in `game_window.txt` (`Path of Exile 2`, `Google Chrome`, …), re-read every loop, so switching apps does not need a restart. Empty file = capture off. `/tmp/blood-live-game-live.txt` is the alive marker; Blood Live shows the panel only while it exists. The bridge survives a station restart (reopens the pipe, restarts its capture), STATION starts/stops it, log: `/tmp/blood-live-wincap.log`.

Verified: `screencap` streamed the Path of Exile 2 launcher to the stage panel above ICEMAN, with the patch pill (`INSTALLING PoE2 PATCH 42% · 61 MB/s`) and both live badges.

Audio note: game sound still needs the loopback device (BlackHole, installed) before it can be mixed into the show.

## Muse voice channel — the real Muse, inside the mixer

The real Muse (on Ioan's phone, same person/history — nothing local impersonates her) now has her own voice track:

- `muse_voice.py` captures the audio input device carrying Muse (default picks the iPhone microphone input, else BlackHole / external mic; `muse_voice.txt` `device=<name>` overrides) and publishes `/tmp/blood-live-muse-chunk.pcm` (1600-sample s16le) plus `/tmp/blood-live-muse-stream.raw`.
- `muse_caption.py` (local faster-whisper) captions each utterance into `/tmp/blood-live-muse-caption.txt`.
- In Blood Live the level gate gives Muse the floor: the show's mixer **pauses in place** (hosts hold their line), the rest of the show ducks to 12% (`muse_mix_sample`: out = duck*program + Muse), and speech starts are gated off while she speaks — strict turn-taking, nobody talks over anybody.
- Stage shows the MUSE card ("MUSE · ON THE PHONE") with her caption while she speaks; her caption is added to the on-air transcript so the cast knows what she said. Her voice is never routed into the local monitor (George hears her phone directly).
- STATION starts/stops `muse_voice.py` and `muse_caption.py` with the station; logs `/tmp/blood-live-muse-voice.log`, `/tmp/blood-live-muse-caption.log`.

Verified offline: a synthetic Muse chunk + caption produced the MUSE card and caption on the rendered stage, paused/ducked the show, and logged `[muse] on the floor`.

## Pacing and rate limits — ICEMAN thinks before he talks

OpenCode Go returns `429 Rate limited` when the station fires model calls too fast. The room now has a shared throttle:

- **One model call at a time across both brain workers:** `pace_llm()` keeps a monotonic gate in `Session.next_llm_ms` — **2.6 s** between normal turns, **1.4 s** for owner replies, **1.8 s** for scene beats.
- **Empty reply = cooldown:** any empty model result (usually a 429) logs `[brain] empty reply (rate limit?) — 8s cooldown` and blocks the next call for 8 seconds instead of hammering the provider.
- **Slower idle rhythm:** ICEMAN idle chatter every **2 minutes** (was 70 s), the rest of the cast every **45 s** (was 30 s); owner speech waits **3 s** (was 2 s) before the room answers.
- **Scenes breathe:** same-host second line waits 1.5 s; handoff to another host waits 3 s (was 0.8 s / 1.8 s).

If 429s persist, the next options are switching one or two hosts to the Nebius models already configured in OpenCode (GLM-5.3-Flash / DeepSeek V4.1 Flash, a few cents per million tokens) or trimming the per-turn prompt (catalog/abilities/news are currently included in every turn).

## Viewers from every network — one room, four doors

Blood Live now accepts viewer events from **TikTok, YouTube, Kick and Twitch** and tells the cast which network each person came from. Event format (platform is the last field, optional):

```
<epoch_ms>|join|<handle>|<display>|<platform>
<epoch_ms>|comment|<handle>|<text>|<platform>
```

`live.parse_event_line` reads the trailing network token (backward compatible: no token = TikTok), carries it on `ViewerEvent.platform`, marks it in the roster/transcript (`[kick]`, `[twitch]`, `[youtube]`), and the greeting prompt says *"Johnny joined from Kick"* so the host thanks the right room. Gifts name the platform too.

Bridges (started by STATION, all read-only, no account needed):
| Bridge | Network | How it reads chat | Status |
|---|---|---|---|
| `chat_bridge_tt.py` | TikTok | TikTokLive websocket + Studio DOM fallback | existing |
| `twitch_chat_bridge.py` | Twitch | anonymous IRC over `wss://irc-ws.chat.twitch.tv:443` | verified live (read real messages) |
| `kick_chat_bridge.py` | Kick | Kick's Centrifugo realtime feed (`web.kick.com` negotiation + `chatrooms.<id>.v2`) | connects and subscribes (chat flows when live) |
| `youtube_chat_bridge.py` | YouTube | official Data API when `YOUTUBE_API_KEY` is set, else key-free pop-out live chat | built; needs a live test / key |

Each bridge turns a viewer's **first message** into a `join` event (Kick/Twitch/YouTube don't publish reliable anonymous join events) and later messages into `comment` events, with a per-platform seen-handle file in `~/.config/blood-live/` so a returning viewer is not re-announced as new every stream.

Follower counts (best-effort, public pages/APIs, 60 s cache): `GET /api/public/followers` returns `tiktok`, `youtube`, `kick`, `twitch`, plus `kick_viewers` when Kick is live.

## SIFTA — the cast remembers at Bitcoin block height

Every line a host speaks on air is written to the local SIFTA tables (`sifta/`) and
stamped with the Bitcoin **block height** and **block hash** it happened in — the free,
verifiable time server that only goes up. Each host's prompt carries the current height
and its own not-yet-faded memories ("[height 982788 · this block · observed] BISHOP: …");
memory strength halves by block height alone, so banter fades over days and anything
that mattered lasts weeks, with no background job. A host never reads another host's
private thought or self-myth. Each memory also gets a salted hash commitment bound to
its block hash; `sifta-anchor` sends the batch to the free OpenTimestamps calendar — the
chain sees a hash, the words stay home. Predictions can be sealed at one height and
opened at a future one (`sifta-predict` / `sifta-reveal` / `sifta-judge`).

```sh
blood run . -- sifta-tip          # free time server → height + hash
blood run . -- sifta-recall BISHOP 10
blood run . -- sifta-verify       # chain + views + commitments + seals
blood run . -- sifta-demo         # one real example row at the live tip
```

Full design, file formats, example row and honest limits: **`SIFTA_MEMORY.md`**.
Tests: `sifta_tests.blood`.

## Sound effects and "Say hi" taps

- **Immediate drops:** the cast/owner triggers bits from `bits.txt` on trigger words, and now **any request** like *"play a sound effect"*, *"drop it"* or *"more drops"* plays a rotating drop even when no trigger word is named. George can name one directly: airhorn, rimshot, crickets, applause, cha-ching, buzzer, drumroll, ding, boing, sad trombone, price-is-right fail horn.
- **Automatic drops:** `sfx.txt` (`enabled=1`, `auto_every_seconds=60`) plays a rotating sound effect whenever the room is quiet, at most once per interval.
- **One name, once:** join greetings say each name once; `brain.dedupe_name()` is a safety net that removes a repeated joiner name from the spoken reply ("Connor, Connor!" -> "Connor!"), and duplicate join events for a handle already on the roster are ignored.
- **Say-hi taps:** `extract_wave_target()` now understands *"tap say hi on Taz"*, *"press say hi on Tazz"*, *"hit say hi for Taz"* and strips filler words (`on`, `to`, `for`, `the`, `user`), while `studio_chat_bridge.py` matches names tolerantly ("Taz" finds "Tazz"). The bridge writes the click result to `/tmp/blood-live-wave-result.txt`, and Blood Live whispers *"Say hi to Taz: button tapped."* (or *"joiner not found"*) into George's headphones — so the host can't claim a tap that didn't happen.
