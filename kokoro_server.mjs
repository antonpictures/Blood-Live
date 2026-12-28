#!/usr/bin/env node
// Local Kokoro TTS server for Blood Live (ICEMAN's British voice).
// Uses the kokoro-js package installed with Imperial Daily; loads the model once
// (~0.3 s warm) and returns raw Float32 mono PCM at 24 kHz.
//   POST /tts  {"text": "...", "voice": "bm_george"}  -> application/octet-stream
import { createServer } from "node:http";
import { appendFileSync } from "node:fs";

const PORT = 8765;
const KOKORO_URL = "file:///Users/ioanganton/Music/Imperial%20Daily/node_modules/.pnpm/kokoro-js@1.2.1_@types+node@22.20.4/node_modules/kokoro-js/dist/kokoro.js";
const LOG = "/tmp/blood-live-kokoro-server.log";

function log(msg) {
  try { appendFileSync(LOG, `${new Date().toISOString().slice(11, 19)} ${msg}\n`); } catch {}
}

let tts = null;
let chain = Promise.resolve();
try {
  const { KokoroTTS } = await import(KOKORO_URL);
  const t0 = Date.now();
  tts = await KokoroTTS.from_pretrained("onnx-community/Kokoro-82M-v1.0-ONNX", { dtype: "q8", device: "cpu" });
  log(`model loaded in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
} catch (e) {
  log(`model load failed: ${e?.message || e}`);
  process.exit(1);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

const server = createServer(async (req, res) => {
  try {
    if (req.method === "GET" && req.url === "/health") {
      res.writeHead(200, { "content-type": "text/plain" });
      res.end("ok");
      return;
    }
    if (req.method !== "POST" || req.url !== "/tts") {
      res.writeHead(404); res.end("not found"); return;
    }
    const body = JSON.parse(await readBody(req));
    const text = String(body?.text || "").trim();
    const voice = String(body?.voice || "bm_george");
    if (!text) { res.writeHead(400); res.end("text required"); return; }
    const job = chain.then(async () => {
      const audio = await tts.generate(text, { voice });
      const f32 = audio.audio;
      return { buf: Buffer.from(f32.buffer, f32.byteOffset, f32.byteLength), rate: audio.sampling_rate || 24000 };
    });
    chain = job.catch(() => {});
    const { buf, rate } = await job;
    res.writeHead(200, { "content-type": "application/octet-stream", "x-sample-rate": String(rate), "content-length": String(buf.length) });
    res.end(buf);
    log(`ok voice=${voice} text=${text.length}c -> ${(buf.length / 4 / rate).toFixed(2)}s`);
  } catch (e) {
    log(`err ${e?.message || e}`);
    res.writeHead(500); res.end(String(e?.message || e));
  }
});

server.listen(PORT, "127.0.0.1", () => log(`listening on 127.0.0.1:${PORT}`));
