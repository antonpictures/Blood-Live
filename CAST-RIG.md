# CAST RIG — avatars that breathe, blink, speak and change emotion

How the on-air cast cards are built and animated in Blood Live. Everything is drawn by
`stage.blood` with `pkg/ui`; the only external tools are one-off asset generators
(Python: Pillow, OpenCV, and macOS Vision for one cutout).

## Canonical dozen

Every host now has the same 12 expression frames, same index order:

| idx | feeling | idx | feeling |
|---:|---|---:|---|
| 0 | neutral | 6 | serious |
| 1 | warm smile | 7 | thinking |
| 2 | happy | 8 | surprised |
| 3 | laughing | 9 | empathetic |
| 4 | curious | 10 | playful |
| 5 | excited | 11 | confused / skeptical |

`stage.face_count(character)` is 12 for all five cast ids (0 DARIO, 1 BENJI, 2 ICEMAN,
3 SUSAN, 5 BISHOP; 0 for non-cast ids). `brain.blood` maps moods and feeling words onto
this one table (`face_for_mood`, `emotion_face`, `pick_face_for`), so every host shows
the same feeling the same way.

## Renderer facts

- **Cutouts:** every host face is a raw **600×947 RGBA** frame in `assets/fx/`
  (R,G,B,A byte order, straight alpha, no header — 2,272,800 bytes). `upload_face`
  uploads them at that fixed size; the cast row shows them at `190×300`.
- **File prefixes (careful — legacy swap):** character 0 DARIO uses `george_*.rgba`;
  character 1 BENJI uses `dario_*.rgba`; 2 ICEMAN `iceman_*`; 3 SUSAN `susan_*`;
  5 BISHOP `bishop_*`. Source art from the owner's folders is sometimes named by look
  rather than host (e.g. the "two more feelings" `dario_*.webp` are BENJI's look, the
  `iceman_*.webp` there are DARIO's look, the `benji_*.webp` there are ICEMAN's look) —
  always match on the face, then save under the host's `fx` prefix.
- **Hard-swap → crossfade:** a face is one image. On the active card an expression
  change cross-fades: the previous face is drawn over the new one (`image_styled`
  opacity) and fades out over `FACE_FADE_FRAMES` (9 ≈ 300 ms, `face_fade_alpha(age)`).
  `live.blood` tracks the previous face index per host and resets on a host switch.
- **Mouths:** `assets/mouth/<base>_<expr>_<1..3>.rgba` — same 600×947 box, **transparent
  except the mouth**. `stage.mouth_level(rms)` maps smoothed speech loudness to
  1 (slightly open, <0.070) / 2 (open, <0.130) / 3 (wide) — see `smooth_level`.
  The active host's mouth overlay is drawn over their card (`draw_cast_card`).
- **Blink:** `assets/fx/<name>_blink.rgba` — a closed-eyes version of the member's
  **resting** frame. Cards blink on their resting frame only (active hosts showing an
  expression frame do not swap to the neutral blink).
- **Card motion:** `stage.card_wave` / `stage.card_pose` are pure tick functions (no
  trig, no state): ~4 s breath (`scale` ±1.4%), ~6.3 s sway (`rotation` ±0.5° anchored
  bottom-centre, `anchor_y = 1.0`), and a ~0.53 s speaking glow (`shadow_blur` /
  `shadow_alpha` + warm border/bg + small scale pulse) on the active card while
  `speaking`. Each card slot is phase-offset so the row never moves in lockstep.
  `scale`/`rotation` are presentation transforms only — layout does not reflow.
- **Blink schedule:** `stage.card_blink(tick, slot)` — deterministic hash over
  `(slot, frame)`, ~1 start per `BLINK_MEAN_FRAMES` (135 ≈ 4.5 s), held
  `BLINK_FRAMES` (5 ≈ 167 ms). No RNG, so tests are exact.

## Per-member inventory (all 12 each)

Resting index per host (what the card shows when not the active speaker):
ICEMAN 0, SUSAN 0, BISHOP 0, DARIO 1, BENJI 1.

| Id | Host | Face files (`assets/fx/`) | Expressions | Mouth overlays (`assets/mouth/`) | Blink frame (from) | Cast row key |
|---:|---|---|---:|---|---|---|
| 0 | DARIO | `george_0..11.rgba` | 12 | `george_<0..11>_<1..3>.rgba` (36) | `george_blink.rgba` (george_1) | `cast_d` / `cast_face_d` |
| 1 | BENJI | `dario_0..11.rgba` | 12 | `dario_<0..11>_<1..3>.rgba` (36) | `dario_blink.rgba` (dario_1) | `cast_b` / `cast_face_b` |
| 2 | ICEMAN | `iceman_0..11.rgba` | 12 | `iceman_<0,1,6,7,9,10,11>_<1..3>.rgba` (21) | `iceman_blink.rgba` (iceman_0) | `cast_i` / `cast_face_i` |
| 3 | SUSAN | `susan_0..11.rgba` | 12 | `susan_<0,1,6,7,9,11>_<1..3>.rgba` (18) | `susan_blink.rgba` (susan_0) | `cast_s` / `cast_face_s` |
| 5 | BISHOP | `bishop_0..11.rgba` | 12 | `bishop_<0,1,6,7,9,10,11>_<1..3>.rgba` (21) | `bishop_blink.rgba` (bishop_0) | `cast_p` / `cast_face_p` |

- **Open-mouth expressions** (happy 2, laughing 3, curious 4, excited 5, surprised 8 —
  and for Susan playful 10) keep their own generated mouth and map to
  `ui.ImageId.none()`; **closed-mouth expressions** get the three speaking overlays.
  DARIO and BENJI still carry overlays for all 12 slots (their first ten came from the
  original per-expression sets; 10/11 were derived in this pass).
- MUSE SPARK (4) and MUSE GLIMMER (6) are **not cast members** — removed from the
  roster, name maps, green room, scenes, face sets, stage uploads, connector and docs.
  The real Muse appears only through the bridge (`EV_MUSE`, `MUSE · VIA BRIDGE` card).

### Where the art came from (conversion notes)

| Host | 0..9 source | 10 playful / 11 confused source | Conversion into 600×947 |
|---|---|---|---|
| DARIO | original `george_0..9` cutouts (kept) | `two more feelings for 5/iceman_11_playful.webp`, `iceman_12_confused_skeptical.webp` | macOS Vision `VNGeneratePersonSegmentationRequest` mask (bar background), scale 0.585 / tx −80 / ty 0 matched to `george_0` silhouette (IoU 0.989) |
| BENJI | original `dario_0..9` cutouts, **reversed to canonical order** (old 0→0, 3→1, 4→2, 5→3, 6→4, 7→5, 8→6, 2→7 thinking, 1→8 surprised, 9→9) | `dario_11_playful.webp`, `dario_12_confused_skeptical.webp` | black-bg flood cutout, scale 0.62 / tx −38 / ty −60 matched to `dario_0` (IoU 0.967); mouth overlays remapped with the faces |
| ICEMAN | `10 of Iceman/iceman_01..10_*.webp` | `benji_11_playful.webp`, `benji_12_confused_skeptical.webp` | 10-frame majority-vote silhouette (row-wise bg model), blur alpha, premultiplied scale 0.438 / tx −2 / ty 148 matched to the old `iceman_0` cutout (IoU 0.994) |
| SUSAN | original `susan_0..10` cutouts, **reordered to canonical** (old 0..6 kept, old 10 thinking→7, old 8→8, old 9→9, old 7 playful dropped) | `susan_11_playful.webp`, `susan_12_confused_skeptical.webp` | white-bg flood cutout, scale 0.57 / tx −53 / ty 5 matched to `susan_0` (IoU 0.993); mouth overlay old 10→7 moved |
| BISHOP | `10 of bishop …/bishop_01..10_*.webp` | `bishop_11_playful.webp`, `bishop_12_confused_skeptical.webp` | resize height 947 (665×947), centre-crop x 32..632 to match the old `bishop_0` framing (NCC 0.996) |

- **Blink frames** (local Pillow + OpenCV, no AI): inpaint the eye opening on the resting
  frame, draw a soft lash curve; regenerated for the new resting frames (ICEMAN, BISHOP,
  BENJI — DARIO `george_1` and SUSAN `susan_0` are unchanged).
- **Mouth overlays for the new frames** (local, no AI): take a source mouth from the
  host's own open-mouth frames (curious 4 → level 1, happy 2 → level 2, excited 5 →
  level 3), Poisson-blend (`cv2.seamlessClone`) it inside the host's mouth ellipse onto
  the closed-mouth target. New this pass: DARIO 10/11, BENJI 10/11, SUSAN 11, and the
  whole ICEMAN/BISHOP closed sets (0,1,6,7,9,10,11).

## Build order / phases — all done

0. **`CAST-RIG.md`** — this document.
1. **Cards breathe + sway + speaking glow** — `stage.blood` (`card_wave`, `card_pose`,
   `draw_cast_card`); steady warm border + pulsing colour/background/shadow while the
   active host speaks; presentation `scale`/`rotation` do not reflow the row.
2. **Roster cleanup** — MUSE SPARK / MUSE GLIMMER removed everywhere (code, tests,
   connector + selftest, docs, art); real Muse bridge path intact.
3. **Blink** — closed-eyes frames + `card_blink` hash schedule; blinking only on the
   resting frame (active expression cards keep their own eyes).
4. **Mouths** — Susan, Bishop, ICEMAN, plus new expressive frames for all hosts; drawn
   on the active card; open-mouth expressions keep their own mouths.
5. **Emotion crossfade** — `face_fade_alpha`, 9 frames, active card only.
6. **Full dozen for all five** — ICEMAN + BISHOP expression sets (10 + 2 each), BENJI
   and SUSAN reordered to the canonical order, DARIO's 10/11 refreshed from the new
   playful/confused art; unified `face_for_mood` / `emotion_face` / `pick_face_for`.

## Free-tool notes

- **Generative art (expressions):** generated by the owner with Meta AI, image-to-image
  from the existing faces (1248–1376 px wide webps). Not reachable from the headless
  build shell (Gemini CLI retired for the account, Meta API key unbilled, DiffusionBee
  has no models).
- **Local:** Pillow 12.2.0 + OpenCV 5.1 for blink eyelids, mouth overlays and the
  Bishop jaw-drop; macOS Vision person segmentation for DARIO's bar-scene cutout;
  ffmpeg for video encode. One-off generators are not checked in — all repo code stays
  Blood.
- **Preview:** headless probe `blood run . -- probe <frames> <out.raw>` renders
  `draw_stage` frames (1080×1920 BGRA) without opening the live station.

## Verification status

- `blood test`: **145/145** pass (uniform dozen: `face_count` 12 per host, canonical
  `face_for_mood` / `emotion_face` / `pick_face_for_scene` tests, 12-frame `clip_face`).
- `blood check`: ok. `blood lint`: no new findings on the added/changed code.
- `python3 connector/selftest.py`: ALL PASS (unchanged by this pass).
- Headless probe frames (real assets uploaded): each host rendered on its cast card at
  its new expressions with mouth overlays and speaking glow (SUSAN 11, ICEMAN 11,
  DARIO 10, BENJI 10), inactive ICEMAN/BENJI/BISHOP blinked on their new neutral faces.
- NOT verified yet: a live station run/stream. The station is OFF; the next boot loads
  the rebuilt `blood-live`. Watch the cast row on the preview: expression crossfades,
  blink cadence, mouth motion, and DARIO's new playful/confused art (bar-scene cutout).
- Mouth overlay quality note: overlays are derived from each host's own open-mouth
  frames at card scale (190×300); close-up they are approximations, not studio mattes.
