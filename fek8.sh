#!/bin/bash
# fek8: face swap studio that runs only on this Mac.
#   ./fek8.sh setup   first time (or after changing requirements.txt)
#   ./fek8.sh         start it, then open http://127.0.0.1:7880
set -e
cd "$(dirname "$0")"

PORT=$(awk '/^server_port:/ {print $2}' config.yaml 2>/dev/null || true)
PORT=${PORT:-7880}

setup() {
  command -v brew >/dev/null || { echo "fek8 needs Homebrew: https://brew.sh"; exit 1; }
  brew list python@3.11 >/dev/null 2>&1 || brew install python@3.11
  command -v ffmpeg >/dev/null || brew install ffmpeg
  [ -x .venv/bin/python ] || "$(brew --prefix python@3.11)/bin/python3.11" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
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
  setup) setup ;;
  start) start ;;
  *) echo "Usage: ./fek8.sh [setup|start]"; exit 1 ;;
esac
