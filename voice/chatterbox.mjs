// Chatterbox-Turbo on onnxruntime-node (ported from Imperial Daily voice/chatterbox.ts).
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { join } from "node:path";

const START = 6561, STOP = 6562, SILENCE = 4299, HEADS = 16, HEAD_DIM = 64, PENALTY = 1.2;
export const CHATTERBOX_RATE = 24000;
const TOKENS_PER_S = 25;

export async function loadChatterbox(dir, { lm: lmType, decoder: decType }, provider, numThreads) {
  const req = createRequire(import.meta.url);
  const ort = req("onnxruntime-node");
  const { Tokenizer } = await import(req.resolve("@huggingface/tokenizers"));
  const json = async (f) => JSON.parse(await readFile(join(dir, f), "utf8"));
  const tok = new Tokenizer(await json("tokenizer.json"), await json("tokenizer_config.json"));
  const opts = { executionProviders: [provider], intraOpNumThreads: numThreads, interOpNumThreads: 1, logSeverityLevel: 3 };
  const open = (name, d) => ort.InferenceSession.create(join(dir, "onnx", `${name}${d ? `_${d}` : ""}.onnx`), opts);
  const [embed, lm, decoder] = await Promise.all([open("embed_tokens", lmType), open("language_model", lmType), open("conditional_decoder", decType)]);
  const i64 = (a, dims = [1, a.length]) => new ort.Tensor("int64", BigInt64Array.from(a, (x) => BigInt(x)), dims);

  return {
    async voice(wav) {
      const enc = await open("speech_encoder", "quantized");
      const o = await enc.run({ audio_values: new ort.Tensor("float32", wav, [1, wav.length]) });
      await enc.release();
      return { cond: o.audio_features, prompt: o.audio_tokens.data, emb: o.speaker_embeddings, feat: o.speaker_features };
    },
    async synth(text, v) {
      const ids = tok.encode(text).ids;
      const budget = Math.min(1000, Math.round(TOKENS_PER_S * (3 + text.length / 8)));
      const cond = v.cond.data, width = v.cond.dims[2];
      const first = (await embed.run({ input_ids: i64(ids) })).inputs_embeds.data;
      const seq = cond.length / width + ids.length;
      const x0 = new Float32Array(seq * width);
      x0.set(cond); x0.set(first, cond.length);
      const kvNames = lm.inputNames.filter((n) => n.startsWith("past_key_values"));
      let feeds = { inputs_embeds: new ort.Tensor("float32", x0, [1, seq, width]) };
      for (const n of kvNames) feeds[n] = new ort.Tensor("float32", new Float32Array(0), [1, 16, 0, 64]);
      let len = seq;
      const out = [], seen = new Set([START]);
      for (let step = 0; step < budget; step++) {
        const r = await lm.run({ ...feeds, attention_mask: i64(new Array(len).fill(1)), position_ids: i64(step ? [len - 1] : Array.from({ length: len }, (_, i) => i)) });
        const logits = r.logits.data, vocab = r.logits.dims[2], base = logits.length - vocab;
        let best = -1, bestScore = -Infinity;
        for (let k = 0; k < vocab; k++) {
          let s = logits[base + k];
          if (seen.has(k)) s = s < 0 ? s * PENALTY : s / PENALTY;
          if (s > bestScore) { bestScore = s; best = k; }
        }
        if (best === STOP) break;
        out.push(best); seen.add(best);
        feeds = { inputs_embeds: (await embed.run({ input_ids: i64([best]) })).inputs_embeds };
        for (const n of kvNames) {
          const key = `present.${n.split(".").slice(1).join(".")}`;
          feeds[n] = r[key];
        }
        len++;
      }
      const tokens = [...v.prompt, ...out.map(BigInt), BigInt(SILENCE), BigInt(SILENCE), BigInt(SILENCE)];
      const wav = await decoder.run({ speech_tokens: i64(tokens), speaker_embeddings: v.emb, speaker_features: v.feat });
      return wav.waveform.data;
    },
    close: async () => { await Promise.all([embed.release(), lm.release(), decoder.release()]); },
  };
}