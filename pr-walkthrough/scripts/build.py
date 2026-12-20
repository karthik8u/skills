#!/usr/bin/env python3
"""Builds a pull request walkthrough: screenshots, two voices and a page that plays them.

    build SCRIPT.json [--base-url URL] [--no-shots] [--piper]

SCRIPT.json follows ../example.json. The page, the audio and the screenshots are written
beside it. Breeze TTS 2 speaks on a machine that has it, and Piper everywhere else.

Run it through ./build, which uses the Python environment that ../setup.sh installs.
--setup is setup.sh's last step: it checks that environment, downloads Piper's voices and
makes any Breeze voice clip that is missing.
"""

import argparse
import contextlib
import hashlib
import html
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import wave
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SETUP = SKILL / "setup.sh"
PORT = 3200
# The lockfile that names the package manager a repository's app is built and served with.
PACKAGE_MANAGERS = (
    ("pnpm-lock.yaml", "pnpm"),
    ("yarn.lock", "yarn"),
    ("bun.lock", "bun"),
    ("bun.lockb", "bun"),
    ("package-lock.json", "npm"),
)
ROLES = ("author", "reviewer")
VOICES = json.loads((SKILL / "voices.json").read_text())
BREEZE_URL = "http://127.0.0.1:7860"
BREEZE_SERVICE = "breeze-tts.service"
BREEZE_CLIPS = Path.home() / ".local/share/breeze-tts/voices"


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


# Dependencies


def check_dependencies(need_browser):
    missing = []
    packages = (("piper", "piper-tts"), ("playwright", "playwright"), ("imageio_ffmpeg", "imageio-ffmpeg"))
    for module, package in packages:
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    if missing:
        fail(f"missing Python packages: {', '.join(missing)}. Run {SETUP}, then build with {SKILL / 'scripts/build'}.")
    if need_browser:
        from playwright.sync_api import Error, sync_playwright

        with sync_playwright() as p:
            try:
                p.chromium.launch().close()
            except Error as error:
                fail(
                    f"Playwright's Chromium did not start: {str(error).splitlines()[0]}\n"
                    f"Run {SETUP}. If it still does not start on Debian or Ubuntu, Chromium lacks "
                    f"system libraries: sudo {sys.executable} -m playwright install-deps chromium"
                )


def voices_dir():
    if os.environ.get("WALKTHROUGH_VOICES_DIR"):
        return Path(os.environ["WALKTHROUGH_VOICES_DIR"])
    cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(cache) / "pr-walkthrough" / "voices"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ensure_voices():
    """Downloads any missing Piper voice file at its pinned revision, checks it and returns the voices."""
    spec = VOICES["piper"]
    folder = voices_dir()
    folder.mkdir(parents=True, exist_ok=True)
    voices = {}
    for role in ROLES:
        voice = spec["roles"][role]
        for suffix, expected in (("onnx", voice["sha256"]["onnx"]), ("onnx.json", voice["sha256"]["json"])):
            name = f"{voice['id']}.{suffix}"
            target = folder / name
            if target.exists() and sha256(target) == expected:
                continue
            url = f"{spec['source']}{voice['path']}{name}"
            print(f"Downloading {name} into {folder}")
            partial = target.with_suffix(target.suffix + ".part")
            for attempt in range(3):
                try:
                    urllib.request.urlretrieve(url, partial)
                    break
                except OSError as error:
                    # A network that drops out for a moment is tried again before giving up.
                    if attempt == 2:
                        fail(f"could not download {url}: {error}")
                    time.sleep(3)
            if sha256(partial) != expected:
                partial.unlink()
                fail(f"{name} did not match its pinned checksum; nothing was kept")
            partial.replace(target)
        voices[role] = {**voice, "model": folder / f"{voice['id']}.onnx"}
    return voices


# Screenshots


def app_commands():
    """Returns the repository's root and the commands that build and serve its app, from its package scripts."""
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    root = Path(top.stdout.strip()) if top.returncode == 0 else Path.cwd()
    try:
        scripts = json.loads((root / "package.json").read_text()).get("scripts", {})
    except (OSError, ValueError):
        scripts = {}
    manager = next((name for lock, name in PACKAGE_MANAGERS if (root / lock).exists()), "npm")
    if "build" not in scripts or "start" not in scripts or not shutil.which(manager):
        fail(
            f"{root} has no 'build' and 'start' package scripts to serve the app with. "
            "Start the app yourself and pass --base-url, or pass --no-shots."
        )
    port = ["--", "--port", str(PORT)] if manager == "npm" else ["--port", str(PORT)]
    return root, [manager, "run", "build"], [manager, "run", "start", *port]


@contextlib.contextmanager
def app_server(base_url):
    """Yields a base URL: the one given, or a production build served for the screenshots."""
    if base_url:
        yield base_url.rstrip("/")
        return
    root, build_command, start_command = app_commands()
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            fail(f"port {PORT} is in use. Stop that server, or pass --base-url for a running one.")
    print("Building the app for screenshots")
    build = subprocess.run(build_command, cwd=root, capture_output=True, text=True)
    if build.returncode:
        tail = "\n".join((build.stdout + build.stderr).splitlines()[-20:])
        fail(f"{' '.join(build_command)} failed:\n{tail}")
    server = subprocess.Popen(
        start_command,
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=os.name != "nt",
    )
    url = f"http://localhost:{PORT}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(url, timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        else:
            fail(f"the app did not start on port {PORT}")
        yield url
    finally:
        stop(server)


def stop(server):
    """Stops the server and every process it started, killing any that ignore the request to stop."""
    if os.name == "nt":
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(server.pid, sig)
        except ProcessLookupError:
            return
        # The launcher can exit while the app server it started is still running, so this waits
        # for the whole process group, reaping the launcher so it does not linger.
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            server.poll()
            try:
                os.killpg(server.pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.2)
    print(f"warning: the server on port {PORT} did not stop; stop it by hand", file=sys.stderr)


def locate(page, target):
    if isinstance(target, str):
        return page.locator(target).first
    if "role" in target:
        return page.get_by_role(target["role"], name=target.get("name"), exact=True).first
    if "label" in target:
        return page.get_by_label(target["label"], exact=True).first
    return page.get_by_text(target["text"], exact=True).first


def run_step(page, step):
    if "click" in step:
        locate(page, step["click"]).click()
    elif "hover" in step:
        locate(page, step["hover"]).hover()
    elif "press" in step:
        page.keyboard.press(step["press"])
    elif "wait" in step:
        page.wait_for_timeout(step["wait"])
    elif "drag" in step:
        box = locate(page, step["drag"]).bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        dx, dy = step.get("by", [0, 0])
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx, y + dy, steps=20)
        page.wait_for_timeout(200)
        if not step.get("hold"):
            page.mouse.up()
    else:
        raise ValueError(f"unknown step {step}")
    page.wait_for_timeout(250)


def take_shots(shots, out, base_url):
    from playwright.sync_api import Error, sync_playwright

    folder = out / "shots"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    taken = {}
    with app_server(base_url) as url, sync_playwright() as p:
        browser = p.chromium.launch()
        for name, shot in shots.items():
            if "device" in shot:
                options = dict(p.devices[shot["device"]])
            else:
                width, height = shot["size"]
                options = {"viewport": {"width": width, "height": height}}
            context = browser.new_context(**options, reduced_motion="reduce")
            context.set_default_timeout(10_000)
            page = context.new_page()
            done = "loading the page"
            try:
                page.goto(url + shot["path"], wait_until="networkidle")
                page.wait_for_timeout(300)
                for number, step in enumerate(shot.get("steps", []), 1):
                    done = f"step {number}"
                    run_step(page, step)
                done = "capturing"
                page.screenshot(path=folder / f"{name}.jpg", type="jpeg", quality=82)
            except (Error, ValueError, TypeError, KeyError) as error:
                fail(f"screenshot '{name}' failed at {done}: {str(error).splitlines()[0]}")
            size = page.viewport_size
            taken[name] = {
                "file": f"shots/{name}.jpg",
                "width": size["width"],
                "height": size["height"],
                "alt": shot["alt"],
                "caption": shot.get("caption", ""),
            }
            context.close()
        browser.close()
    return taken


# Speech


def spoken(text, pronunciations):
    def timecode(match):
        minutes, seconds = int(match[1]), int(match[2])
        parts = [f"{minutes} minute{'s' * (minutes != 1)}"] if minutes else []
        if seconds or not minutes:
            parts.append(f"{seconds} second{'s' * (seconds != 1)}")
        return " ".join(parts)

    text = re.sub(r"\b(\d{1,2}):([0-5]\d)(?:\.\d)?\b", timecode, text)
    for written, said in pronunciations.items():
        text = re.sub(rf"(?<!\w){re.escape(written)}(?!\w)", said, text)
    return text


def piper(voices):
    """Returns how Piper speaks a line, its sample rate and the page's credit for it."""
    from piper import PiperVoice, SynthesisConfig

    loaded = {}
    for role, voice in voices.items():
        engine = PiperVoice.load(str(voice["model"]))
        loaded[role] = (engine, SynthesisConfig(length_scale=voice.get("length_scale", 1.0)))
    rates = {engine.config.sample_rate for engine, _ in loaded.values()}
    if len(rates) != 1:
        fail("the two voices have different sample rates; choose voices that match")

    def say(role, text):
        engine, config = loaded[role]
        return [chunk.audio_int16_bytes for chunk in engine.synthesize(text, config)]

    names = " and ".join(f"{voice['name']} ({voice['license']})" for voice in voices.values())
    return say, rates.pop(), f"Spoken by Piper on the machine that built this page, in the voices {names}."


breeze_started = False


def breeze_rate():
    """Returns the sample rate of the Breeze server when it is ready to speak, else None."""
    try:
        with urllib.request.urlopen(f"{BREEZE_URL}/health", timeout=2) as response:
            return json.load(response).get("sample_rate")
    except (OSError, ValueError):
        return None


def breeze_server():
    """Whether this machine has Breeze's server, running or as a stopped service."""
    if breeze_rate():
        return True
    return bool(shutil.which("systemctl")) and not subprocess.run(
        ["systemctl", "--user", "cat", BREEZE_SERVICE], capture_output=True
    ).returncode


def breeze_installed():
    """Whether this machine has Breeze's voice clips and its server."""
    clips = [VOICES["breeze"]["roles"][role]["clip"] for role in ROLES] + ["reference.txt"]
    return all((BREEZE_CLIPS / name).is_file() for name in clips) and breeze_server()


def start_breeze():
    """Returns the Breeze server's sample rate, starting its service first when that is stopped."""
    global breeze_started
    rate = breeze_rate()
    if rate or not shutil.which("systemctl"):
        return rate
    if subprocess.run(["systemctl", "--user", "start", "--no-block", BREEZE_SERVICE], capture_output=True).returncode:
        return None
    breeze_started = True
    print("Loading the Breeze voice model")
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        rate = breeze_rate()
        if rate:
            return rate
        time.sleep(0.5)
    return None


def stop_breeze():
    """Stops the Breeze service when this build started it, which frees the memory its model holds."""
    if breeze_started:
        subprocess.run(["systemctl", "--user", "stop", BREEZE_SERVICE], capture_output=True)


def requests(text, limit=400):
    """Groups a line's sentences into pieces short enough for one Breeze request each."""
    piece = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if piece and len(piece) + len(sentence) > limit:
            yield piece
            piece = ""
        piece = f"{piece} {sentence}".strip()
    if piece:
        yield piece


def breeze_request(fields, clip=None):
    """Asks the Breeze server for speech, in the voice of a reference clip when one is given."""
    boundary = uuid.uuid4().hex
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    )
    if clip:
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="ref_audio"; filename="{clip.name}"'
            "\r\nContent-Type: audio/wav\r\n\r\n"
        ).encode()
        body += clip.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    speech = urllib.request.Request(
        f"{BREEZE_URL}/v1/audio/speech",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(speech, timeout=120) as response:
        return response.read()


def write_wav(path, pcm, rate):
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(pcm)


def design_breeze_voices():
    """Makes each missing voice clip by having Breeze speak the reference words in a voice it designs."""
    spec = VOICES["breeze"]
    missing = [role for role in ROLES if not (BREEZE_CLIPS / spec["roles"][role]["clip"]).is_file()]
    words = BREEZE_CLIPS / "reference.txt"
    if not missing and words.is_file():
        return
    # Clips that are already there say the words already written down, so those words are kept.
    reference = words.read_text().strip() if words.is_file() else spec["reference"]
    try:
        rate = start_breeze()
        if not rate:
            fail(f"the Breeze server did not start. See: systemctl --user status {BREEZE_SERVICE}")
        BREEZE_CLIPS.mkdir(parents=True, exist_ok=True)
        for role in missing:
            voice = spec["roles"][role]
            print(f"Designing the {role}'s Breeze voice")
            fields = {"text": reference, "instruction": voice["design"], "cfg_scale": 4, "seed": spec["seed"]}
            try:
                write_wav(BREEZE_CLIPS / voice["clip"], breeze_request(fields), rate)
            except (OSError, http.client.HTTPException) as error:
                fail(f"Breeze could not make {voice['clip']}: {error}")
        words.write_text(reference + "\n")
    finally:
        stop_breeze()


def breeze(rate):
    """Returns how Breeze speaks a line, its sample rate and the page's credit for it."""
    spec = VOICES["breeze"]
    reference = (BREEZE_CLIPS / "reference.txt").read_text().strip()

    def request(role, text):
        voice = spec["roles"][role]
        fields = {
            "text": text,
            "ref_text": reference,
            "instruction": voice["instruction"],
            "cfg_scale": spec["cfg_scale"],
            "seed": spec["seed"],
        }
        return breeze_request(fields, BREEZE_CLIPS / voice["clip"])

    def say(role, text):
        pieces = []
        for piece in requests(text):
            for attempt in range(3):
                try:
                    pieces.append(request(role, piece))
                    break
                except (OSError, http.client.HTTPException) as error:
                    # The server speaks one request at a time, and whatever else uses it may stop it
                    # when it has sat idle, so a refused request waits and starts the server again.
                    if attempt < 2:
                        time.sleep(3)
                    if attempt == 2 or not start_breeze():
                        fail(f"Breeze stopped speaking ({error}). Run the build again, or pass --piper.")
        return pieces

    return say, rate, f"Spoken by {spec['name']} on the machine that built this page."


def speak(script, voice, out):
    """Speaks every line into one WAV and returns the chapters with each line's timing."""
    import imageio_ffmpeg

    say, rate, _ = voice
    chapters = script["chapters"]
    # The script's own words are added last, so a project can say a shared word its own way.
    pronunciations = {**json.loads((SKILL / "pronunciations.json").read_text()), **script.get("pronunciations", {})}
    audio = bytearray()

    def silence(seconds):
        audio.extend(b"\x00\x00" * int(rate * seconds))

    def now():
        return round(len(audio) / 2 / rate, 2)

    timed = []
    for index, chapter in enumerate(chapters):
        silence(0.5 if index else 0.3)
        lines = []
        start = now()
        for number, line in enumerate(chapter["lines"]):
            role, text = line[0], line[1]
            if role not in ROLES:
                fail(f"line '{text[:40]}' has role '{role}'; use 'author' or 'reviewer'")
            if number:
                silence(0.32)
            began = now()
            for part, pcm in enumerate(say(role, spoken(line[2] if len(line) > 2 else text, pronunciations))):
                if part:
                    silence(0.22)
                audio.extend(pcm)
            lines.append({"role": role, "text": text, "start": began, "end": now()})
        timed.append({"title": chapter["title"], "shots": chapter.get("shots", []), "start": start, "lines": lines})
    silence(0.6)

    with tempfile.TemporaryDirectory() as scratch:
        raw = Path(scratch) / "walkthrough.wav"
        write_wav(raw, bytes(audio), rate)
        # ffmpeg comes with the imageio-ffmpeg package, so the machine needs none of its own.
        encode = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw),
             "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ac", "1", "-ar", "44100",
             "-c:a", "libmp3lame", "-b:a", "64k", str(out / "walkthrough.mp3")],
            capture_output=True, text=True,
        )
        if encode.returncode:
            fail("ffmpeg could not encode the audio: " + encode.stderr.strip())
    return timed, now()


# Page


def render_page(script, chapters, duration, shots, credit, out):
    data = {
        "pr": script["pr"],
        "url": script["url"],
        "subject": script["subject"],
        "name": script["name"],
        "lede": script["lede"],
        "names": {"author": script.get("author", "Author"), "reviewer": "Reviewer"},
        "credit": credit,
        "duration": duration,
        "chapters": chapters,
        "shots": shots,
    }
    # Every < is escaped, so no text in the data can close the script it sits in, whatever its case.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (SKILL / "assets" / "page.html").read_text()
    template = template.replace("{{TITLE}}", html.escape(script["name"])).replace("{{DATA}}", payload)
    head, body = template.split("<!-- body -->\n", 1)
    # index.html is a whole document for any browser; artifact.html is the same page without the
    # document around it, for a publisher that adds its own, such as Claude Code's Artifact tool.
    (out / "index.html").write_text(
        f'<!doctype html>\n<html lang="en">\n<head>\n{head}</head>\n<body>\n{body}</body>\n</html>\n'
    )
    (out / "artifact.html").write_text(head + body)


def check_script(script):
    for field in ("pr", "url", "subject", "name", "lede", "chapters"):
        if field not in script:
            fail(f"the script has no '{field}'; see {SKILL / 'example.json'}")
    defined = script.get("screenshots", {})
    for chapter in script["chapters"]:
        for name in chapter.get("shots", []):
            if name not in defined:
                fail(f"chapter '{chapter['title']}' uses screenshot '{name}', which is not defined")


def keep_out_of_git(out):
    """Makes the walkthrough's folder ignore itself in a repository that does not already ignore it."""
    if not shutil.which("git"):
        return
    # 0 is ignored, 1 is not ignored, and anything else means the folder is in no repository.
    if subprocess.run(["git", "check-ignore", "-q", "index.html"], cwd=out, capture_output=True).returncode == 1:
        (out / ".gitignore").write_text("*\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("script", nargs="?", type=Path)
    parser.add_argument("--base-url", help="take screenshots from this running app instead of building one")
    parser.add_argument("--no-shots", action="store_true", help="leave screenshots out")
    parser.add_argument("--piper", action="store_true", help="speak with Piper on a machine that has Breeze")
    parser.add_argument("--setup", action="store_true", help="setup.sh's last step: check, and download voices")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)

    if args.setup:
        check_dependencies(need_browser=True)
        ensure_voices()
        if breeze_server():
            design_breeze_voices()
        speaker = VOICES["breeze"]["name"] if breeze_installed() else "Piper"
        print(f"Ready. {speaker} speaks on this machine. Piper's voices are in {voices_dir()}.")
        return
    if not args.script:
        parser.error("give the script, or --setup")

    script = json.loads(args.script.read_text())
    check_script(script)
    used = {name for chapter in script["chapters"] for name in chapter.get("shots", [])}
    with_shots = bool(used) and not args.no_shots
    check_dependencies(need_browser=with_shots)
    with_breeze = not args.piper and breeze_installed()
    if not with_breeze:
        ensure_voices()
    out = args.script.resolve().parent
    keep_out_of_git(out)

    shots = take_shots({n: s for n, s in script["screenshots"].items() if n in used}, out, args.base_url) if with_shots else {}
    if not with_shots:
        for chapter in script["chapters"]:
            chapter["shots"] = []
    try:
        rate = start_breeze() if with_breeze else None
        if with_breeze and not rate:
            print("Breeze did not start, so Piper speaks")
        voice = breeze(rate) if rate else piper(ensure_voices())
        print(f"Speaking the script with {'Breeze' if rate else 'Piper'}")
        chapters, duration = speak(script, voice, out)
    finally:
        stop_breeze()
    render_page(script, chapters, duration, shots, voice[2], out)

    files = {"walkthrough.mp3": str(out / "walkthrough.mp3")}
    files.update({shot["file"]: str(out / shot["file"]) for shot in shots.values()})
    minutes, seconds = divmod(round(duration), 60)
    print(f"Built {out / 'index.html'}, and {out / 'artifact.html'} to publish")
    counts = [f"{len(chapters)} chapter{'s' * (len(chapters) != 1)}", f"{len(shots)} screenshot{'s' * (len(shots) != 1)}"]
    print(f"Length {minutes}:{seconds:02d} · " + " · ".join(counts))
    print("Files beside the page: " + json.dumps(files))


if __name__ == "__main__":
    main()
