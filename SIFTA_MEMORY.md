# SIFTA — block-time memory for the Blood Live cast

SIFTA is the station's stigmergic knowledge database. Bitcoin is its time server.
Every line a host says on air becomes a memory stamped with the **block height** it
happened in and that block's **hash** — a clock nobody owns, that only goes up.

> Like we have the Wetlab for immortality, SIFTA is the organism's memory of who it
> met, how, and at what height.

Design note in `ANTON-SIFTA/docs/sifta-block-time-organism-memory.md`; implementation
is `sifta.blood` + `sifta_tests.blood` (all Blood — no new Python, no new processes,
no API keys).

## What happens when a host speaks

1. A reply finishes playing in the main loop (`live.blood`, right after
   `add_transcript`). `blood_live.sifta.remember_reply(speaker, handle, comment,
   text, kind)` is called once per aired line.
2. It reads the **local block cache** (never the network — the 30 fps loop cannot
   stall on a block explorer) and stamps the line at the cached tip height + hash.
   No cached height yet (first run, offline) → nothing is written, no height is
   invented.
3. Three local lines are appended (`sifta/` is gitignored runtime state):

   - `experiences.tsv` — one event: `experience_id|height|block_hash|median_time_past|summary|receipt|prev_experience_hash|created_ms`
     - `receipt` = SHA-256 of the raw exchange (`kind|handle|comment|text`)
     - `prev_experience_hash` = hash of the previous experience (SIFTA's own chain
       inside Bitcoin's, first row names the all-zero genesis hash)
   - `views.tsv` — the speaker's memory of it:
     `experience_id|entity_id|role|way|view_text|claim_kind|scope|recorded_height|valid_from_height|valid_to_height|weight0|half_life_blocks|last_reinforced_height|verdict`
     - `claim_kind` = `observed` (on-air fact) / `self_myth` / `inferred` / `dream` / `predicted` / `retracted`
     - `scope` = `private` (only its owner) / `broadcast` (everyone) / `witnessed`
   - `commitments.tsv` — `experience_id|height|block_hash|salt|commit_hash|status`
     - `commit_hash = SHA-256( salt + "\n" + canonical_experience + "\n" + block_hash )`
     - the 32-byte random salt keeps the words unguessable from the hash; the block
       hash binds the commitment to a block that existed when the memory was written
     - words never leave `sifta/`: the chain (and the OTS receipt) only ever sees a hash

4. `entities.tsv` records every intelligence the organism meets
   (`entity_id|kind|name|first_seen_height|notes`). The cast (BISHOP, SUSAN, DARIO,
   ICEMAN, BENJI), IOAN (owner) and MUSE seed the table; `first_seen_height` is set
   the first time a memory is written for that entity.
5. Trim: past 2000 experiences the oldest line (and its view/commitment) is dropped.

The block cache is refreshed at most every 10 minutes by the **idle brain worker**
(one GET to a free public explorer, 4 s timeout). No key, no account:

- `https://blockstream.info/api/blocks` (one request → tip `id`, `height`,
  `timestamp`, `mediantime`), fallback `https://mempool.space/api/v1/blocks`
- `sifta/block_cache.tsv`: `height|hash|median_time_past`, ascending, newest last,
  capped at 512 entries.

## What each host sees in its prompt

Before a reply is generated, the worker prepends `sifta.prompt_for(host, 10)` to the
system context (next to people memory and the local time line):

```
BLOCK-TIME MEMORY (SIFTA) — the station's clock is the Bitcoin block height. Right now
the Bitcoin chain is at block height 982788 (block hash 0000000000…989b5f, median-time
2027-01-02 14:57 UTC). Every memory below is stamped at the block height it happened
in. Humans do not speak height: when you talk to George or viewers, translate it
("a few minutes ago", "yesterday", "last week") — but keep the height when it matters
that nobody can fake when it happened.
YOUR MEMORIES (newest and strongest first; faded lines drop off by themselves — never
invent a memory that is not here):
- [height 982788 · this block (just now) · observed] BISHOP: … (proof e2b8226e874a)
```

Rules enforced in code:

- **Lazy evaporation by block height.** `effective_weight(view, H)` halves every
  `half_life_blocks` since `last_reinforced_height`. Banter: weight 1000, half-life
  144 blocks (~1 day) — gone after ~6 days without reinforcement. Salient lines
  (love, hate, promise, secret, swear, betray, marry, forgive, forever…) get weight
  3000 and half-life 1008 blocks (~1 week) — vivid for about two months. Nothing
  runs in the background: close the laptop, the chain advances, the gossip fades.
  Views below weight 20 are simply not recalled.
- **No telepathy.** `visible_to(view, viewer)` hides another mind's `private` view and
  hides another character's `self_myth` (Benji's "I was eating at the board" is his
  alone). The owner (`IOAN`) can recall everything.
- **Sealed predictions** for that host still waiting on their target height are
  listed separately (`sifta.predictions_for`).

The host is *told* where the chain is and how to translate height into human time;
the raw height + hash stay attached to every memory line as the receipt.

## Sealed future on the same axis (Carnac envelopes)

`sifta/predictions.tsv`:
`prediction_id|entity_id|target_height|sealed_height|seal_hash|text|salt|revealed_height|verdict`

- `seal_hash = SHA-256( salt | entity_id | target_height | clean(text, 240) )`
- a prediction only seals onto a **future** height; it can only be opened once the
  chain reaches `target_height`; `judge` records `hit` / `miss`; `verify_all`
  recomputes every seal so a later edit is caught.

## CLI (same binary — `blood run . -- <cmd>` or `./blood-live <cmd>`)

```sh
blood run . -- sifta-tip                         # ask the free time server, print height+hash
blood run . -- sifta-demo                        # write one real example row at the live tip
blood run . -- sifta-recall BISHOP 10            # exactly what Bishop would recall now
blood run . -- sifta-verify                      # chain + views + commitments + seals audit
blood run . -- sifta-anchor                      # batch local commitments → OTS calendar proof
blood run . -- sifta-predict BENJI 982820 "..."  # seal a claim about a future height
blood run . -- sifta-reveal <prediction_id>      # open it once the chain reaches the height
blood run . -- sifta-judge <prediction_id> hit   # or: miss
```

`sifta-anchor` sends one batch digest
(`SHA-256("sifta-batch-v1\n<experience_id>:<commit_hash>" lines)`) to a free
OpenTimestamps calendar and writes a standard `.ots` proof to
`sifta/receipts/<first experience_id>.ots` (magic header, version 1, OpSHA256,
digest, calendar timestamp). It is a *pending* receipt until a Bitcoin block
confirms it — no private words, no fee, no account. Needs the network; offline it
is a no-op and everything stays `local`.

## Verification

```sh
blood run . -- sifta-verify
# sifta-verify: OK — 1 experiences, 1 views, 1 commitments, 1 predictions

# Recompute the commitment independently (Python is only used to check, not to build):
python3 - <<'EOF'
import hashlib
e = open('sifta/experiences.tsv').read().strip().split('|')
c = open('sifta/commitments.tsv').read().strip().split('|')
canon = '|'.join(e[:7])
print('commit ok:', hashlib.sha256((c[3] + '\n' + canon + '\n' + c[2]).encode()).hexdigest() == c[4])
print('chain hash:', hashlib.sha256(canon.encode()).hexdigest())
EOF

# Standard OpenTimestamps tooling parses the saved proof:
#   ots info sifta/receipts/exp-982788-1.ots   (shows the batch digest + pending attestation)
#   ots upgrade sifta/receipts/exp-982788-1.ots  (later, once a block confirms it)
```

## Example row (real, written 2027-01-02 at the live tip)

The block: **height 982788**, hash `0000000000000000000082c87ec16fe96958e6660777c5973df6ec1972989b5f`,
median-time-past `1798901828` (2027-01-02 14:57 UTC). Check it:
`curl -s https://blockstream.info/api/block-height/982788`.

```
experience: exp-982788-1|982788|0000000000000000000082c87ec16fe96958e6660777c5973df6ec1972989b5f|1798901828|BISHOP: Today the Blood Live cast started keeping its memories at Bitcoin block height: every line spoken on air is written to the local SIFTA tables, stamped with that block's hash, and sealed with a salted commitment. No private words go on-chain.|397e5537bb928f65cc4fc4fe6344b4cfd0663d3c43bd71ce358a209ab5b6b0f6|0000000000000000000000000000000000000000000000000000000000000000|1798904334941
view:       exp-982788-1|BISHOP|speaker|show|BISHOP: Today the Blood Live cast started keeping its memories at Bitcoin block height: every line spoken on air is written to the local SIFTA tables, stamped with that block's hash, and sealed with a salted commitment. No private words go on-chain.|observed|broadcast|982788|982788|0|1000|144|982788|
commitment: exp-982788-1|982788|0000000000000000000082c87ec16fe96958e6660777c5973df6ec1972989b5f|40bfdbdc6a3b8337de74741e3ec9389794b9e2edddad79f3c2b9d4f80d82a657|0a164c24859d54d8d3a8fb63ef5721274a8d60cdcc550ef84afc839135cddde4|submitted
chain hash: e2b8226e874a74fe97e86e86efe415130a500912a343eb4cc73f9c39b627f0fa
OTS batch digest (file sha256 in the proof): f4b035d45af5e30d653dac2d1df6a2188c0e9ef1e4c0ad07a3d6809ede8f10f2
OTS receipt: sifta/receipts/exp-982788-1.ots  (270 bytes; calendar timestamp pending, not yet in a block)
sealed prediction (future): pred-982820-982788-1 | BENJI | opens at height 982820 | seal 91359399072d74544ea1515f26086b4afd8e9dc94d5c32e00c5529ea18ccd6fc
```

`receipt` (SHA-256 of the raw exchange) is deliberately inside the commitment, not
the words' source: edit any summary and `verify_chain` / `verify_commitment` /
`sifta-verify` fail — even the owner cannot rewrite a host's childhood silently.

## Honest limits

- The chain carries **only hashes** (commitment + later a batch digest via OTS). The
  words stay in `sifta/…tsv` on this Mac. Offline, memories still write if a cached
  block exists; no cache → no write.
- OTS receipts are **pending** until a Bitcoin block includes the calendar's
  aggregation transaction; `sifta-anchor` submits, it does not wait for confirmation.
  Use `ots upgrade` (or re-anchor later) to obtain the Bitcoin attestation.
- Every aired host line is one experience (no surprise-gated compression yet; no
  per-view corroboration / canon-vs-myth weighting beyond the `claim_kind` tag).
- The block cache is refreshed by the idle worker at most once per 10 minutes; a
  height is "the latest block we have seen", which is honest — Bitcoin is sampled
  at 10-minute beats anyway.
- `self_myth` / `private` views are supported and tested but nothing writes them
  automatically yet; they are ready for per-character memories written by hand or by
  a later show feature.

## Tests

`blood check` ok · `blood test` **168/168** (16 new SIFTA tests in `sifta_tests.blood`):
block cache ordering/dedupe, block line round-trip, UTC stamp, human translation,
lazy halving, visibility (private / self_myth / owner), hash chain + edit detection,
salted block-bound commitment, encode/parse round-trips, `append_turn` (height,
chain, salient weighting, no-invented-height), recall (faded banter gone, promise
kept, private locked, self_myth locked), `prompt_for`, sealed prediction lifecycle
and tamper detection, `verify_all` audit.
