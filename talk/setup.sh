#!/usr/bin/env bash
# Installs everything talk needs on this Mac or Linux machine, then checks that it works.
#
# It never uses sudo and changes no shell profile. Everything goes into ~/.local/share/claude-talk,
# and on Linux without a voice, Piper goes into ~/.local/share/piper, where read-aloud looks for it.
# Run it again at any time; it leaves what is already in place alone.
set -euo pipefail

skill=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
data=$HOME/.local/share/claude-talk
venv=$data/venv
piper=$HOME/.local/share/piper
breeze=$HOME/.local/share/breeze-tts
uv_version=0.14.0
voices=https://huggingface.co/rhasspy/piper-voices/resolve/97f2183611472245675bc257b5849a85ad0e853e/en/en_US/lessac/medium

case $(uname -s)-$(uname -m) in
Darwin-arm64)
  target=aarch64-apple-darwin oldest=14
  uv_sha=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1
  ;;
Darwin-x86_64)
  target=x86_64-apple-darwin oldest=13
  uv_sha=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45
  ;;
Linux-x86_64)
  target=x86_64-unknown-linux-gnu
  uv_sha=5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9
  ;;
Linux-aarch64)
  target=aarch64-unknown-linux-gnu
  uv_sha=8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef
  ;;
*)
  echo "talk runs on macOS and Linux, on 64-bit Intel or ARM; this is $(uname -sm)." >&2
  exit 1
  ;;
esac

needed=5 # GB, for the first run
if [[ $target == *darwin ]]; then
  needed=2
  if (($(sw_vers -productVersion | cut -d. -f1) < oldest)); then
    echo "talk needs macOS $oldest or newer on this kind of Mac." >&2
    exit 1
  fi
fi
mkdir -p "$data"
free=$(($(df -Pk "$data" | awk 'NR==2 {print $4}') / 1048576))
if [[ ! -d $data/models ]] && ((free < needed)); then
  echo "The first setup needs $needed GB of free disk space; there is $free GB." >&2
  exit 1
fi

# Downloads $1 to $2, and keeps it only when its SHA-256 is $3.
fetch() {
  local sum
  if command -v curl >/dev/null; then
    curl -fLsS --retry 3 -o "$2.part" "$1"
  elif command -v wget >/dev/null; then
    wget -qO "$2.part" "$1"
  else
    echo "Neither curl nor wget is installed, and one of them is needed." >&2
    return 1
  fi
  sum=$(if command -v sha256sum >/dev/null; then sha256sum "$2.part"; else shasum -a 256 "$2.part"; fi)
  if [[ ${sum%% *} != "$3" ]]; then
    rm -f "$2.part"
    echo "The download of $1 does not match its checksum." >&2
    return 1
  fi
  mv "$2.part" "$2"
}

# uv installs the packages and brings its own Python, so the machine needs none.
# A private copy, because one already on the PATH may be another version or not run.
uv=$data/uv-$uv_version
if [[ ! -x $uv ]]; then
  echo "Downloading uv $uv_version"
  fetch "https://github.com/astral-sh/uv/releases/download/$uv_version/uv-$target.tar.gz" "$data/uv.tar.gz" "$uv_sha"
  tar -xzf "$data/uv.tar.gz" -C "$data" "uv-$target/uv"
  mv "$data/uv-$target/uv" "$uv"
  rm -rf "$data/uv.tar.gz" "${data:?}/uv-$target"
fi
export UV_PYTHON_INSTALL_DIR=$data/python UV_PYTHON_PREFERENCE=only-managed UV_NO_CONFIG=1
unset VIRTUAL_ENV

echo "Installing the Python packages into $venv"
if ! "$venv/bin/python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
  "$uv" venv --quiet --clear --python 3.12 "$venv"
fi
"$uv" pip install --quiet --only-binary :all: --require-hashes --python "$venv/bin/python" -r "$skill/requirements.txt"

if [[ $target == *linux* ]]; then
  if [[ $target == x86_64* ]] && nvidia-smi -L >/dev/null 2>&1; then
    echo "Installing the NVIDIA libraries (almost 600 MB the first time)"
    "$uv" pip install --quiet --only-binary :all: --python "$venv/bin/python" nvidia-cublas-cu12==12.9.3.13
  fi
  voice=$piper/voices/en_US-lessac-medium.onnx
  if [[ ! -f $breeze/voices/reference.txt && ! (-f $voice && -x $piper/venv/bin/python) ]]; then
    echo "Installing Piper and its voice into $piper"
    mkdir -p "$piper/voices"
    [[ -x $piper/venv/bin/python ]] || "$uv" venv --quiet --python 3.12 "$piper/venv"
    "$uv" pip install --quiet --only-binary :all: --python "$piper/venv/bin/python" piper-tts==1.8.0
    fetch "$voices/en_US-lessac-medium.onnx.json" "$voice.json" efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0
    fetch "$voices/en_US-lessac-medium.onnx" "$voice" 5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f
  fi
fi

echo "Downloading the speech recognition model, unless it is already here"
"$venv/bin/python" "$skill/talk.py" download

echo "Checking"
if ! "$venv/bin/python" "$skill/talk.py" check; then
  echo "talk is not ready yet. Fix what failed above, then run $skill/setup.sh again." >&2
  exit 1
fi
echo "Ready. Try it with your microphone: $skill/talk.py ask \"Can you hear me?\""
