# Blood Live Connector (for Meta Muse / platform.muse.ai)

A small standalone helper process (Python stdlib only — Blood has no HTTP server
stdlib, so this is an external tool like `kokoro_server.mjs`) that exposes Blood Live to
Muse and any MCP/HTTP client.

## What it serves

Public (no auth):
- `GET /` or `/page` — the creator's **station page** (brand, live badge, on-air host,
  AI cast, shows, schedule, catalog) — "every Blood Live install gets a page".
- `GET /openapi.json` — OpenAPI 3.0 spec.
- `GET /api/public/station` — the page data as JSON.
- `GET /health` — `{"ok": true, "station_live": ...}`.

Authenticated (`Authorization: Bearer <key>` or `X-API-Key: <key>`):
- `GET /api/status` — live status, active host, current presentation, cam/mic/monitor flags.
- `GET /api/transcript?limit=20` — recent on-air lines (speaker, kind, text).
- `GET /api/thoughts?limit=20` — private 5-step inner thoughts from scene beats
  (`host`, `scene`, `mood`, `trigger`, `reflection`, `decision`, `recommitment`, `conclusion`,
  `text`, `raw`). Read from `/tmp/blood-live-thoughts.log` (override with `BLOOD_LIVE_THOUGHTS`).
  These are never spoken on air; the station page shows the latest 8 in an "Inner thoughts"
  section (private operator view). MCP tool: `get_inner_thoughts`.
- `GET /api/catalog` — station catalog (`raw` text + parsed `items`).
- `GET /api/schedule` — programming.csv rows + schedule order.
- `GET /api/shows` — show packs with host mapping (ICEMAN / DARIO / BENJI / SUSAN / MUSE).
- `POST /api/send` `{"text": "..."}` — **write, live broadcast**: queues owner speech
  (`adminvoice|igeorgeanton|...` in `/tmp/blood-live-events.txt`); the active host answers on air.
- `POST /api/admin` `{"text": "start the game"}` — **write**: queues an admin/owner chat command
  (`comment|igeorgeanton|...`). With `"host": "MUSE"` it queues a verbatim Muse guest line
  (`musesay|muse|...`) that Blood Live speaks as MUSE (TTS, caption, Muse card, flash banner).
- `POST /api/muse/drop` `{"text": "...", "append": false}` — **write**: transfers text (code, notes,
  context from another conversation) into `~/.config/blood-live/muse_drop.txt`; `muse_bridge.py`
  includes it in Muse's system prompt as "TEXT TRANSFERRED FROM THE ARCHITECT".
  `GET /api/muse/drop` reads it.
- MCP tool `send_to_muse` does the same as `POST /api/muse/drop`.
- Owner on-air command: "Muse, read this: <text>" (also "Muse, remember this: <text>",
  "Muse drop: <text>", "transfer to Muse: <text>") writes the drop from Blood Live itself.
- `POST /mcp` — MCP JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`), same tools.

The API key is read from `--api-key`, `BLOOD_LIVE_CONNECTOR_KEY`, or
`~/.config/blood-live/connector_key` (auto-created `chmod 600` on first run).
Never expose `people_memory.txt` (viewer handles/PII) through the connector.

## Run locally

```sh
cd "/Users/ioanganton/Music/blood live"
/usr/local/bin/python3 -u connector/blood_live_connector.py --host 127.0.0.1 --port 8787 --print-key
# STATION.command also starts/stops it automatically on 127.0.0.1:8787.
/usr/local/bin/python3 connector/selftest.py   # self-test: ALL PASS
curl -s http://127.0.0.1:8787/ | head
KEY=$(cat ~/.config/blood-live/connector_key)
curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:8787/api/status
curl -s -X POST -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"text":"Hey Muse, say hello to the chat!"}' http://127.0.0.1:8787/api/send
```

## Make it reachable by Meta (before submitting on platform.muse.ai)

Meta's servers cannot reach `127.0.0.1`. Pick one:

1. **Cloudflare Tunnel (quickest, no server needed):**
   `cloudflared tunnel --url http://127.0.0.1:8787` → use the `https://...trycloudflare.com`
   URL as the connector endpoint (named tunnel for a stable domain).
2. **ngrok:** `ngrok http 8787` → `https://....ngrok-free.app`.
3. **Your own HTTPS host/VPS** running `blood_live_connector.py` behind nginx/Caddy TLS,
   with access to the station's log/events files (or point it at the machine running STATION).

For review Meta needs a stable endpoint + test credentials; a temporary tunnel is fine for
initial testing/approval conversation but a named tunnel/domain is safer.

## Submit on platform.muse.ai

1. Log in at https://platform.muse.ai/submissions → **Submit a connector**.
2. Connector name: **Blood Live** (do not use Meta/Muse brands in the name).
3. Endpoint: your public HTTPS URL; tool docs: `/openapi.json` or `/mcp`;
   auth: API key (Bearer / X-API-Key) + dedicated test key.
4. Paste tool list/classifications from `connector_manifest.json`
   (get_station_status, get_on_air_transcript, get_catalog, get_schedule = Read;
   send_to_show = Write, sensitive — live broadcast).
5. Business verification, privacy policy URL, terms URL, support contact, test account/demo.
6. **Catalog:** platform.muse.ai/catalog says Muse uses the product catalog from
   **Meta Commerce Manager** — create George's Commerce Manager catalog with the station
   products (Anton Suits, Dell Datacenter Evasion, YouTube Ad Punisher) and link it there.
   (Keep TikTok broadcasts link/payment-free; catalog applies to Meta/Muse commerce.)
7. Facebook Page integration: use Muse's connected Page permissions to publish show
   announcements/highlights to George's/creator's Page; Blood Live only supplies the
   station data + on-air message tool.

## Real Muse bridge (`muse_bridge.py`)

`muse_bridge.py` (repo root) makes **real Meta Muse** a live guest, not the local character:

- Polls `GET /api/transcript?limit=50` every 5s (keeps last 50 lines `speaker|text|time`).
- On owner/admin "Hey Muse…" or a scheduled guest bit (`--guest-every`, `--guest-at`), sends the
  transcript + `muse_memory.md` system prompt to Meta Model API
  (`https://api.meta.ai/v1/chat/completions`, key from `~/.config/blood-live/meta_api_key`,
  never logged or committed; model default `muse-spark-1.3`, override with `--model` /
  `MUSE_MODEL` / `~/.config/blood-live/muse_model`).
- Posts the reply to `POST /api/admin {"text": "...", "host": "MUSE"}` → Blood Live emits
  `musesay` and speaks verbatim as MUSE (Kokoro `af_nova`, caption, MUSE card, flash banner).
- Limits: 1 reply / 20s, max 40 words, kill switch "Muse stop" (resume "Muse resume"/"Muse on"),
  cost logged to `/tmp/blood-live-muse-bridge.jsonl`; `people_memory.txt` is never sent.
- Self-test offline: `/usr/local/bin/python3 muse_bridge_selftest.py` → ALL PASS.
- `STATION.command` starts/stops both the connector and `muse_bridge.py`.

## Privacy / safety

- No viewer PII (`people_memory.txt`) exposed. Transcript contains on-air host/owner lines;
  comments are not included unless already in the spoken replies.
- Auth required for all state/read/write API routes; `/page` and `/api/public/station` are
  public station-profile data only.
- `send_to_show` broadcasts live; mark sensitive and document clearly.
