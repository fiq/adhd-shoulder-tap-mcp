"""Get a line to your ears on any machine. Never raises.

  Kokoro (local neural voice) -> OS voice -> desktop notification -> terminal bell + text
"""
import math
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from . import config, voice

SYSTEM = platform.system()                     # Linux | Darwin | Windows
IS_WSL = SYSTEM == "Linux" and "microsoft" in platform.release().lower()


# ---------- environment ----------
def remote_session() -> bool:
    """Over SSH, audio would play on the far machine: don't."""
    return bool(os.environ.get("SSH_TTY") or os.environ.get("SSH_CONNECTION")) \
        and not os.environ.get("SPEAK_FORCE_AUDIO")


def player() -> list[str] | None:
    if SYSTEM == "Darwin":
        return ["afplay"] if shutil.which("afplay") else None
    if SYSTEM == "Windows" or IS_WSL:
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
        return [ps, "-NoProfile", "-c"] if ps else None
    if not _linux_audio_present():
        return None
    for cmd in (["pw-play"], ["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
        if shutil.which(cmd[0]):
            return cmd
    return None


def _linux_audio_present() -> bool:
    if os.environ.get("PULSE_SERVER"):        # container with the host's sound socket mounted
        return True
    rt = os.environ.get("XDG_RUNTIME_DIR", "")
    return any(Path(p).exists() for p in (f"{rt}/pipewire-0", f"{rt}/pulse/native", "/dev/snd")) if rt \
        else Path("/dev/snd").exists()


def os_voice() -> list[str] | None:
    if SYSTEM == "Darwin" and shutil.which("say"):
        return ["say"]
    if SYSTEM == "Windows" or IS_WSL:
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
        return [ps, "-NoProfile", "-c"] if ps else None
    for c in ("spd-say", "espeak-ng", "espeak"):
        if shutil.which(c) and _linux_audio_present():
            return [c]
    return None


def notifier() -> list[str] | None:
    if SYSTEM == "Darwin" and shutil.which("osascript"):
        return ["osascript", "-e"]
    if SYSTEM == "Linux" and shutil.which("notify-send") and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return ["notify-send", "-a", "speak", "speak"]
    return None


def plan(cfg) -> list[str]:
    """Ordered routes this machine can use right now."""
    want = cfg.get("engine", "auto")
    routes = []
    audio = not remote_session()
    if audio and player() and voice.kokoro_ready():
        routes.append("kokoro")
    if audio and os_voice():
        routes.append("os")
    if notifier():
        routes.append("notify")
    routes.append("bell")
    if want != "auto" and want in routes:
        routes.remove(want)
        routes.insert(0, want)
    return routes


# ---------- playback ----------
def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def play_wav(path: str, wait=True):
    cmd = player()
    if not cmd:
        raise RuntimeError("no player")
    if cmd[0].lower().endswith(("powershell.exe", "powershell")):
        p = path
        if IS_WSL:
            p = subprocess.run(["wslpath", "-w", path], capture_output=True, text=True).stdout.strip()
        cmd = cmd + [f"(New-Object Media.SoundPlayer {_ps_quote(p)}).PlaySync()"]
    else:
        cmd = cmd + [path]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _pidfile().write_text(str(proc.pid))
    if wait:
        proc.wait()


def _pidfile() -> Path:
    d = config.STATE_DIR()
    d.mkdir(parents=True, exist_ok=True)
    return d / "play.pid"


def stop_current():
    try:
        os.kill(int(_pidfile().read_text().strip()), 15)
    except (OSError, ValueError):
        pass


class _Lock:
    """One line at a time across all agents (POSIX). Windows: best effort, no lock."""
    def __enter__(self):
        self.f = None
        try:
            import fcntl
            d = config.STATE_DIR()
            d.mkdir(parents=True, exist_ok=True)
            self.f = open(d / "play.lock", "w")
            fcntl.flock(self.f, fcntl.LOCK_EX)
        except (ImportError, OSError):
            pass
        return self

    def __exit__(self, *a):
        if self.f:
            self.f.close()


def chime_wav() -> str:
    """Two soft rising tones, made once with the stdlib."""
    p = config.CACHE_DIR() / "chime.wav"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        rate, frames = 22050, bytearray()
        for freq in (660, 880):
            n = int(rate * 0.12)
            for i in range(n):
                env = math.sin(math.pi * i / n)          # fade in/out, no click
                frames += struct.pack("<h", int(9000 * env * math.sin(2 * math.pi * freq * i / rate)))
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(bytes(frames))
    return str(p)


# ---------- routes ----------
def _kokoro(text, cfg):
    wav = voice.synth(text, cfg["voice"], float(cfg["speed"]))
    try:
        play_wav(wav)
    finally:
        os.unlink(wav)


def _os(text, cfg):
    cmd = os_voice()
    if cmd[0].lower().endswith(("powershell.exe", "powershell")):
        cmd = cmd + ["Add-Type -AssemblyName System.Speech; "
                     f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak({_ps_quote(text)})"]
    else:
        cmd = cmd + ([text] if cmd[0] != "spd-say" else ["-w", text])
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)


def _notify(text, cfg):
    cmd = notifier()
    if cmd[0] == "osascript":
        cmd = cmd + [f'display notification {_as_quote(text)} with title "speak"']
    else:
        cmd = cmd + [text]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=True)


def _as_quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _bell(text, cfg):
    msg = f"\a[speak] {text}\n"
    try:
        with open("/dev/tty", "w") as t:
            t.write(msg)
    except OSError:
        sys.stderr.write(msg)


ROUTES = {"kokoro": _kokoro, "os": _os, "notify": _notify, "bell": _bell}


def deliver(text: str, level: str, cfg: dict) -> str:
    """Speak text by the best route that works. Returns the route used."""
    if os.environ.get("SPEAK_DRY_RUN"):
        return "dry-run"
    with _Lock():
        for route in plan(cfg):
            try:
                if level == "urgent" and cfg.get("chime") and route in ("kokoro", "os") and player():
                    play_wav(chime_wav())
                ROUTES[route](text, cfg)
                _history(route, level, text)
                return route
            except Exception as e:  # fall to the next rung, never break the agent
                _log(f"{route} failed: {type(e).__name__}: {e}")
    return "none"


def _history(route, level, text):
    """Everything spoken, so `speak log` can answer 'what did I miss?'."""
    try:
        import time
        d = config.STATE_DIR()
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "spoken.log", "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{level}\t{route}\t{text}\n")
    except OSError:
        pass


def _log(msg):
    try:
        d = config.STATE_DIR()
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "error.log", "a") as f:
            f.write(msg + "\n")
    except OSError:
        pass
