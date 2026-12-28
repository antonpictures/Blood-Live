# Fred Norris-style sound drops ("Fred the Sound Guy")

## Who Fred is
Fred Norris is Howard Stern's longtime sound-effects man, writer and impersonator on
*The Howard Stern Show* (with Stern since 1979/1981). He sits behind a partition next
to the studio with a soundboard and is known as the "King of Drops".

## How the bit works
- **Keyword-triggered drops**: when a word or topic comes up in conversation, Fred fires
  a matching clip — a song snippet, a celebrity gaffe, a catchphrase, a laugh, a sound
  effect — often *over* the speaker's voice or right after the line lands.
- **Timing is the joke**: the drop should arrive almost immediately on the mention, not
  after a long setup. Short (1–6 s) snippets work best; replaying the same drop for too
  long or too often kills the laugh.
- **Aural movie**: the board is used to build a picture in the listener's head —
  sound effects for a story, drops that answer a question, drops that finish a sentence.
- **Origins**: he started with carts/tapes and a cheap toy "Sound Gizmo" (jet, siren,
  explosion, helicopter) before moving to digital samplers, then computer soundboards
  holding thousands of clips (including entire "conversations" built only from
  Robin Quivers drops).
- **Restraint**: Fred's drops are famous for being placed *just right*, not stepping on
  every sentence.

## How ICEMAN's station implements it
- `bits.txt` maps trigger words to WAV clips and labels:
  `love, loves, loved, loving, luv | bits/love.wav | I Love You Baby`
- `bits.blood` parses the config, matches any trigger in viewer comments (and the
  owner's speech), decodes the WAV to 48 kHz mono PCM, and mixes the clip over the
  live audio frame buffer with a saturating add (so it plays *over* ICEMAN or the
  presentation, like a Fred drop).
- Cooldown: `BIT_COOLDOWN_FRAMES` (180 frames = 6 s) stops chat spam from re-triggering
  the same bit immediately.
- To add more drops: put a WAV in `bits/`, add a line to `bits.txt`, rebuild/relaunch.
  The current drop is the "I Love You Baby" hook (first ~6 s of the YouTube Short
  `https://www.youtube.com/shorts/dmSKCkkXyNw`, trimmed and faded).
- Note: third-party music on a TikTok LIVE can be muted or trigger a copyright warning;
  keep drops short and be ready to swap the clip if TikTok flags it.
