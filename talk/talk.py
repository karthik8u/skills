#!/usr/bin/env python3
"""Speak a line with the local read-aloud voice, then print what the person answered.

  talk.py ask "question"   speak, listen on the default mic, print the transcript
  talk.py say "line"       speak only
  talk.py listen           listen only
  talk.py check            say what works on this machine, without using the mic

Speech and Whisper both run locally. setup.sh installs what this needs into
~/.local/share/claude-talk, and the script runs under the Python there when it exists.
Linux records and plays with parec and pacat, and speaks with the bundled read-aloud.
macOS records and plays with the sounddevice package, and speaks with the built-in voice.
"""
import argparse
import ctypes
import hashlib
import importlib.util
import math
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

RATE = 16000
MAC = sys.platform == "darwin"
DATA = Path.home() / ".local/share/claude-talk"
VENV = DATA / "venv"
SETUP = Path(__file__).resolve().parent / "setup.sh"
PIPER = Path.home() / ".local/share/piper"  # where read-aloud looks for its voices
BREEZE = Path.home() / ".local/share/breeze-tts"

# Whisper models setup.sh downloads: repository, revision, SHA-256 of model.bin.
MODELS = {
    "small": ("Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120",
              "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    "large-v3-turbo": ("mobiuslabsgmbh/faster-whisper-large-v3-turbo",
                       "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
                       "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"),
}
# On a Mac Whisper runs on the CPU, so the default there is a model that is quick on it.
MODEL = os.environ.get("TALK_MODEL") or ("small" if MAC else "large-v3-turbo")
# Left to choose, PortAudio may take buffers of under a millisecond on macOS. Those can stall, and
# the speaker then repeats the last sound until the stream ends. This many seconds is plenty.
MAC_LATENCY = 0.1
MIC_SETTINGS = ("System Settings > Privacy & Security > Microphone: turn on the app this runs in "
                "(Terminal, iTerm, Claude...), then quit and reopen that app")

if (VENV / "bin/python").exists() and Path(sys.prefix) != VENV:
    os.execv(VENV / "bin/python", [str(VENV / "bin/python"), *sys.argv])


def find_read_aloud():
    """Prefer the copy bundled in this skill; fall back to a system install."""
    for candidate in (Path(__file__).resolve().parent / "read-aloud",
                      Path.home() / ".local/bin/read-aloud"):
        if candidate.exists():
            return candidate
    sys.exit("read-aloud not found: expected it next to talk.py or in ~/.local/bin")


def use_gpu_libraries():
    """Whisper's GPU build finds cuBLAS only through LD_LIBRARY_PATH."""
    if MAC or os.environ.get("TALK_LIBS"):
        return
    libs = [str(p) for p in Path(sys.prefix).glob("lib/python*/site-packages/nvidia/*/lib")]
    path = ":".join(libs + [os.environ.get("LD_LIBRARY_PATH", "")]).strip(":")
    os.execve(sys.executable, [sys.executable, *sys.argv],
              dict(os.environ, LD_LIBRARY_PATH=path, TALK_LIBS="1"))


def say(text):
    """Blocks until the line has been spoken."""
    if MAC:
        voice = os.environ.get("TALK_VOICE")  # otherwise the system voice
        command = ["say", *(["-v", voice] if voice else [])]
    else:
        command = [sys.executable, str(find_read_aloud()), "--worker"]
    result = subprocess.run(command, input=text, text=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode:
        print(f"speech failed: {result.stderr.strip()[-300:]}", file=sys.stderr)


def play(wave, rate):
    """Play mono 16-bit samples."""
    if MAC:
        import sounddevice
        sounddevice.play(wave, rate, latency=MAC_LATENCY)
        time.sleep(len(wave) / rate + 2 * MAC_LATENCY)
        sounddevice.stop()  # by the clock, so that a stalled stream cannot go on sounding
    else:
        subprocess.run(["pacat", "--raw", f"--rate={rate}", "--format=s16le", "--channels=1",
                        "--client-name=talk"], input=wave.tobytes(), check=False)


def tone(hertz, seconds=0.12):
    """A short cue: high when listening starts, low when it ends."""
    import numpy as np
    t = np.arange(int(24000 * seconds)) / 24000
    play((np.sin(2 * math.pi * hertz * t) * np.hanning(t.size) * 6000).astype("<i2"), 24000)


class PulseMic:
    """The default PulseAudio or PipeWire source, as mono 16-bit samples."""

    def __init__(self):
        self.process = subprocess.Popen(
            ["parec", "--raw", f"--rate={RATE}", "--format=s16le", "--channels=1",
             "--client-name=talk"], stdout=subprocess.PIPE)

    def read(self, samples):
        return self.process.stdout.read(samples * 2)

    def close(self):
        self.process.terminate()


class MacMic:
    """The default macOS input, as mono 16-bit samples."""

    def __init__(self):
        import sounddevice
        self.blocks = queue.Queue()
        self.pending = b""
        try:
            self.stream = sounddevice.RawInputStream(
                samplerate=RATE, channels=1, dtype="int16", latency=MAC_LATENCY,
                callback=lambda data, *_: self.blocks.put(bytes(data)))
            self.stream.start()
        except sounddevice.PortAudioError as error:
            sys.exit(f"cannot open the microphone: {error}\n{MIC_SETTINGS}")

    def read(self, samples):
        while len(self.pending) < samples * 2:
            try:
                self.pending += self.blocks.get(timeout=5)
            except queue.Empty:  # the microphone went away
                return b""
        data, self.pending = self.pending[:samples * 2], self.pending[samples * 2:]
        return data

    def close(self):
        self.stream.close()


def listen(wait_s, silence_s, max_s):
    """Record from the default mic until the speaker has been quiet for silence_s."""
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    def has_speech(samples):
        return bool(get_speech_timestamps(samples, VadOptions(min_speech_duration_ms=150)))

    mic = MacMic() if MAC else PulseMic()
    step = RATE * 3 // 10  # check every 0.3 s
    audio = np.zeros(0, dtype=np.float32)
    started_at = time.monotonic()
    spoke = False
    try:
        while True:
            data = mic.read(step)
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
        mic.close()
    if MAC and not audio.any():  # macOS sends pure silence instead of an error
        print(f"the microphone sent only silence. {MIC_SETTINGS}", file=sys.stderr)
    return audio if spoke else None


def load_model():
    if MAC:
        os.environ.setdefault("CT2_VERBOSE", "-1")  # errors only, without its tips
    from faster_whisper import WhisperModel
    local = DATA / "models" / MODEL
    name = str(local) if local.exists() else MODEL  # any other model is fetched on first use
    if MAC:
        return WhisperModel(name, device="cpu", compute_type="int8")
    try:
        return WhisperModel(name, device="cuda", compute_type="float16")
    except Exception as error:  # no usable GPU: slower, same words
        print(f"GPU unavailable ({error}); transcribing on the CPU", file=sys.stderr)
        return WhisperModel(name, device="cpu", compute_type="int8")


def transcribe(model, audio, hint):
    segments, _ = model.transcribe(audio, language=os.environ.get("TALK_LANGUAGE", "en"),
                                   vad_filter=True, initial_prompt=hint or None)
    return " ".join(segment.text.strip() for segment in segments).strip()


def download_model():
    """Fetch the default model once; the folder appears only when it is complete and verified."""
    from huggingface_hub import snapshot_download
    final = DATA / "models" / MODEL
    if MODEL not in MODELS or final.exists():
        return
    repository, revision, expected = MODELS[MODEL]
    partial = final.with_name(MODEL + ".partial")  # a download that was cut short continues here
    snapshot_download(repository, revision=revision, local_dir=partial)
    with (partial / "model.bin").open("rb") as file:
        digest = hashlib.sha256()
        while block := file.read(1 << 20):
            digest.update(block)
    if digest.hexdigest() != expected:
        shutil.rmtree(partial)
        sys.exit(f"the download of {repository} is damaged; run setup.sh again")
    shutil.rmtree(partial / ".cache", ignore_errors=True)
    partial.rename(final)


def mac_mic_permission():
    """What macOS has decided for the app this runs in. Asking does not open the mic."""
    objc = ctypes.CDLL("/usr/lib/libobjc.dylib")
    av = ctypes.CDLL("/System/Library/Frameworks/AVFoundation.framework/AVFoundation")
    objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
    send = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_void_p)(("objc_msgSend", objc))
    status = send(objc.objc_getClass(b"AVCaptureDevice"),
                  objc.sel_registerName(b"authorizationStatusForMediaType:"),
                  ctypes.c_void_p.in_dll(av, "AVMediaTypeAudio"))
    return ("not asked yet", "restricted", "denied", "allowed")[status]


def check():
    """Print what works and what does not. Returns whether everything does."""
    works = True

    def report(ok, what, fix=""):
        nonlocal works
        works = works and ok
        print(f"{'ok    ' if ok else 'FAILED'}  {what}{'' if ok or not fix else ': ' + fix}")

    if MAC:
        import sounddevice
        for kind in ("input", "output"):
            try:
                report(True, f"{kind}: {sounddevice.query_devices(kind=kind)['name']}")
            except (ValueError, sounddevice.PortAudioError):
                report(False, f"{kind}: no device")
        permission = mac_mic_permission()
        report(permission in ("allowed", "not asked yet"), f"microphone permission: {permission}",
               MIC_SETTINGS)
        if permission == "not asked yet":
            print("        macOS asks the first time the skill listens. Choose Allow.")
        speak = ["say", "-o", "{wav}", "--data-format=LEI16@16000"]
    else:
        tools = all(shutil.which(tool) for tool in ("parec", "pacat", "paplay"))
        report(tools, "parec, pacat and paplay", "install pulseaudio-utils (Debian, Ubuntu, "
               "Fedora) or libpulse (Arch) with your package manager")
        if tools:
            for what in ("source", "sink"):
                found = subprocess.run(["pactl", f"get-default-{what}"], capture_output=True,
                                       text=True)
                report(found.returncode == 0, f"default {what}: {found.stdout.strip() or 'none'}",
                       "no sound server is running")
        piper = PIPER / "voices/en_US-lessac-medium.onnx"
        breeze = (BREEZE / "voices/reference.txt").exists()
        report(breeze or piper.exists(), "voice: " + ("Breeze" if breeze else "Piper"), f"run {SETUP}")
        speak = [str(PIPER / "venv/bin/python"), "-m", "piper", "-m", str(piper), "-f", "{wav}"]
        if not piper.exists():
            speak = None

    try:
        model = load_model()
        report(True, f"speech recognition model: {MODEL}")
        if speak:  # speak into a file, and see whether the words come back
            with tempfile.TemporaryDirectory() as folder:
                wav = str(Path(folder) / "check.wav")
                subprocess.run([part.format(wav=wav) for part in speak], text=True, check=True,
                               input="The weather is lovely today.", stderr=subprocess.DEVNULL)
                heard = transcribe(model, read_file(wav), None)
            report("weather" in heard.lower(), f"speech and recognition together: heard \"{heard}\"")
    except Exception as error:
        report(False, "speech and recognition", str(error))
    return works


def read_file(path):
    from faster_whisper.audio import decode_audio
    return decode_audio(path, sampling_rate=RATE)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["ask", "say", "listen", "check", "download"])
    parser.add_argument("text", nargs="?", default="")
    parser.add_argument("--wait", type=float, default=60, help="seconds to wait for a first word")
    parser.add_argument("--silence", type=float, default=2.5, help="quiet seconds that end the answer")
    parser.add_argument("--max", type=float, default=420, help="longest answer, in seconds")
    parser.add_argument("--hint", help="words likely to come up, to help spell them right")
    parser.add_argument("--wav", help="transcribe this file instead of the mic (for testing)")
    args = parser.parse_args()
    if MAC:  # when the agent stops this command, stop the voice too instead of leaving it talking
        for stop in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(stop, lambda number, _: sys.exit(128 + number))

    if args.action == "say":
        say(args.text)
        return
    needs = ["faster_whisper", "numpy"] + (["sounddevice"] if MAC else [])
    if not all(importlib.util.find_spec(name) for name in needs):
        sys.exit(f"talk is not set up on this machine. Run: {SETUP}")
    if args.action == "download":
        download_model()
        return
    use_gpu_libraries()
    if args.action == "check":
        sys.exit(0 if check() else 1)

    loaded = {}
    loader = threading.Thread(target=lambda: loaded.update(model=load_model()))
    loader.start()  # the model loads while the line is spoken
    if args.action == "ask":
        say(args.text)

    if args.wav:
        audio = read_file(args.wav)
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
