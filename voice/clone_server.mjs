#!/usr/bin/env node
// Standalone clone-voice server for Blood Live (Chatterbox-Turbo).
// Same API contract as Imperial Daily's /api/voice/* but own process/files.
//   POST /tts  {"text","profileId","speed"} -> raw Float32 PCM, x-sample-rate
//   GET  /profiles, POST /profiles, GET /profiles/:id/audio,
//   GET  /profiles/:id/export, POST /profiles/import, DELETE /profiles/:id
//   GET  /health
import { createServer } from "node:http";
import { Worker } from "node:worker_threads";
import { existsSync, mkdirSync, readFileSync, writeFileSync, rmSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

const PORT = Number(process.env.BLOOD_LIVE_VOICE_PORT || process.env.PORT || 8877);
const HOST = process.env.BLOOD_LIVE_VOICE_HOST || "127.0.0.1";
const MODEL_DIR = process.env.BLOOD_LIVE_MODEL_DIR || join(homedir(), ".config", "blood-live", "models", "chatterbox-turbo");
const PROFILE_DIR = process.env.BLOOD_LIVE_VOICE_DIR || join(homedir(), ".config", "blood-live", "voices");
const PROJ = fileURLToPath(new URL(".", import.meta.url));
const PROFILES_FILE = join(PROFILE_DIR, "profiles.json");
const WORKER_URL = new URL("./clone_worker.mjs", import.meta.url);
const LOG = process.env.BLOOD_LIVE_VOICE_LOG || "/tmp/blood-live-clone-server.log";

function log(msg) {
  try { const fs = (await import("node:fs")); } catch {}
  const line = `${new Date().toISOString().slice(11, 19)} ${msg}\n`;
  try { (require ? require("node:fs") : null)?.appendFileSync?.(LOG, line); } catch {}
  // fallback via dynamic import not needed; use sync fs
  try {
    const { appendFileSync } = await import("node:fs");
    appendFileSync(LOG, line);
  } catch {}
}

// synchronous log helper
function L(msg) {
  try {
    const { appendFileSync } = require("node:fs");
    appendFileSync(LOG, `${new Date().toISOString().slice(11, 19)} ${msg}\n`);
  } catch {
    try {
      import("node:fs").then((m) => m.appendFileSync(LOG, `${new Date().toISOString().slice(11, 19)} ${msg}\n`)).catch(() => {});
    } catch {}
  }
}

// --- profile store ---
function loadProfiles() {
  mkdirSync(PROFILE_DIR, { recursive: true });
  if (!existsSync(PROFILES_FILE)) return [];
  try { return JSON.parse(readFileSync(PROFILES_FILE, "utf8")); } catch { return []; }
}
function saveProfiles(list) {
  mkdirSync(PROFILE_DIR, { recursive: true });
  writeFileSync(PROFILES_FILE, JSON.stringify(list, null, 2));
}
function wavPath(p) { return join(PROFILE_DIR, p.wavFile); }

function wavSeconds(buf) {
  try {
    const rate = buf.readUInt32LE(24);
    return rate > 0 ? Math.round(((buf.length - 44) / 2 / rate) * 10) / 10 : undefined;
  } catch { return undefined; }
}

function modelInstalled() {
  const files = [
    "tokenizer.json", "tokenizer_config.json",
    "onnx/language_model_q4.onnx", "onnx/language_model_q4.onnx_data",
    "onnx/embed_tokens_q4.onnx", "onnx/embed_tokens_q4.onnx_data",
    "onnx/conditional_decoder.onnx", "onnx/conditional_decoder.onnx_data",
    "onnx/speech_encoder_quantized.onnx", "onnx/speech_encoder_quantized.onnx_data",
  ];
  return files.every((f) => {
    const p = join(MODEL_DIR, f);
    return existsSync(p);
  });
}

// --- worker + queue ---
let worker = null;
let nextId = 0;
const pending = new Map();
let queue = Promise.resolve();

function workerOf() {
  if (worker) return worker;
  const w = new Worker(WORKER_URL);
  w.on("message", (e) => {
    const p = pending.get(e.id);
    if (!p) return;
    pending.delete(e.id);
    p.resolve(e);
  });
  w.on("error", (err) => {
    L("worker error: " + (err?.message || err));
    for (const p of pending.values()) p.resolve({ id: 0, ok: false, error: String(err?.message || err) });
    pending.clear();
    worker = null;
  });
  worker = w;
  return w;
}

function ask(req) {
  const id = ++nextId;
  return new Promise((resolve) => {
    pending.set(id, { resolve });
    workerOf().postMessage({ ...req, id });
  });
}

function synth(text, profile, speed) {
  const run = queue.then(async () => {
    if (!modelInstalled()) throw new Error("model-not-installed");
    const clean = text.replace(/[—–]/g, ", ").trim();
    const ev = await ask({ op: "synth", text: clean, refPath: wavPath(profile), modelDir: MODEL_DIR });
    if (!ev.ok) throw new Error(ev.error);
    // time stretch
    const { timeStretch } = await import("./stretch.mjs");
    const samples = new Float32Array(ev.buf);
    const stretched = timeStretch(samples, speed, ev.rate);
    return { samples: stretched, rate: ev.rate };
  });
  queue = run.catch(() => {});
  return run;
}

// --- http helpers ---
function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

function sendJson(res, code, obj) {
  const b = Buffer.from(JSON.stringify(obj));
  res.writeHead(code, { "content-type": "application/json", "content-length": String(b.length) });
  res.end(b);
}

function parseProfileId(url) {
  const m = url.match(/^\/profiles\/([^/]+)(?:\/(audio|export))?$/);
  if (!m) return null;
  return { id: decodeURIComponent(m[1]), sub: m[2] || null };
}

const server = createServer(async (req, res) => {
  try {
    const url = req.url.split("?")[0];
    if (req.method === "GET" && url === "/health") {
      res.writeHead(200, { "content-type": "text/plain" });
      res.end("ok");
      return;
    }
    if (req.method === "GET" && url === "/profiles") {
      sendJson(res, 200, loadProfiles());
      return;
    }
    if (req.method === "POST" && url === "/profiles") {
      const body = JSON.parse(await readBody(req));
      const name = String(body?.name || "").trim().slice(0, 60);
      const transcript = String(body?.transcript || "").trim().slice(0, 500);
      if (!body?.consent) return sendJson(res, 400, { error: "consent required" });
      if (!name || !transcript || !body.wavBase64) return sendJson(res, 400, { error: "name, transcript, wavBase64 required" });
      const wav = Buffer.from(body.wavBase64, "base64");
      if (wav.length < 32000 || wav.length > 30000000) return sendJson(res, 400, { error: "invalid recording size" });
      mkdirSync(PROFILE_DIR, { recursive: true });
      const wavFile = `${randomUUID()}.wav`;
      writeFileSync(join(PROFILE_DIR, wavFile), wav, { mode: 0o600 });
      const profile = { id: randomUUID(), createdAt: new Date().toISOString(), name, transcript, wavFile, seconds: wavSeconds(wav) };
      const list = loadProfiles();
      list.push(profile);
      saveProfiles(list);
      sendJson(res, 200, profile);
      return;
    }
    if (req.method === "POST" && url === "/profiles/import") {
      const body = JSON.parse(await readBody(req));
      if (body?.openliveVoiceProfile !== 1 || !body.name || !body.transcript || !body.wavBase64) {
        return sendJson(res, 400, { error: "not an Imperial Daily voice profile file" });
      }
      const wav = Buffer.from(body.wavBase64, "base64");
      if (wav.length < 32000 || wav.length > 30000000) return sendJson(res, 400, { error: "invalid recording" });
      mkdirSync(PROFILE_DIR, { recursive: true });
      const wavFile = `${randomUUID()}.wav`;
      writeFileSync(join(PROFILE_DIR, wavFile), wav, { mode: 0o600 });
      const profile = { id: randomUUID(), createdAt: new Date().toISOString(), name: String(body.name).trim().slice(0, 60), transcript: String(body.transcript).trim().slice(0, 500), wavFile, seconds: wavSeconds(wav) };
      const list = loadProfiles();
      list.push(profile);
      saveProfiles(list);
      sendJson(res, 200, profile);
      return;
    }
    const pi = parseProfileId(url);
    if (pi) {
      const list = loadProfiles();
      const profile = list.find((p) => p.id === pi.id);
      if (!profile) return sendJson(res, 404, { error: "not found" });
      if (req.method === "GET" && pi.sub === "audio") {
        const buf = readFileSync(wavPath(profile));
        res.writeHead(200, { "content-type": "audio/wav", "content-length": String(buf.length) });
        res.end(buf);
        return;
      }
      if (req.method === "GET" && pi.sub === "export") {
        const wav = readFileSync(wavPath(profile));
        sendJson(res, 200, { openliveVoiceProfile: 1, name: profile.name, transcript: profile.transcript, wavBase64: wav.toString("base64") });
        return;
      }
      if (req.method === "DELETE" && !pi.sub) {
        const idx = list.findIndex((p) => p.id === pi.id);
        if (idx >= 0) {
          list.splice(idx, 1);
          saveProfiles(list);
          try { rmSync(wavPath(profile), { force: true }); } catch {}
        }
        sendJson(res, 200, { ok: true });
        return;
      }
      if (req.method === "GET" && !pi.sub) {
        sendJson(res, 200, profile);
        return;
      }
    }
    if (req.method === "POST" && url === "/tts") {
      const body = JSON.parse(await readBody(req));
      const text = String(body?.text || "").trim();
      if (!text) return sendJson(res, 400, { error: "text required" });
      if (!modelInstalled()) return sendJson(res, 409, { error: "model-not-installed" });
      const profile = loadProfiles().find((p) => p.id === body?.profileId);
      if (!profile) return sendJson(res, 404, { error: "profile-missing" });
      const speed = Math.min(2, Math.max(0.5, Number(body?.speed) || 1));
      try {
        const { samples, rate } = await synth(text, profile, speed);
        const buf = Buffer.from(samples.buffer, samples.byteOffset, samples.byteLength);
        res.writeHead(200, { "content-type": "application/octet-stream", "x-sample-rate": String(rate), "content-length": String(buf.length) });
        res.end(buf);
        L(`ok profile=${profile.id} text=${text.length}c`);
      } catch (e) {
        L("tts err: " + (e?.message || e));
        sendJson(res, 500, { error: String(e?.message || e) });
      }
      return;
    }
    res.writeHead(404); res.end("not found");
  } catch (e) {
    L("handler err: " + (e?.message || e));
    try { sendJson(res, 500, { error: String(e?.message || e) }); } catch {}
  }
});

server.listen(PORT, HOST, () => {
  L(`listening on ${HOST}:${PORT} modelInstalled=${modelInstalled()}`);
  console.log(`blood-live clone server listening on ${HOST}:${PORT}`);
});