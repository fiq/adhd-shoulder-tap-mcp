"""Each rung of the fallback chain is picked when the one above is missing, and nothing raises."""
import pytest

from speak import deliver, voice

CFG = {"engine": "auto", "chime": False, "voice": "af_heart", "speed": 1.1}


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.delenv("SSH_TTY", raising=False)
    monkeypatch.delenv("SSH_CONNECTION", raising=False)
    monkeypatch.delenv("SPEAK_DRY_RUN", raising=False)
    have = {"player": ["pw-play"], "kokoro": True, "os": ["espeak-ng"], "notify": ["notify-send"]}
    monkeypatch.setattr(deliver, "player", lambda: have["player"])
    monkeypatch.setattr(voice, "kokoro_ready", lambda: have["kokoro"])
    monkeypatch.setattr(deliver, "os_voice", lambda: have["os"])
    monkeypatch.setattr(deliver, "notifier", lambda: have["notify"])
    return have


def test_full_machine_prefers_kokoro(env):
    assert deliver.plan(CFG) == ["kokoro", "os", "notify", "bell"]


def test_no_kokoro_uses_os_voice(env):
    env["kokoro"] = False
    assert deliver.plan(CFG)[0] == "os"


def test_no_player_skips_kokoro(env):
    env["player"] = None
    assert deliver.plan(CFG)[0] == "os"


def test_ssh_has_no_audio(env, monkeypatch):
    monkeypatch.setenv("SSH_TTY", "/dev/pts/1")
    assert deliver.plan(CFG) == ["notify", "bell"]


def test_bare_container_bells(env):
    env.update(player=None, kokoro=False, os=None, notify=None)
    assert deliver.plan(CFG) == ["bell"]


def test_engine_override(env):
    assert deliver.plan({**CFG, "engine": "notify"})[0] == "notify"


def test_failing_rung_falls_through(env, monkeypatch, capsys):
    calls = []
    def boom(text, cfg):
        calls.append("kokoro"); raise RuntimeError("no gpu")
    monkeypatch.setitem(deliver.ROUTES, "kokoro", boom)
    monkeypatch.setitem(deliver.ROUTES, "os", lambda t, c: calls.append("os"))
    assert deliver.deliver("hi", "update", CFG) == "os"
    assert calls == ["kokoro", "os"]


def test_all_fail_returns_none_without_raising(env, monkeypatch):
    for r in list(deliver.ROUTES):
        monkeypatch.setitem(deliver.ROUTES, r, lambda t, c: (_ for _ in ()).throw(OSError("x")))
    assert deliver.deliver("hi", "update", CFG) == "none"


def test_chime_is_valid_wav(env):
    import wave
    with wave.open(deliver.chime_wav()) as w:
        assert w.getframerate() == 22050 and w.getnframes() > 1000


def test_history_logged(env, monkeypatch):
    monkeypatch.setitem(deliver.ROUTES, "kokoro", lambda t, c: None)
    deliver.deliver("Tests pass.", "urgent", CFG)
    from speak import config
    line = (config.STATE_DIR() / "spoken.log").read_text().strip().split("\t")
    assert line[1:] == ["urgent", "kokoro", "Tests pass."]


def test_pulse_server_counts_as_audio(monkeypatch):
    """In a container there is no /dev/snd, but a mounted host sound socket is real audio."""
    monkeypatch.setenv("PULSE_SERVER", "unix:/run/pulse/native")
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    assert deliver._linux_audio_present() is True
