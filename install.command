#!/bin/zsh
# Blood Live — first-run installer (Apple-style: double-click once).
# 1) puts STATION on your Desktop; 2) checks/install the Python helpers;
# 3) tells you the one click that starts the show.
set -u
PROJ="$(cd "$(dirname "$0")" && pwd)"
PY="/usr/local/bin/python3"
[[ -x "$PY" ]] || PY="$(command -v python3)"

echo "=============================================================="
echo "  BLOOD LIVE — first-time setup"
echo "=============================================================="

# 1. Desktop shortcut
cp "$PROJ/STATION.command" "$HOME/Desktop/STATION.command" && chmod +x "$HOME/Desktop/STATION.command"
echo "› STATION shortcut installed on your Desktop."

# 2. Python helpers
MISSING=$("$PY" - <<'PY' 2>/dev/null
mods = ['numpy','scipy','sounddevice','faster_whisper','TikTokLive','websocket']
miss=[]
for m in mods:
    try:
        __import__(m)
    except Exception:
        miss.append(m)
print(' '.join(miss))
PY
)
if [[ -n "${MISSING:-}" ]]; then
  echo "› Installing helper packages ($MISSING)…"
  "$PY" -m pip install --quiet -r "$PROJ/requirements.txt" || echo "  (pip failed — helpers will still fall back gracefully)"
else
  echo "› Python helpers already installed."
fi

# 3. Owner name/brand defaults (first run only; George's station keeps ANTON)
if [[ ! -s "$PROJ/owner_name.txt" ]]; then
  "$PY" - "$PROJ" <<'PYEOF'
import getpass, os, re, subprocess, sys
proj = sys.argv[1]
name = ''
try:
    name = subprocess.run(['id', '-F'], capture_output=True, text=True, timeout=3).stdout.strip()
except Exception:
    pass
name = name or getpass.getuser() or 'Owner'
open(os.path.join(proj, 'owner_name.txt'), 'w').write(name + '\n')
low = name.lower()
handle = 'igeorgeanton' if low.startswith('george') else (re.sub(r'[^a-z0-9]', '', low) or 'owner')
open(os.path.join(proj, 'owner_handle.txt'), 'w').write(handle + '\n')
brand = os.path.join(proj, 'brand.txt')
try:
    if 'george' not in low and open(brand).read().strip() == 'GEORGE ANTON LIVE':
        open(brand, 'w').write(name.upper() + ' LIVE\n')
except Exception:
    pass
print(f"› Owner detected from this Mac: {name} (@{handle})")
PYEOF
fi

echo
echo "Next: double-click STATION on your Desktop."
echo "On first launch the station listens for a few words and clones YOUR voice"
echo "into Dario — then the show starts with you."
echo "=============================================================="
sleep 2
