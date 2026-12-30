# CAST RIG — avatars that breathe, blink, speak and change emotion

How the on-air cast cards are built and animated in Blood Live. Everything is drawn by
`stage.blood` with `pkg/ui`; the only external tools are one-off asset generators
(Pillow) and the image tools used for expression stills.

## Renderer facts

- **Cutouts:** every host face is a raw **600×947 RGBA** frame in `assets/fx/`
  (R,G,B,A byte order, straight alpha, no header — 2,272,800 bytes). `upload_face` in
  `stage.blood` uploads them at that fixed size; the cast row shows them at `190×300`
  and the hero/co-host card uses the same frame.
- **Hard-swap emotions:** a face is one image; swapping emotions swaps the image.
  `brain.blood` picks the index: `emotion_face` (explicit feeling words in the reply)
  → `face_for_mood` (scene/beat mood) → `pick_face_for` (character's warm default).
- **Mouths:** `assets/mouth/<base>_<expr>_<1..3>.rgba`, same 600×947 box, transparent
  except the mouth. `stage.mouth_level(rms)` maps smoothed speech loudness to
  1 (slightly open, <0.070) / 2 (open, <0.130) / 3 (wide) — see `smooth_level`.
- **Blink frame:** one closed-eyes frame per member (`assets/fx/<name>_blink.rgba`),
  uploaded once at start (`stage.upload_blink`).
- **Card motion:** `stage.card_wave` / `stage.card_pose` are pure tick functions (no
  trig, no state): ~4 s breath (`scale` ±1.4%), ~6.3 s sway (`rotation` ±0.5° anchored
  bottom-centre, `anchor_y = 1.0`), and a 0.53 s speaking glow (`shadow_blur` /
  `shadow_alpha` pulse) on the active card while `speaking`. Each card slot is
  phase-offset so the row never moves in lockstep. `scale`/`rotation` are presentation
  transforms only — layout does not reflow.
- **Blink schedule:** `stage.card_blink(tick, slot)` — deterministic hash over
  `(slot, frame)`, ~1 start per `BLINK_MEAN_FRAMES` (135 ≈ 4.5 s), held
  `BLINK_FRAMES` (5 ≈ 167 ms). No RNG, so tests are exact.
- **Emotion crossfade:** on the active card only, the previous face is drawn over the
  new one (`image_styled` opacity) and fades out over `FACE_FADE_FRAMES` (9 ≈ 300 ms);
  `draw_cast_card` takes `(fade_face, fade_alpha)`; `live.blood` tracks the previous
  face index per host and resets on a host switch.

## Per-member inventory

Character id is what `brain.blood` / `live.blood` pass around. Note the file-name swap:
character 0 (DARIO) uses the `george_*.rgba` set and character 1 (BENJI) uses the
`dario_*.rgba` set.

| Id | Host | Face files (`assets/fx/`) | Expressions | Mouth overlays (`assets/mouth/`) | Blink frame | Cast row key |
|---:|---|---|---:|---|---|---|
| 0 | DARIO | `george_0..11.rgba` | 12 | `george_<0..11>_<1..3>.rgba` (36 files) | `george_blink.rgba` | `cast_d` / `cast_face_d` |
| 1 | BENJI | `dario_0..9.rgba` | 10 | `dario_<0..9>_<1..3>.rgba` (30 files) | `dario_blink.rgba` | `cast_b` / `cast_face_b` |
| 2 | ICEMAN | `iceman_0.rgba` | 1 | — (still only) | `iceman_blink.rgba` | `cast_i` / `cast_face_i` |
| 3 | SUSAN | `susan_0..10.rgba` | 11 | `susan_<0,1,6,9,10>_<1..3>.rgba` (15 files); open-mouth expressions (2,3,4,5,7,8) use their own still | `susan_blink.rgba` | `cast_s` / `cast_face_s` |
| 5 | BISHOP | `bishop_0.rgba` | 1 | `bishop_0_<1..3>.rgba` (3 files, neutral face) | `bishop_blink.rgba` | `cast_p` / `cast_face_p` |

MUSE SPARK (4) and MUSE GLIMMER (6) are **not cast members** — removed from the roster,
name maps, green room, scenes, face sets and stage uploads. The real Muse appears only
through the bridge (`EV_MUSE`, `MUSE · VIA BRIDGE` card); her own `muse_speaking` /
`muse_caption` fields stay.

## Asset spec

- Size: exactly **600×947**; format: raw RGBA (R,G,B,A bytes, straight alpha), `.rgba`
  extension, no header. Any other size fails `upload_face`.
- `assets/fx/<name>_blink.rgba`: full cutout with the eyes closed. Must match the base
  cutout pixel-for-pixel outside the eye regions so the swap is invisible except for
  the blink.
- `assets/mouth/<name>_<expr>_<1..3>.rgba`: full 600×947 box, **transparent except the
  mouth**. Level 1 = slightly open, 2 = open, 3 = wide (with teeth). Must align to the
  base cutout for that expression.
- Delete the old fake-Muse art (`fx/muse_0.rgba`, `fx/glimmer_0.rgba`) — done.

## Build order / phases

0. **`CAST-RIG.md`** — this document.
1. **Cards breathe + sway + speaking glow (code, $0)** — done in `stage.blood`:
   `card_wave`, `card_pose`, `draw_cast_card`; the old yellow/red border flash is
   replaced by a steady warm border + `shadow_blur` / `shadow_alpha` pulse while the
   active host speaks. Phase-offset per slot; presentation `scale`/`rotation` do not
   reflow the row.
2. **Roster cleanup** — done: MUSE SPARK (4) and MUSE GLIMMER (6) removed from
   `live.blood` (name maps, `scene_char_for`, green room, drop labels, scene beat
   branch, addressing/preemption, voice/pack indices, faces/mouths selection),
   `stage.blood` (`face_count`, `upload_faces`, `upload_mouths`, switcher labels),
   `brain.blood` (`face_for_mood`, `emotion_face`, `pick_face_for`, docs),
   `schedule.blood` (`character_for`), tests, `scenes.txt` header, `README.md`,
   `CHARACTERS.md`, `director_guide.txt`, `muse_memory.md`, `devmsg.py`, the connector
   (`SHOW_HOSTS` / `HOST_ORDER` / `HOST_ROLES` / `normalize_host` + selftest), and the
   asset files (`fx/muse_0.rgba`, `fx/glimmer_0.rgba` deleted). The real
   Muse (`muse_*.py`, `muse_tab.txt`, `muse_voice.*`, `muse_speaking`, `muse_caption`,
   `EV_MUSE`, `MUSE · VIA BRIDGE` card) stays.
3. **Blink** — done: closed-eyes frames for all five members generated locally from
   their resting cutouts (`george_1` Dario, `dario_1` Benji, `susan_0`, `iceman_0`,
   `bishop_0`) with Pillow 12.2.0 + OpenCV 5.1 (inpaint the eye opening, then a soft
   lash curve), saved as `assets/fx/<name>_blink.rgba`; schedule
   in `stage.blood` (`BLINK_FRAMES` = 5, `BLINK_MEAN_FRAMES` = 135, `blink_hash`,
   `card_blink`, deterministic, per-slot phase). Inactive cards blink; the active
   speaking card shows its expression frame.
4. **Mouths — Susan** — done: `assets/mouth/susan_{0,1,6,9,10}_{1,2,3}.rgba` derived
   from her own existing open-mouth frames (level 1 = happy `susan_2`, level 2 =
   excited `susan_5`, level 3 = laughing `susan_3`): the source mouth is scaled to the
   target lip width, top-lip aligned, and Poisson-blended (`cv2.seamlessClone`) onto the
   closed-mouth expression so the overlay is her real mouth with teeth. Open-mouth
   expressions (2,3,4,5,7,8) keep their own generated mouths and map to no overlay.
   `upload_mouths` character-3 branch uploads them; `live.blood` picks the mouth overlay
   for character 3 on both the stage and the preview copy; `draw_cast_card` draws
   `s.mouth` over the active host's card.
5. **Mouths — Bishop** — done: `assets/mouth/bishop_0_{1,2,3}.rgba` from his single
   neutral cutout by a local jaw-drop warp (lower lip + chin shifted down 5 / 10 / 16 px
   inside the mouth arch, gap filled with a dark interior and a soft upper-teeth band;
   the mouth/chin box is feathered into the face). No generative AI needed.
   `upload_mouths` character-5 branch uploads them (one face, all 12 slots alias it);
   `live.blood` picks the mouth overlay for character 5 on both the stage and the
   preview copy.
6. **ICEMAN + Bishop expressions** — pending: 4–6 AI image-to-image frames per host
   matching the `brain.blood` mood vocabulary, converted to 600×947 cutouts, then bump
   `face_count` (currently 1 each), `upload_faces`, and extend `face_for_mood` /
   `emotion_face` / `pick_face_for` for ids 2 and 5.
7. **Emotion crossfade** — done: `stage.blood` uses `FACE_FADE_FRAMES` = 9 and
   `face_fade_alpha(age)`; the outgoing face is drawn over the new one at opacity 1 → 0
   on the active card only; `live.blood`
   tracks the previous active face/fade counter (`cast_fade`, `cast_fade_alpha`) and
   passes it to the stage and the preview copy. A host switch cuts; only an expression
   change on the same host fades.

## Free-tool notes

- **Only generative step (Phase 4):** Meta AI Muse Image 2 or Gemini Nano Banana 2,
  image-to-image from the existing cutouts decoded to PNG (ICEMAN has no CAST still —
  his cutout is the source). Everything else is local.
- **Local:** Pillow 12.2.0 + OpenCV 5.1 (installed) for blink eyelids, Susan mouth
  overlays and the Bishop jaw-drop warp (one-off generators, not checked in — all repo
  code stays Blood); ffmpeg for video encode; `blood test` for the inner loop,
  `blood check` + `blood lint` as the finish gate.
- **Preview:** headless probe `blood run . -- probe <frames> <out.raw>` renders
  `draw_stage` frames (BGRA) without opening the live station; the station stays OFF.

## Verification status

- `blood test`: **144/144** (baseline 140/140) — card wave/pose/blink/crossfade unit
  tests + rewritten roster/fake-Muse assertions.
- `blood check`: ok. `blood lint`: no new findings on the added code (only the
  long-standing advice/warning noise).
- `python3 connector/selftest.py`: ALL PASS (cast = ICEMAN, DARIO, BENJI, SUSAN, BISHOP;
  no fake Muse hosts; real Muse `musesay` path still covered).
- Headless `blood run . -- probe <n> out.raw` (1080×1920) confirmed: cards breathe/sway
  (pixel diff across frames), the active card's steady glow replaces the border flash,
  a speaking Susan card renders her mouth overlay, Dario's blink frame shows on a blink
  tick, and the crossfade opacity changes the active card's pixels.
- NOT verified yet: a live station run/stream. The station is OFF; the next boot loads
  this build. Blink frames and mouth stills were reviewed as 190×300 card-scale
  composites against their bases — good at card size, not built for the dead big-face
  stage.
- Pending (blocked on free image-to-image access, which is not reachable from this
  shell: Gemini CLI is retired for this account, the Meta API key is unbilled,
  DiffusionBee has no models): ICEMAN + Bishop expression sets (4–6 each). Prompt
  recipe: image-to-image on the existing cutout, same framing/lighting/background;
  variations = warm smile, happy, laughing, curious, excited, serious, surprised,
  thinking (matching `brain.blood`'s mood words). Convert each to a 600×947 RGBA cutout,
  add to `upload_faces`, bump `face_count`, extend `face_for_mood` / `emotion_face` /
  `pick_face_for` for ids 2 and 5.
