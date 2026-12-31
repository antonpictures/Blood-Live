// Clone worker: Chatterbox-Turbo synthesis off the server's event loop (ported).
import { statSync } from "node:fs";
import { parentPort } from "node:worker_threads";
import { createRequire } from "node:module";
import { CHATTERBOX_RATE, loadChatterbox } from "./chatterbox.mjs";

const req = createRequire(import.meta.url);

let ts = null;
let tsDir = "";
const tsVoices = new Map();

function voiceKey(path) {
  try { const s = statSync(path); return `${path}:${s.size}:${s.mtimeMs}`; }
  catch { return path; }
}

async function synthTs(text, refPath, modelDir) {
  if (!ts || tsDir !== modelDir) {
    if (ts) await ts.close().catch(() => {});
    ts = await loadChatterbox(modelDir, { lm: "q4", decoder: "" }, "cpu", 4);
    tsDir = modelDir;
    tsVoices.clear();
  }
  const key = voiceKey(refPath);
  let v = tsVoices.get(key);
  if (!v) {
    const sherpa = req("sherpa-onnx-node");
    const ref = sherpa.readWave(refPath, false);
    const wav = ref.sampleRate === CHATTERBOX_RATE ? ref.samples : new sherpa.LinearResampler(ref.sampleRate, CHATTERBOX_RATE).flush(ref.samples);
    v = await ts.voice(wav);
    tsVoices.set(key, v);
  }
  return ts.synth(text, v);
}

async function handle(r) {
  const port = parentPort;
  if (r.op === "close") {
    if (ts) await ts.close().catch(() => {});
    ts = null; tsDir = ""; tsVoices.clear();
    port.postMessage({ id: r.id, ok: true, buf: new ArrayBuffer(0), rate: CHATTERBOX_RATE, engine: "ts" });
    return;
  }
  try {
    const samples = await synthTs(r.text, r.refPath, r.modelDir);
    const copy = samples.slice();
    port.postMessage({ id: r.id, ok: true, buf: copy.buffer, rate: CHATTERBOX_RATE, engine: "ts" }, [copy.buffer]);
  } catch (e) {
    port.postMessage({ id: r.id, ok: false, error: e instanceof Error ? e.message : String(e) });
  }
}

parentPort.on("message", (r) => { void handle(r); });