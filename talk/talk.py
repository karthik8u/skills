#!/usr/bin/env python3
"""Speak a line with the local read-aloud voice, then print what the person answered.

  talk.py ask "question"   speak, listen on the default mic, print the transcript
  talk.py say "line"       speak only
  talk.py listen           listen only

Both models run locally: read-aloud's voice (bundled alongside this script) and
Whisper. Requires the Python packages faster-whisper and numpy, pactl/PulseAudio,
and ffmpeg (only for --wav). When ~/.local/share/claude-talk/venv exists, the script
runs under its Python, so the packages can live there.
"""
import argparse
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

RATE = 16000
VENV = Path.home() / ".local/share/claude-talk/venv"

if (VENV / "bin/python").exists() and Path(sys.prefix) != VENV:
    os.execv(VENV / "bin/python", [str(VENV / "bin/python"), *sys.argv])


def find_read_aloud():
    """Prefer the copy bundled in this skill; fall back to a system install."""
    for candidate in (Path(__file__).resolve().parent / "read-aloud",
                      Path.home() / ".local/bin/read-aloud"):
        if candidate.exists():
            return candidate
    sys.exit("read-aloud not found: expected it next to talk.py or in ~/.local/bin")


READ_ALOUD = find_read_aloud()


def use_gpu_libraries():
    """Whisper's GPU build finds cuBLAS and cuDNN only through LD_LIBRARY_PATH."""
    if os.environ.get("TALK_LIBS"):
        return
    libs = [str(p) for p in Path(sys.prefix).glob("lib/python*/site-packages/nvidia/*/lib")]
    path = ":".join(libs + [os.environ.get("LD_LIBRARY_PATH", "")]).strip(":")
    os.execve(sys.executable, [sys.executable, *sys.argv],
              dict(os.environ, LD_LIBRARY_PATH=path, TALK_LIBS="1"))


def say(text):
    """Blocks until the line has been spoken."""
    result = subprocess.run([str(READ_ALOUD), "--worker"], input=text, text=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode:
        print(f"speech failed: {result.stderr.strip()[-300:]}", file=sys.stderr)


def tone(hertz, seconds=0.12):
    """A short cue: high when listening starts, low when it ends."""
    import numpy as np
    t = np.arange(int(24000 * seconds)) / 24000
    wave = (np.sin(2 * math.pi * hertz * t) * np.hanning(t.size) * 6000).astype("<i2")
    subprocess.run(["pacat", "--raw", "--rate=24000", "--format=s16le", "--channels=1",
                    "--client-name=talk"], input=wave.tobytes(), check=False)


def listen(wait_s, silence_s, max_s):
    """Record from the default mic until the speaker has been quiet for silence_s."""
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    def has_speech(samples):
        return bool(get_speech_timestamps(samples, VadOptions(min_speech_duration_ms=150)))

    mic = subprocess.Popen(["parec", "--raw", f"--rate={RATE}", "--format=s16le",
                            "--channels=1", "--client-name=talk"], stdout=subprocess.PIPE)
    step = RATE * 3 // 10  # check every 0.3 s
    audio = np.zeros(0, dtype=np.float32)
    started_at = time.monotonic()
    spoke = False
    try:
        while True:
            data = mic.stdout.read(step * 2)
            if not data:
                break
            audio = np.concatenate([audio, np.frombuffer(data, "<i2").astype(np.float32) / 32768])
            elapsed = time.monotonic() - started_at
            tail = audio[-int(RATE * silence_s):]
            if has_speech(tail):
                spoke = True
            elif spoke and audio.size >= RATE * silence_s:
                break
            if (not spoke and elapsed > wait_s) or elapsed > max_s:
                break
    finally:
        mic.terminate()
    return audio if spoke else None


def load_model():
    from faster_whisper import WhisperModel
    name = os.environ.get("TALK_MODEL", "large-v3-turbo")
    try:
        return WhisperModel(name, device="cuda", compute_type="float16")
    except Exception as error:  # no usable GPU: slower, same words
        print(f"GPU unavailable ({error}); transcribing on the CPU", file=sys.stderr)
        return WhisperModel(name, device="cpu", compute_type="int8")


def transcribe(model, audio, hint):
    segments, _ = model.transcribe(audio, language=os.environ.get("TALK_LANGUAGE", "en"),
                                   vad_filter=True, initial_prompt=hint or None)
    return " ".join(segment.text.strip() for segment in segments).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["ask", "say", "listen"])
    parser.add_argument("text", nargs="?", default="")
    parser.add_argument("--wait", type=float, default=60, help="seconds to wait for a first word")
    parser.add_argument("--silence", type=float, default=2.5, help="quiet seconds that end the answer")
    parser.add_argument("--max", type=float, default=420, help="longest answer, in seconds")
    parser.add_argument("--hint", help="words likely to come up, to help spell them right")
    parser.add_argument("--wav", help="transcribe this file instead of the mic (for testing)")
    args = parser.parse_args()

    if args.action == "say":
        say(args.text)
        return
    use_gpu_libraries()

    loaded = {}
    loader = threading.Thread(target=lambda: loaded.update(model=load_model()))
    loader.start()  # the model loads while the line is spoken
    if args.action == "ask":
        say(args.text)

    if args.wav:
        import numpy as np
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", args.wav, "-f", "s16le", "-ac", "1",
                              "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
        audio = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    else:
        tone(880)
        audio = listen(args.wait, args.silence, args.max)
        tone(440)
    loader.join()
    if audio is None:
        print("(nothing heard)")
        return
    print(transcribe(loaded["model"], audio, args.hint) or "(nothing heard)")


if __name__ == "__main__":
    main()
