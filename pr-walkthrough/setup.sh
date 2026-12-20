#!/usr/bin/env bash
# Installs everything pr-walkthrough needs on this machine, then checks that it works.
#
#   setup.sh            its Python environment, Chromium for screenshots and Piper's two voices
#   setup.sh --breeze   the same, and Breeze TTS 2, the natural-sounding voice
#
# Breeze needs Linux with systemd, an NVIDIA graphics card with 12 GB of memory and about 15 GB of disk.
# Run this again at any time; it leaves what is already in place alone.
set -euo pipefail

skill=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
venv=${XDG_DATA_HOME:-$HOME/.local/share}/pr-walkthrough/venv
breeze=$HOME/.local/share/breeze-tts # the build and the talk skill both look here

# The versions of Breeze this skill was tested with.
breeze_code=58ec70c
breeze_model=3e28c5151381a722f1d8661b4118c298caa77aa4

with_breeze=0
for option in "$@"; do
  case $option in
  --breeze) with_breeze=1 ;;
  *)
    echo "usage: setup.sh [--breeze]" >&2
    exit 2
    ;;
  esac
done

fetch() {
  if command -v curl >/dev/null; then
    curl -LsSf --retry 3 --retry-all-errors "$1"
  elif command -v wget >/dev/null; then
    wget -qO- "$1"
  else
    echo "Neither curl nor wget is installed, and one of them is needed to download $1" >&2
    return 1
  fi
}

# uv makes each Python environment and brings its own Python, so the machine needs none.
export PATH=$HOME/.local/bin:$PATH
if ! command -v uv >/dev/null; then
  echo "Installing uv into ~/.local/bin"
  fetch https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh
fi

echo "Installing the Python packages into $venv"
[[ -x $venv/bin/python ]] || uv venv --quiet --python 3.12 "$venv"
uv pip install --quiet --python "$venv/bin/python" -r "$skill/requirements.txt"

echo "Installing Chromium for the screenshots"
"$venv/bin/python" -m playwright install chromium
chromium_starts() {
  "$venv/bin/python" -c 'from playwright.sync_api import sync_playwright
with sync_playwright() as p: p.chromium.launch().close()' >/dev/null 2>&1
}
# A bare Debian or Ubuntu lacks system libraries Chromium needs, which Playwright installs with apt.
if ! chromium_starts && command -v apt-get >/dev/null; then
  echo "Installing the system libraries Chromium needs"
  "$venv/bin/python" -m playwright install-deps chromium || true
fi

install_breeze() {
  local unit=$HOME/.config/systemd/user/breeze-tts.service memory
  if ! command -v systemctl >/dev/null || ! command -v nvidia-smi >/dev/null; then
    echo "Breeze TTS 2 needs Linux with systemd and an NVIDIA graphics card." >&2
    return 1
  fi
  memory=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | sort -n | tail -1)
  if ((memory < 11000)); then
    echo "Breeze TTS 2 needs a graphics card with 12 GB of memory; this one has $memory MiB." >&2
    return 1
  fi

  mkdir -p "$breeze"
  if [[ ! -d $breeze/repo/.git ]]; then
    echo "Downloading the Breeze TTS server"
    git clone --quiet https://github.com/breezeblue-ai/breeze-tts "$breeze/repo"
    git -C "$breeze/repo" checkout --quiet "$breeze_code"
  fi
  echo "Installing the Breeze TTS server's Python packages (several GB the first time)"
  [[ -x $breeze/venv/bin/python ]] || uv venv --quiet --python 3.12 "$breeze/venv"
  uv pip install --quiet --python "$breeze/venv/bin/python" -r "$breeze/repo/requirements.txt"

  # The download continues one that was cut short, and fetches nothing that is already complete.
  echo "Downloading the Breeze TTS 2 voice model (7 GB the first time)"
  "$breeze/venv/bin/hf" download BreezeBlue/Breeze-TTS-2 --revision "$breeze_model" \
    --local-dir "$breeze/breeze-tts-2" --quiet >/dev/null

  # The service is not started at login: the model holds 8 GB of the graphics card's memory, so
  # the build starts it to speak and stops it again.
  if [[ ! -f $unit ]]; then
    mkdir -p "$(dirname "$unit")"
    cat >"$unit" <<'UNIT'
[Unit]
Description=Breeze TTS 2 local speech server

[Service]
WorkingDirectory=%h/.local/share/breeze-tts/repo
ExecStart=%h/.local/share/breeze-tts/venv/bin/python -m breeze_infer.api %h/.local/share/breeze-tts/breeze-tts-2 --host 127.0.0.1 --port 7860
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload
  fi
}

if ((with_breeze)); then
  install_breeze
fi

# The last step downloads Piper's voices, starts Chromium once to prove it runs, and has Breeze
# make any voice clip of its own that is missing.
"$venv/bin/python" "$skill/scripts/build.py" --setup

# The skill reads the pull request with the GitHub CLI.
if ! command -v gh >/dev/null; then
  echo "Installing the GitHub CLI"
  as_root() {
    if ((EUID == 0)); then "$@"; elif command -v sudo >/dev/null; then sudo "$@"; else return 1; fi
  }
  if command -v brew >/dev/null; then
    brew install gh || true
  elif command -v pacman >/dev/null; then
    as_root pacman -S --needed --noconfirm github-cli || true
  elif command -v apt-get >/dev/null; then
    as_root apt-get install -y gh || true
  elif command -v dnf >/dev/null; then
    as_root dnf install -y gh || true
  fi
fi
if ! command -v gh >/dev/null; then
  echo "One step is left for you: install the GitHub CLI (https://cli.github.com), then run: gh auth login"
# Only the active github.com account matters; another host's expired sign-in does not.
elif ! gh auth status --active --hostname github.com >/dev/null 2>&1; then
  echo "One step is left for you: sign the GitHub CLI in with: gh auth login"
fi
