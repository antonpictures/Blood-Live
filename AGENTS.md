# Blood Live — agent notes

Separate app from Imperial Daily. **All code we write is Blood (`.blood`).** If anything ever
needs another language, stop and explain why first. External processes (ffmpeg for H.264/AAC/RTMP,
Ollama, macOS `say`) are tools called from Blood, not code we write — keep it that way and document
any new one in `README.md`.

## Toolchain

```sh
export PATH="$HOME/.blood/bin:$PATH"   # blood 0.0.25
```

- Inner loop: `blood test` (skip `check` except after bigger edits).
- Finish gate: `blood check` + `blood lint` (warnings so far are deliberate catch-fallbacks).
- Run: `blood run . -- <cmd> ...` (see `README.md`).

## Blood traps learned here (don't relearn them)

- Locals are mutable by default (`let`, never `let mut`). `mut`/`move` go at call sites.
- `str` params are read-borrows: `.clone()` before moving into struct fields.
- `fails` functions need `try { ... ? } catch { _ => fallback }`; a `catch` arm cannot `break`
  directly — catch a bool and `if !ok { break }`.
- Linear values (`IoChild`, `Fd`, `Task`, `Shared`) must be consumed on every exit path; avoid
  `?` after acquiring one without consuming it first.
- `pkg/http` refuses `http://` and private IPs by default: main provides
  `http.Client.Reactor(http.ClientReactorConfig { allow_http: true, allow_private_ips: true })`.
- `pkg/ui` headless: `ui.Window.open(w, h, title, .Dark, .SurfaceMode.Headless { scale: .Scale1x })`,
  `w.step_host_with(state, mut sh, draw)`, `sh.flush_offscreen(...)`, `sh.read_pixels(mut dst)`.
  Pixels are BGRA, straight; ffmpeg input `-f rawvideo -pix_fmt bgra`.
- ffmpeg + two inputs: video on `pipe:0` and audio on a FIFO deadlocks if the same thread writes
  both or if the FIFO is opened before spawn. Working shape: `spawn_io` ffmpeg, audio writer
  `fork` task opens the FIFO `.WriteOnly` and drains a `Shared<Mutex<AudioQ>>`, main loop writes
  only video. At shutdown set `closed`, close video stdin **before** joining tasks.
- `extern service` FFI takes `std.ffi.CStr` (not `str`) and must be `provide`d at `main` root.
- UI assets in a loop: call `w.invalidate()` each frame; `OnAir` (with `str` fields) can be passed
  to `step_host_with` by borrow.
- Ollama hosts: default `Alice-7B-v0.1-GGUF:Q4_K_M` (fast, ~0.4 s eval). Thinking models
  (`qwen3.5`, `Gemma4-*-Uncensored`) are slow or burn the whole budget on thinking.
- `ui.Font.sized(pt, face)` sizes are real points; 1x backing scale means 1 pt == 1 px.
