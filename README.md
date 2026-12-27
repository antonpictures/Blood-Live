# Blood Live

An AI-hosted live stream on TikTok: one fixed character (DARIO, an AI host — clearly labelled
"AI HOST · NOT THE REAL DARIO AMODEI"), auto-answering viewer comments, rendered and mixed
in **100% Blood** and pushed to TikTok's RTMP ingest.

Separate codebase from Imperial Daily. Nothing is shared.

## 100% Blood boundary

Every line of code we author is `.blood`. External tools are only *processes we call*:

| External | Role | Why it exists |
|---|---|---|
| `ffmpeg` (subprocess) | H.264 (VideoToolbox) + AAC encode, FLV/RTMP push | Blood has no video encoder or RTMP stack. All rendering, pacing, audio mixing and encoding backpressure stay in Blood. Swap point: `stream.blood` (`encoder_cmd`). |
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
# -> live.flv: 1280x720@30 H.264 + AAC48k, real reply spoken and captioned

# To go live: pass your TikTok stream URL + key (from TikTok LIVE Studio) instead of a file
blood run . -- live "rtmps://.../<stream-key>" 1800 "viewer:comment|viewer2:another"
```

`live` arguments: `<target> [max_frames] [script] [voice] [model]`.

## What works today (verified)

- `pkg/ui` headless 1280x720 offscreen render + BGRA pixel readback in Blood: ~0.8–2.8 ms/frame
  step+render+read (budget is 33 ms).
- Frame → ffmpeg → FLV pipeline at 30 fps, paced in real time with Nanosecond deadlines.
- Brain worker (forked task) → Ollama → `shorten_reply` (≤32 words) → `say` → WAV decoded to
  s16 PCM → `audio.Mixer` → audio FIFO writer task → ffmpeg AAC.
- Stage: name plate, persistent AI-disclosure badge, LIVE pill, orb with speaking state,
  comment card, caption bar.
- Viewer text is cleaned/capped/fenced as untrusted data before it reaches the prompt.
- End-to-end demo: 21.7 s wall → 21.2 s FLV, mean audio −19.2 dB, actual reply on screen.

## Desktop shortcut

Double-click **`~/Desktop/Blood Live.command`**: opens Terminal and runs the built
`./blood-live` binary. With no `stream_url.txt` in this folder it renders the local demo to
`live-demo.flv`; create `stream_url.txt` containing your TikTok LIVE Studio
`rtmps://…/<key>` URL to push live instead. It rebuilds with `blood build` automatically if the
binary is missing. No GUI window exists yet — the shortcut is a launcher for the CLI.

## Layout

```
main.blood      CLI dispatch
stage.blood     stage state (OnAir) + draw_stage + Phase 0 probe/stream gates
brain.blood     character card, comment cleaning/fencing, Ollama client, reply shaping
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
