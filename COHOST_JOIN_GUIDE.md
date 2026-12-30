# Co-host — how to join someone on TikTok LIVE Studio

The station's operator/voice commands and the coding desk use this exact flow.
TikTok Studio is the window opened by `STATION.command` on `--remote-debugging-port=9222`.

## Manual flow (what George does)
1. In **TikTok LIVE Studio**, bottom-left **Tools** → click **Co-host**.
2. A **Co-host** panel opens with **Invite / Settings** tabs and a list of
   **Suggested creators** (and Friends). Each row shows a creator and either an
   **Invite** button (you invite them) or a **Join** button (they are already
   co-hosting someone — you join them).
3. Click **Join** on the creator you want. Click **Join** on more rows if you
   want to try several; **scroll the list** and click **Join** again on any
   other creator who is currently co-hosting.
4. Do **not** press **End LIVE / Continue LIVE / Start Stream** — the station
   pushes the stream itself; Studio is only for the co-host/multi-guest room.

## Station commands (coding desk / voice)
`studio_ui_agent.py` listens on `/tmp/blood-live-ui-cmd.txt` (one command per
line) and on owner voice lines in `/tmp/blood-live-events.txt`:

| Say / write | What Studio does |
|---|---|
| `cohost` (or voice: "click the co-host button") | Tools → Co-host (opens the panel; sends the quick invite if shown) |
| `join` / `join cohost` / voice: "join him", "click join", "join the co-host", "press join" | Opens Tools → Co-host if needed, then clicks every visible **Join** button found on the list, scrolling the list and clicking more **Join** buttons until nothing is left |
| `multiguest` / `refresh` | Multi-guest popup flow |
| `click:<label>` | Clicks a Studio button by its label |

Join results are logged in `/tmp/blood-live-studio-ui.log` (`co-host joined: [...]`).

## What the cast should say
When George says "join", the cast can answer briefly in character and the desk
(or voice request) runs the Join sweep: Tools → Co-host → Join (scroll → Join
again). A guest only becomes audible to the cast when TikTok Studio actually
plays their audio on the Mac — the caller bridge taps that app and captions it.
