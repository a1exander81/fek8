#!/bin/bash
# fek8 ("fake it"): runs only on this Mac.
#   ./fek8.sh check   does this Mac meet the requirements? (setup runs it too)
#   ./fek8.sh setup   first time, and after updating fek8 (installs requirements-mac.txt)
#   ./fek8.sh         start it, then open http://127.0.0.1:7880
set -e
cd "$(dirname "$0")"

PORT=$(awk '/^server_port:/ {print $2}' config.yaml 2>/dev/null || true)
PORT=${PORT:-7880}

# What fek8 needs (see "What you need" in docs/run-on-mac.md):
# - Apple silicon, macOS 14 or later: torch 2.14.0 and onnxruntime 1.32.0 (requirements-mac.txt) ship
#   only for Apple silicon on macOS 14 and later
# - 8 GB memory: one 1080p swap peaks at about 2 GB (Fast, Fair), 3.9 GB (Pro), 5 GB (Ultra)
# - 15 GB free: about 5.4 GB of models, 1.7 GB of Python packages, plus Homebrew tools and results
MIN_MACOS=14
MIN_RAM_GB=8
GOOD_RAM_GB=16
MIN_DISK_GB=15

check() {
  local fail=0 note=0
  local g='' y='' r='' n=''
  [ -t 1 ] && { g=$'\033[32m'; y=$'\033[33m'; r=$'\033[31m'; n=$'\033[0m'; }   # colour only in Terminal
  ok()   { printf '  %s✓%s %s\n' "$g" "$n" "$1"; }
  todo() { printf '  %s!%s %s\n' "$y" "$n" "$1"; note=1; }
  no()   { printf '  %s✗%s %s\n' "$r" "$n" "$1"; fail=1; }

  echo "Checking this Mac for fek8:"
  if [ "$(uname -s)" != Darwin ]; then no "This isn't a Mac. fek8 runs on macOS only."; return 1; fi

  local ver major
  ver=$(sw_vers -productVersion); major=${ver%%.*}
  if [ "$major" -ge "$MIN_MACOS" ]; then ok "macOS $ver"
  else no "macOS $ver: fek8 needs macOS $MIN_MACOS (Sonoma) or later. Update in System Settings › General › Software Update."; fi

  local chip
  chip=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "this processor")
  if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
    no "$chip: fek8 needs a Mac with Apple silicon (M1 or later). Intel Macs aren't supported."
  elif [ "$(sysctl -n sysctl.proc_translated 2>/dev/null)" = 1 ]; then
    no "$chip, but Terminal is running under Rosetta. Quit Terminal, find it in Finder › Applications › Utilities, choose File › Get Info, untick \"Open using Rosetta\", and open it again."
  else ok "$chip"; fi

  local ram
  ram=$(( $(sysctl -n hw.memsize) / 1073741824 ))
  if [ "$ram" -ge "$GOOD_RAM_GB" ]; then ok "$ram GB memory"
  elif [ "$ram" -ge "$MIN_RAM_GB" ]; then todo "$ram GB memory: enough for Fast and Fair. Pro, Ultra and long videos may be slow; $GOOD_RAM_GB GB is recommended."
  else no "$ram GB memory: fek8 needs at least $MIN_RAM_GB GB."; fi

  # once the models and packages are in place, only room for results is still needed
  local free need=$MIN_DISK_GB
  free=$(df -k . | awk 'NR==2 {print int($4 / 1048576)}')
  if [ -x .venv/bin/python ] && [ -f models/inswapper_128.onnx ]; then need=3; fi
  if [ "$free" -ge "$need" ]; then ok "$free GB free disk space"
  else no "$free GB free disk space: fek8 needs about $need GB. Free some space and check again."; fi

  if xcode-select -p >/dev/null 2>&1; then ok "Apple's Command Line Tools"
  else todo "Apple's Command Line Tools aren't installed yet. Installing Homebrew adds them, or run: xcode-select --install"; fi
  if command -v brew >/dev/null; then ok "Homebrew"
  else todo "Homebrew isn't installed yet. See step 2 of docs/run-on-mac.md, or https://brew.sh"; fi

  echo
  if [ "$fail" = 1 ]; then echo "This Mac can't run fek8 yet: fix the ✗ items above."; return 1
  elif [ "$note" = 1 ]; then echo "This Mac can run fek8. See the ! notes above."
  else echo "This Mac is ready for fek8."; fi
}

setup() {
  check || { echo "Setup stopped. Nothing was installed."; exit 1; }
  echo
  command -v brew >/dev/null || { echo "fek8 needs Homebrew: https://brew.sh"; exit 1; }
  brew list python@3.11 >/dev/null 2>&1 || brew install python@3.11
  xcode-select -p >/dev/null 2>&1 || { echo "fek8 needs Apple's Command Line Tools to build a package. Run: xcode-select --install"; exit 1; }
  command -v ffmpeg >/dev/null || brew install ffmpeg
  [ -x .venv/bin/python ] || "$(brew --prefix python@3.11)/bin/python3.11" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  # fek8 once used onnxruntime-silicon; it installs into the same folder as the official onnxruntime
  # that replaced it, so it has to go first
  if .venv/bin/python -m pip show onnxruntime-silicon >/dev/null 2>&1; then
    .venv/bin/python -m pip uninstall -y onnxruntime-silicon
  fi
  # exact versions, each checked against its checksum (see requirements-mac.in)
  .venv/bin/python -m pip install --require-hashes -r requirements-mac.txt
  mkdir -p models output temp
  if [ ! -f config.yaml ]; then
    provider=cpu; [ "$(uname -m)" = "arm64" ] && provider=coreml
    printf 'server_name: 127.0.0.1\nserver_port: 7880\nserver_share: false\nprovider: %s\n' "$provider" > config.yaml
  fi
  echo "fek8 is set up. Start it with: ./fek8.sh"
}

start() {
  [ -x .venv/bin/python ] || { echo "Run ./fek8.sh setup first."; exit 1; }
  if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $PORT is already in use (fek8 may be running already). See what holds it: lsof -nP -iTCP:$PORT -sTCP:LISTEN"
    exit 1
  fi
  # no analytics or update checks; verify HTTPS with a current certificate bundle
  export GRADIO_ANALYTICS_ENABLED=False NO_ALBUMENTATIONS_UPDATE=1 HF_HUB_DISABLE_TELEMETRY=1
  export SSL_CERT_FILE="$(.venv/bin/python -m certifi)"
  echo "fek8: http://127.0.0.1:$PORT  (Ctrl+C to stop)"
  exec .venv/bin/python run.py
}

case "${1:-start}" in
  check) check ;;
  setup) setup ;;
  start) start ;;
  *) echo "Usage: ./fek8.sh [check|setup|start]"; exit 1 ;;
esac
