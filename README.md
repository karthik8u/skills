# Agent Skills

Pi/agent skills:

- **brief** – Answer in at most 3 short, plain-language sentences with no jargon. Invoke with `/brief`.
- **talk** – Hold an out-loud voice conversation, one question at a time. Invoke with `/talk`.
- **code-walkthrough** – Publish a plain-language walkthrough of a code change as a page that follows the code in the order it runs. Claude Code only: it publishes with the Artifact tool.
- **codex-review** – Run a repository's `code-review` skill on another model through Codex, read-only, and relay its findings. Invoke with `/codex-review` in Claude Code; needs the `codex` and `gh` commands.

## Installing

```
git clone https://github.com/karthik8u/skills ~/.agents/skills
~/.agents/skills/install.sh
```

`install.sh` links every skill here into `~/.agents/skills` (when the clone lives somewhere
else) and `~/.claude/skills`, so `git pull` updates them. It then installs the skills from
other people listed at the top of the script, with `npx skills add` (needs Node.js):

- **find-skills** from [vercel-labs/skills](https://github.com/vercel-labs/skills)
- **hunk-review** from [modem-dev/hunk](https://github.com/modem-dev/hunk), which also needs the [`hunk` command](https://hunk.dev/docs/start/install/)

A folder that is already at a skill's place is left alone and reported.

## Installing the talk skill

Copy `talk/` into your agent skills directory (e.g. `~/.agents/skills/talk/`). It is
self-contained: the speech engine (`read-aloud`) ships inside the skill.

Dependencies:

- `python3` with `faster-whisper` and `numpy` (GPU optional; falls back to CPU). When
  `~/.local/share/claude-talk/venv` exists, `talk.py` runs under its Python, so the
  packages can live there.
- PulseAudio (`parec`, `pacat`), a microphone, and `ffmpeg` (only for `talk.py --wav`)
- A local voice for `read-aloud`: a Breeze TTS 2 server (`breeze-tts.service` with
  `~/.local/share/breeze-tts/voices/{male,female}.wav` + `reference.txt`), and/or a
  Piper install at `~/.local/share/piper/` (`venv/` + `voices/en_US-lessac-medium.onnx`)
  as fallback. Optional `~/.config/read-aloud/config.json`:
  `{"voice": "male", "instruction": "...", "unload_after_minutes": 10}`.

The highlight-to-speech part of `read-aloud` (without `--worker`) assumes Hyprland
(`hyprctl`, `wl-paste`); `talk.py` only uses it in `--worker` mode, which needs none
of that.
