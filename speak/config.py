"""Paths, settings and small state, all under XDG dirs."""
import json
import os
import tomllib
from pathlib import Path


def _xdg(var, default):
    return Path(os.environ.get(var) or Path.home() / default) / "speak"


CONFIG_DIR = lambda: _xdg("XDG_CONFIG_HOME", ".config")   # noqa: E731
STATE_DIR = lambda: _xdg("XDG_STATE_HOME", ".local/state")  # noqa: E731
CACHE_DIR = lambda: _xdg("XDG_CACHE_HOME", ".cache")       # noqa: E731

DEFAULTS = {
    "mode": "normal",        # off | urgent | normal | chatty
    "voice": "af_heart",     # Kokoro voice
    "speed": 1.1,
    "engine": "auto",        # auto | kokoro | os | notify | bell
    "max_words": 25,
    "rate_seconds": 20,
    "dedupe_seconds": 120,       # same line twice
    "turn_dedupe_seconds": 45,   # agents that can't report their own announce: time window
    "quiet_hours": "",       # e.g. "22-7"
    "chime": True,           # short tone before urgent lines
    "say_context": True,     # prefix the project name
    "focus_minutes": 25,     # time box for `focus`; 0 = no time-box nudges
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    f = CONFIG_DIR() / "config.toml"
    try:
        with open(f, "rb") as fh:
            cfg.update(tomllib.load(fh))
    except (OSError, tomllib.TOMLDecodeError):
        pass
    m = STATE_DIR() / "mode"          # `speak mode X` / `speak off` override the file
    if m.exists():
        cfg["mode"] = m.read_text().strip() or cfg["mode"]
    return cfg


def set_mode(mode: str):
    STATE_DIR().mkdir(parents=True, exist_ok=True)
    (STATE_DIR() / "mode").write_text(mode)


def read_state() -> dict:
    try:
        return json.loads((STATE_DIR() / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def write_state(st: dict):
    d = STATE_DIR()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "state.json.tmp"
    tmp.write_text(json.dumps(st))
    tmp.replace(d / "state.json")
