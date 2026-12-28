# Blood Live — Programming Log

The TV-station line-up. One row per block in the broadcast loop.
`shows/<folder>/` is the self-contained pack for that block. Every row whose Status is
`LIVE` / `ON AIR` plays in slot order and then loops back to slot 1
(`STATION` writes `schedule.txt` from this sheet; `blood-live use <folder>` still switches a single-show fallback).

| Slot | Block | Type | Host | Show folder | On air | Screen / CTA | Status | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | **Dell Datacenter Evasion** | Product | Dario | `dell-datacenter-evasion` | GEORGE ANTON LIVE | gameplay clip + black pill `DELL DATACENTER EVASION · by Anton Pictures` | **LIVE** | **TikTok-safe**: no link, no Cash App, no payment instructions. 27-line looping game pitch; chat, joins, likes and gifts interrupt and the host interacts. Pitch voice: Kokoro `am_michael` (male US) in `shows/dell-datacenter-evasion/clips/`; live replies Daniel (UK). Paid $1 version archived in `shows/dell-datacenter-evasion/paid-offer/`. |
| 2 | **Anton Suits** | Product | George | `anton-suits` | ANTON SUITS | George in tux + black pill `$999 · Buy 1 Get 1 Free · till New Year` | **LIVE** | **TikTok-safe**: no link, no Cash App, no QR on air. $999 brand-new regular classic suit with Anton label; buy one get one free till New Year; if it doesn't fit, send it back and swap the size. Pitch voice: **cloned George** (Chatterbox) in `shows/anton-suits/clips/`; live replies Daniel (UK). Paid version + QR archived in `shows/anton-suits/paid-offer/`. |
| 3 | **BTC Announcement** | Commentary | Dario | `btc-announcement` | GEORGE ANTON LIVE | Bitcoin / SBF photo cards | **ON DEMAND** | Not auto-played — start it with `start the presentation with the bitcoin`. Dario Amodei / crypto / BTC / SBF take; 10-line pitch; `bitcoin` + `sbf` photo cards; female Kokoro `af_bella` clips in `shows/btc-announcement/clips/`. |
| 4 | **Paid Cash App variants** | Archive | Dario / George | `*/paid-offer/` | — | Cash App price pills + QR | **ARCHIVED** | Old $1 game (email in payment note) and $999 suit with Cash App QR. Kept for other networks, NOT on TikTok. `assets/CashApp.png` and `assets/cashapp.rgba` remain on disk. |
| 5 | **Intermission** | Entertainment | — | `intermission` | — | full-screen clip | TBD | Music / movie clip / funny video between product blocks (not built yet). |
| ↻ | Loop | — | — | — | — | — | — | After the last LIVE block, the station goes back to slot 1: Dell → Anton Suits → Dell … |

## Default mode: “just us” + presentations on command

By default the station does **not** play any presentation: it is just the creator and
the AI co-host live. The AI greets joiners, answers comments, reacts to likes/follows/
shares/gifts, and makes neutral chatter when quiet. Admin accounts in `admins.txt` can
start one presentation at a time, one pass only, then it returns to idle:

- `start the presentation with the bitcoin` → BTC Announcement (female Kokoro `af_bella`)
- `start the presentation selling suits` → Anton Suits (cloned George voice)
- `start the presentation with the data center game` → Dell Datacenter Evasion (Kokoro `am_michael`)
- `stop the presentation` → back to idle immediately

The table above is the **presentation catalogue**; nothing loops automatically anymore.
`start the promotion` / `stop the promotion` still control promotional selling and the
on-screen pill while a presentation runs.

## One icon: `STATION.command`

- **Click `STATION` once** on the Desktop: reads this sheet, writes the presentation catalogue (`schedule.txt`), caches every show's voice clips, reserves the MacBook camera and microphone, opens TikTok LIVE Studio, clicks Go LIVE by itself, and Blood Live starts publishing.
- Blood Live starts in **“just us” idle mode** (you + the AI co-host, no scripted pitch). When an admin types `start the presentation with …`, that one presentation plays once with its own host, voice, brand, link, panel and chat-reply job, then the station returns to idle.
- **Click `STATION` again** to stop everything (Blood Live, Studio, bridges) and go offline.
- In the small **STUDIO PREVIEW** window, **CAM** and **MIC** are separate switches: `CAM ON` / `CAM OFF` shows or hides your webcam picture behind the presenter (replaces the gradient); `MIC ON` / `MIC OFF` adds or mutes your voice. CAM starts ON, MIC starts OFF; either can be toggled live without restarting.
- Presentations are started from admin chat (see “Default mode” above); the table order is the default presentation catalogue order.

## How to program

- **Add a product / entertainment block**: copy an existing `shows/<folder>/` folder, edit its files, add a row above.
- **Remove a block**: change `Status` to `OFF` (leave the folder so you can bring it back).
- **Reorder / separate blocks**: the broadcast order follows the slot numbers (1, 2, 3 …) of `LIVE` rows. Dell and BTC are separate rows, with Anton Suits between them.
- **While a block is live**, only `job.txt` is safe to tweak without a restart (`job.txt` is re-read on every chat reply for the show currently on air; the other show files are read at stream start).

## Admin control from TikTok chat

`admins.txt` lists the TikTok accounts that can control the station (default
`igeorgeanton`, `georgeanton`). Type normal sentences from those accounts in TikTok chat
or in LIVE Studio's chat box:

- "stop the promotion" — pause selling 5 minutes (auto-resume)
- "stop the promotion for 10 minutes"
- "stop the promotion until I tell you to start" — pause until "start the promotion"
- "start the promotion" / "resume"
- "put the BTC announcement first", "move the suit show to slot 2", "put the suit show last"
- "add <show> to programming", "remove <show> from programming"
- "list shows" / "what's on the programming?"
- "list products" / "what do you have?" — lists the paid offers

Commands work **only as chat text** from accounts in `admins.txt`; voice/microphone is never
a command channel, and viewers or multi-guests are never administrators. Chat replies also
receive `catalog.txt` (suit, $1 game, data-center message) so the host can offer the menu
naturally.

Commands are silent on air (only the caption bar confirms them). While promotions are
paused the price pill is hidden, the host keeps greeting/answering viewers, and it starts
neutral non-selling chatter after 30 s of quiet. Changes are saved to `schedule.txt`;
`STATION` keeps an existing `schedule.txt` unless `programming.csv` is newer.

## Files inside a show folder

| File | What it controls |
|---|---|
| `pitch.txt` | Looping script: `[face]\|[tag]\|<text>` per line. Spoken from cached TTS; loops forever. |
| `job.txt` | Product facts + rules the chat-reply brain reads on every comment. |
| `link.txt` | Yellow-on-black pill text under the panel (empty = hidden). The Dell game now sells via Cash App $1 + email in the note (no URL). |
| `brand.txt` | Header plate (e.g. `GEORGE ANTON LIVE`, `ANTON SUITS`). |
| `character.txt` | Opening host: `dario` (GEORGE ANTON LIVE) or `george` (ANTON SUITS). |
| `voice.txt` | Voice key for the pitch clip hash + macOS `say` voice for live replies (Dell: `Daniel (English (UK))`, Suits: `Daniel (English (UK))`, BTC: `Ava (Premium)`). Pitch clips in `clips/` can use a different neural voice. |
| `panel.txt` | `game` shows the looping gameplay panel; `none` hides it. |
| `clips/` (optional) | Pre-rendered pitch WAVs by voice+text hash. Anton Suits uses the cloned George voice here; `prep` prefers these over `pitch/` and never overwrites them. |

The same table is in `programming.csv` for Numbers / Excel.
