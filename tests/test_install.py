"""Installer: merges into existing configs without clobbering, and is idempotent."""
import json

import pytest

from speak import install

B = "/opt/speak/bin/speak"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "H", tmp_path)
    monkeypatch.setattr(install, "_opencode_major", lambda: 1)
    monkeypatch.setattr(install.shutil, "which", lambda c: None)   # no agent binaries: dirs decide
    return tmp_path


def run(fn):
    p = install.Plan(apply=True)
    fn(p, B)
    return p.rows


def test_opencode_jsonc_keeps_comments_and_is_idempotent(home):
    d = home / ".config/opencode"; d.mkdir(parents=True)
    (d / "opencode.jsonc").write_text('{\n  // keep me\n  "permission": { "bash": "allow" }\n}\n')
    run(install.opencode)
    text = (d / "opencode.jsonc").read_text()
    assert "// keep me" in text
    cfg = json.loads(install._strip_jsonc(text))
    assert cfg["mcp"]["speak"]["command"] == [B, "mcp"] and cfg["permission"]["bash"] == "allow"
    assert B in (d / "plugin/speak.ts").read_text()
    rows = run(install.opencode)
    assert all(r[2].startswith("ok") for r in rows)


def test_codex_prepends_notify_and_appends_mcp(home):
    d = home / ".codex"; d.mkdir()
    (d / "config.toml").write_text('model = "x"\n\n[features]\na = true\n')
    run(install.codex)
    import tomllib
    cfg = tomllib.loads((d / "config.toml").read_text())
    assert cfg["notify"] == [B, "hook", "--agent", "codex"]
    assert cfg["mcp_servers"]["speak"] == {"command": B, "args": ["mcp"]}
    assert cfg["features"] == {"a": True} and cfg["model"] == "x"
    assert any(f.name.startswith("config.toml.bak-speak-") for f in d.iterdir())
    assert all(r[2].startswith("ok") for r in run(install.codex))


def test_codex_leaves_foreign_notify(home):
    d = home / ".codex"; d.mkdir()
    (d / "config.toml").write_text('notify = ["other"]\n')
    rows = run(install.codex)
    assert 'notify = ["other"]' in (d / "config.toml").read_text()
    assert any("left alone" in r[2] for r in rows)


def test_claude_adds_stop_hook_once(home):
    d = home / ".claude"; d.mkdir()
    (d / "settings.json").write_text(json.dumps({"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other"}]}]}}))
    run(install.claude); run(install.claude)
    s = json.loads((d / "settings.json").read_text())
    cmds = [h["command"] for e in s["hooks"]["Stop"] for h in e["hooks"]]
    assert cmds == ["other", f"{B} hook --agent claude"] and s["model"] == "x"
    assert f"!`{B} slash" in (d / "commands/speak.md").read_text()


def test_goose_extension_and_hints(home):
    d = home / ".config/goose"; d.mkdir(parents=True)
    (d / "config.yaml").write_text("GOOSE_PROVIDER: x\nextensions:\n  developer:\n    enabled: true\n")
    run(install.goose); run(install.goose)
    text = (d / "config.yaml").read_text()
    assert text.count("  speak:") == 1 and "developer:" in text and f"cmd: {B}" in text
    assert (d / ".goosehints").read_text().count("interrupt only when it matters") == 1


def test_dry_run_writes_nothing(home):
    (home / ".codex").mkdir()
    p = install.Plan(apply=False)
    install.codex(p, B)
    assert not (home / ".codex/config.toml").exists()
