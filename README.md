# Agent Skills

Pi/agent skills:

- **brief** – Answer in at most 3 short, plain-language sentences with no jargon. Invoke with `/brief`.
- **talk** – Hold an out-loud voice conversation, one question at a time. Invoke with `/talk`.
- **code-walkthrough** – Publish a plain-language walkthrough of a code change as a page that follows the code in the order it runs. Claude Code only: it publishes with the Artifact tool.
- **pr-walkthrough** – Talk a pull request through in two voices, as a page with audio, a synced transcript and screenshots. Invoke with `/pr-walkthrough 56` in Claude Code or `$pr-walkthrough 56` in Codex.
- **codex-review** – Run a repository's `code-review` skill on another model through Codex, read-only, and relay its findings. Invoke with `/codex-review` in Claude Code; needs the `codex` and `gh` commands.

## Installing

```
git clone https://github.com/karthik8u/skills ~/.agents/skills
~/.agents/skills/install.sh
```

`install.sh` links every skill here into `~/.agents/skills` (when the clone lives somewhere
else) and `~/.claude/skills`, so `git pull` updates them. It runs the `setup.sh` of each skill
that has one, which installs what that skill needs. It then installs the skills from other
people listed at the top of the script, with `npx skills add` (needs Node.js):

- **find-skills** from [vercel-labs/skills](https://github.com/vercel-labs/skills)
- **hunk-review** from [modem-dev/hunk](https://github.com/modem-dev/hunk), which also needs the [`hunk` command](https://hunk.dev/docs/start/install/)

A folder that is already at a skill's place is left alone and reported.

## The pr-walkthrough skill

`pr-walkthrough/setup.sh` installs everything the skill needs, and `install.sh` runs it:

- [uv](https://docs.astral.sh/uv/) in `~/.local/bin`, when the machine has none. It makes the
  Python environment in `~/.local/share/pr-walkthrough/venv` and brings its own Python.
- The Python packages in `requirements.txt`: [Piper](https://github.com/OHF-Voice/piper1-gpl)
  for speech, Playwright for screenshots, and a copy of `ffmpeg`.
- Playwright's Chromium.
- Piper's two voices, about 125 MB together, from
  [`rhasspy/piper-voices`](https://huggingface.co/rhasspy/piper-voices). Each file is pinned to
  one revision in `voices.json` and checked against its SHA-256. They are stored in
  `~/.cache/pr-walkthrough/voices`, or in `$WALKTHROUGH_VOICES_DIR` when that is set.
- The GitHub CLI, when a package manager can install it. Signing in (`gh auth login`) is left
  for you, and setup says so.

Building a walkthrough on a machine that has not been set up runs `setup.sh` first.

**Voices**

Piper speaks by default. Joe (CC0) speaks for the author, and Kristin (public domain) for the
reviewer. Many Piper voices, Lessac and Ryan among them, are trained on data licensed only for
research or non-commercial use. Check a voice's `MODEL_CARD` before changing `voices.json`.

[Breeze TTS 2](https://github.com/breezeblue-ai/breeze-tts) sounds far more natural, and speaks
on a machine that has it. `pr-walkthrough/setup.sh --breeze` installs it. It needs Linux with
systemd, an NVIDIA graphics card with 12 GB of memory and about 15 GB of disk. It installs:

- Breeze's server, its Python environment and its model, in `~/.local/share/breeze-tts`.
- A `breeze-tts.service` user service for the server at `http://127.0.0.1:7860`. The service is
  not started at login. The build starts it to speak and stops it again.
- In `~/.local/share/breeze-tts/voices`, a reference clip for each voice, `male.wav` for the
  author and `female.wav` for the reviewer, and `reference.txt` with the words both clips say.
  Breeze makes each missing clip from the voice's `design` in `voices.json`. Replace a clip to
  change the voice.

How each voice should sound when it reads a walkthrough is the `instruction` for its role in
`voices.json`. Breeze's model, and the speech it makes, are licensed for research and
non-commercial use only. `scripts/build --piper` speaks with Piper on a machine that has Breeze.

**Screenshots**

The build takes screenshots from a production build of the repository's app, which it makes and
serves on port 3200 with the `build` and `start` package scripts (pnpm, yarn, bun or npm, by the
lockfile). For an app that starts another way, start it and pass `--base-url <url>`.

**Output**

- Walkthroughs are written to `.agents/.cache/walkthroughs/pr-<n>/` in the repository. The
  build adds a `.gitignore` to that folder when Git does not already ignore it.
- `index.html` plays when opened in a browser. `artifact.html` is the same page for a publisher
  that adds its own document around it, as Claude Code does when it publishes a private page.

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
