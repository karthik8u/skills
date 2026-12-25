# Agent Skills

Pi/agent skills:

- **brief** – Answer in at most 3 short, plain-language sentences with no jargon. Invoke with `/brief`.
- **explain** – Explain how a system works with a clear visual and a concise walkthrough. Invoke with `$explain` in Codex.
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

## The talk skill

It runs on macOS (14 or newer on Apple silicon, 13 or newer on Intel) and on Linux with glibc 2.28
or newer. `talk/setup.sh` installs everything the skill needs, and `install.sh` runs it. To set up
only this skill, run `~/.agents/skills/talk/setup.sh`. It uses no sudo, changes no shell profile,
and can be run again at any time. It installs into `~/.local/share/claude-talk`:

- A private copy of [uv](https://docs.astral.sh/uv/), which brings its own Python.
- The Python packages in `talk/requirements.txt`, each pinned and checked against its hash.
- A [Whisper](https://github.com/SYSTRAN/faster-whisper) model, pinned to one revision and checked
  against its SHA-256: `small` (0.5 GB) on a Mac, `large-v3-turbo` (1.6 GB) on Linux. Set
  `TALK_MODEL` to use another one, which is downloaded the first time it is used.
- On x86-64 Linux with an NVIDIA graphics card, the CUDA library Whisper needs (0.6 GB).

It ends with `talk.py check`, which says what works and what does not without using the microphone.

**On a Mac**

- macOS asks for the microphone the first time the skill listens. The permission belongs to the app
  the agent runs in (Terminal, iTerm, Claude and so on), so each app asks once. If you refused, turn
  it on under System Settings > Privacy & Security > Microphone, then quit and reopen the app.
- It speaks with the voice chosen in System Settings > Accessibility > Spoken Content (Read & Speak
  on newer versions). An Enhanced or Premium voice downloaded there sounds far more natural.
  `TALK_VOICE=Samantha` picks a voice by name; `say -v '?'` lists them.

**On Linux**

- `parec`, `pacat` and `paplay` come from your package manager, and setup tells you when they are
  missing: `pulseaudio-utils` on Debian, Ubuntu and Fedora, `libpulse` on Arch. They work with
  PulseAudio and PipeWire.
- It speaks through the bundled `read-aloud`, with Breeze TTS 2 when the machine has it
  (`pr-walkthrough/setup.sh --breeze`) and with Piper otherwise. Without either, setup installs
  Piper and its Lessac voice into `~/.local/share/piper`; that voice is trained on data licensed only
  for research or non-commercial use.
- Optional `~/.config/read-aloud/config.json` for Breeze:
  `{"voice": "male", "instruction": "...", "unload_after_minutes": 10}`.
- The highlight-to-speech part of `read-aloud` (without `--worker`) assumes Hyprland (`hyprctl`,
  `wl-paste`). The talk skill does not use it.

Then try it: `~/.agents/skills/talk/talk.py ask "Can you hear me?"`
