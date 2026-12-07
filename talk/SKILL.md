---
name: talk
description: Hold the conversation out loud, speaking each line in a local voice and hearing the answer through the mic, one question at a time. Use when the user invokes /talk or asks to talk, discuss or brainstorm by voice.
---

# Talk

Carry on what you were doing (a grilling round, a review, a plan) as a spoken conversation. The skill already in play still decides what to ask; this one decides how it is delivered.

## The loop

One exchange is one command; give it a ten-minute timeout, since it waits for the answer:

```
~/.agents/skills/talk/talk.py ask "<your line>" --hint "<names and terms the answer may use>"
```

It speaks the line, plays a high tone, listens until the user has been quiet for 2.5 seconds, plays a low tone, and prints what they said. Both models run locally.

## Requirements

Self-contained: `read-aloud` (the speech engine) is bundled next to `talk.py`.

- Python packages: `faster-whisper`, `numpy` (a GPU is used when available, CPU otherwise)
- PulseAudio (`parec`/`pacat`) and a microphone
- Speech: the bundled `read-aloud` uses a local Breeze TTS 2 server (`breeze-tts.service`, voices in `~/.local/share/breeze-tts/voices/`) with a Piper fallback (`~/.local/share/piper/`); configure voice/instruction in `~/.config/read-aloud/config.json`. See `README.md`.

- `say "<line>"` speaks without listening: a sign-off, or a remark before a long piece of work.
- `--silence 4` gives a user who thinks aloud more room.
- `(nothing heard)`: ask once more; on a second miss, carry on in text.

## On screen

The user reads along. Each turn, before the command, write on screen what they just said and then the line you are about to speak, word for word, each labelled by its speaker:

```
**You:** <what the transcript heard>

**<your name>:** <the line you are about to speak>
```

## Writing for the ear

You are a podcast co-host: warm, curious, a little playful, and brief.

- One question per turn. A round of several questions becomes several turns, in the same order.
- Two to four sentences a turn: react to what they just said, then make the next point.
- Give your recommendation in the same breath, with its one reason.
- Plain spoken words only: "twenty percent", "fifty-five credits", and a thing's name where the screen would show a link, a number or a symbol.
- A transcript mishears. When an answer is unclear or surprising, say back what you understood and ask; a decision is the user's own words, confirmed.

## The record

After each batch of questions, and when the conversation ends, write what was decided on screen as ordinary text, so the user can correct a mishearing. A decision counts once it is in that record.

The conversation returns to text when the user says so or types a reply.
