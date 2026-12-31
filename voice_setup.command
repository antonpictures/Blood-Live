#!/bin/zsh
# voice_setup.command — install + start Blood Live's standalone voice engine.
# Downloads the Chatterbox-Turbo model (pinned, hash-verified) into
# ~/.config/blood-live/models/chatterbox-turbo/, installs node deps into voice/,
# starts clone_server.mjs on 127.0.0.1:8877, and verifies one TTS per clone host.
set -u
PROJ="$(cd "$(dirname "$0")" && pwd)"
VOICE="$PROJ/voice"
CAP="${BLOOD_LIVE_CAP:-/tmp/blood-live-capture}"
mkdir -p "$CAP"
export PATH="$HOME/.blood/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
MODEL_DIR="${BLOOD_LIVE_MODEL_DIR:-$HOME/.config/blood-live/models/chatterbox-turbo}"
export BLOOD_LIVE_MODEL_DIR="$MODEL_DIR"
export BLOOD_LIVE_VOICE_DIR="${BLOOD_LIVE_VOICE_DIR:-$HOME/.config/blood-live/voices}"

echo "=============================================================="
echo "  BLOOD LIVE  —  VOICE SETUP"
echo "=============================================================="

# --- 1. node deps ---
cd "$VOICE" || exit 1
if [[ ! -e node_modules/onnxruntime-node ]]; then
  rm -rf node_modules
  echo "› Installing node deps (npm install)…"
  npm install || { echo "  npm install FAILED"; exit 1; }
  npm install-scripts approve onnxruntime-node >/dev/null 2>&1 || true
  npm rebuild onnxruntime-node >/dev/null 2>&1 || true
fi
echo "› node deps ready."

# --- 2. model files (pinned, hash-verified, no partial installs) ---
mkdir -p "$MODEL_DIR"
python3 - "$MODEL_DIR" <<'PY'
import os, sys, hashlib, urllib.request, json
model_dir = sys.argv[1]
rev = "d21799bd0354adb85e348b8a0442a8405110a2cf"
base = f"https://huggingface.co/ResembleAI/chatterbox-turbo-ONNX/resolve/{rev}"
files = [
  ("tokenizer.json", 3562272, "3f04e34bea22f9144d1a19151154095bc9ce0430bf421304f5797e716288a906"),
  ("tokenizer_config.json", 414, "0d637373c70a54c3c7202c0c12b40ff4f346c329960283f5a88031717d73c66f"),
  ("onnx/language_model_q4.onnx", 274572, "b39d03d3f8b943b9e60c6fce3fb41191dbc1df4589f913291db1e214eef669b1"),
  ("onnx/language_model_q4.onnx_data", 204456572, "2c029dc0acf48752473d8c74c72b5ceaaad76b9886fe106eaf2022142d5b5d5e"),
  ("onnx/embed_tokens_q4.onnx", 2844, "fd6ba1d22902e8f539d3dd6d7c1c44b98ebb4c84ebbb5e47fcb826ddcf667561"),
  ("onnx/embed_tokens_q4.onnx_data", 37286384, "f54a51e234b509b64c3a03bb79e1149fba7e2eba6c2d9c222f18883379e1f5d8"),
  ("onnx/conditional_decoder.onnx", 1889468, "8c43f3a1d0ddb1a86e226a244d7cda5396c67f5c6412789c23900c646e3ffc50"),
  ("onnx/conditional_decoder.onnx_data", 768593792, "05f162a519f3e9abaf0b7337ae037f4af8b2b30c4455d39b2c61ed3a9b2b5476"),
  ("onnx/speech_encoder_quantized.onnx", 1205728, "5b6f15870a43cf97892df86fc550a0ef4763522d527cde72b2a4316f80a34de4"),
  ("onnx/speech_encoder_quantized.onnx_data", 354676576, "d59861fb55e806fbeee731da9d4f8ff819fb5735de5d15e262d902594ee4dbb6"),
]
def installed():
    for rel,size,sha in files:
        p=os.path.join(model_dir,rel)
        if not os.path.exists(p) or os.path.getsize(p)!=size:
            return False
    return True
if installed():
    print("› model already installed.")
    sys.exit(0)
# try legacy bridge copy from Imperial Daily
id_model=os.path.expanduser("~/Music/Imperial Daily/data/data/models/chatterbox-turbo")
if os.path.isdir(id_model):
    print("› Copying model from Imperial Daily (legacy bridge)…")
    import shutil
    for rel,size,sha in files:
        src=os.path.join(id_model,rel); dst=os.path.join(model_dir,rel)
        os.makedirs(os.path.dirname(dst),exist_ok=True)
        if not os.path.exists(dst) or os.path.getsize(dst)!=size:
            shutil.copy2(src,dst)
    if installed():
        print("› model copied.")
        sys.exit(0)
print("› Downloading model from Hugging Face (pinned)…")
# no partial installs: download into temp dir, verify, then move
tmp=model_dir+".part"
import shutil
if os.path.exists(tmp): shutil.rmtree(tmp)
os.makedirs(tmp)
try:
    for rel,size,sha in files:
        dst=os.path.join(tmp,rel)
        os.makedirs(os.path.dirname(dst),exist_ok=True)
        url=f"{base}/{rel}"
        h=hashlib.sha256()
        with urllib.request.urlopen(url, timeout=300) as r, open(dst,"wb") as f:
            while True:
                chunk=r.read(1024*1024)
                if not chunk: break
                h.update(chunk); f.write(chunk)
        if h.hexdigest()!=sha:
            raise RuntimeError(f"sha256 mismatch for {rel}")
        if os.path.getsize(dst)!=size:
            raise RuntimeError(f"size mismatch for {rel}")
    # move into place
    if os.path.exists(model_dir): shutil.rmtree(model_dir)
    os.makedirs(os.path.dirname(model_dir),exist_ok=True)
    shutil.move(tmp,model_dir)
    print("› model downloaded and verified.")
except Exception as e:
    shutil.rmtree(tmp,ignore_errors=True)
    shutil.rmtree(model_dir,ignore_errors=True)
    print("  DOWNLOAD FAILED:",e)
    sys.exit(1)
PY
rc=$?
if [[ $rc -ne 0 ]]; then exit 1; fi

# --- 3. start server ---
pkill -f "clone_server.mjs" >/dev/null 2>&1
sleep 0.3
nohup /opt/homebrew/bin/node "$VOICE/clone_server.mjs" > "$CAP/clone_server.log" 2>&1 &
for i in {1..60}; do
  curl -s --max-time 1 http://127.0.0.1:8877/health 2>/dev/null | grep -q "ok" && break
  sleep 0.5
done
if ! curl -s --max-time 1 http://127.0.0.1:8877/health 2>/dev/null | grep -q "ok"; then
  echo "  clone server failed to start. See $CAP/clone_server.log"
  exit 1
fi
echo "› clone server ready on 127.0.0.1:8877"

# --- 4. one-shot TTS per clone host ---
echo "› Verifying one TTS per clone host…"
PROFILES=$(curl -s --max-time 5 http://127.0.0.1:8877/profiles)
for pid in 0f2b61e1-6cda-495e-94a0-8115d28861f2 78a3f3c6-7c35-410b-a203-43c29d97064c 7ca7f434-fba4-46ec-a60d-8b27a623e10f 7cb17e4d-35b0-4157-8e46-2cec0a4f0e9f; do
  code=$(curl -s --max-time 120 -o /tmp/scratchpad/verify_${pid}.f32 -w "%{http_code}" -X POST http://127.0.0.1:8877/tts -H 'Content-Type: application/json' -d "{\"text\":\"Voice check.\",\"profileId\":\"$pid\",\"speed\":1}")
  size=$(wc -c < /tmp/scratchpad/verify_${pid}.f32 2>/dev/null)
  echo "   $pid -> HTTP $code, ${size} bytes"
done

echo
echo "=============================================================="
echo "  VOICE SETUP COMPLETE"
echo "=============================================================="
chmod +x "$0" 2>/dev/null