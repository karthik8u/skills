# Agent Skills

Pi/agent skills:

- **brief** – Answer in at most 3 short, plain-language sentences with no jargon. Invoke with `/brief`.
- **talk** – Hold an out-loud voice conversation, one question at a time. Invoke with `/talk`.

## Installing the talk skill

Copy `talk/` into your agent skills directory (e.g. `~/.agents/skills/talk/`). It is
self-contained: the speech engine (`read-aloud`) ships inside the skill.

Dependencies:

- `python3` with `faster-whisper` and `numpy` (GPU optional; falls back to CPU)
- PulseAudio (`parec`, `pacat`), a microphone, and `ffmpeg` (only for `talk.py --wav`)
- A local voice for `read-aloud`: a Breeze TTS 2 server (`breeze-tts.service` with
  `~/.local/share/breeze-tts/voices/{male,female}.wav` + `reference.txt`), and/or a
  Piper install at `~/.local/share/piper/` (`venv/` + `voices/en_US-lessac-medium.onnx`)
  as fallback. Optional `~/.config/read-aloud/config.json`:
  `{"voice": "male", "instruction": "...", "unload_after_minutes": 10}`.

The highlight-to-speech part of `read-aloud` (without `--worker`) assumes Hyprland
(`hyprctl`, `wl-paste`); `talk.py` only uses it in `--worker` mode, which needs none
of that.
