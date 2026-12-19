"""Focus: one shared goal + timer, so agents can be time-aware and call out rabbit holes."""
import json
import os
import subprocess
import sys

import pytest

from speak import focus

CFG = {"focus_minutes": 25}
T0 = 1_000_000.0


@pytest.fixture(autouse=True)
def xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setenv("SPEAK_DRY_RUN", "1")
    return tmp_path


def test_check_without_focus():
    c = focus.check(T0, CFG)
    assert c["goal"] is None and "no focus set" in c["advice"]


def test_set_then_check_reports_minutes():
    focus.set_goal("fix login test", "/w/app", T0)
    c = focus.check(T0 + 12 * 60, CFG)
    assert (c["goal"], c["minutes"], c["over"]) == ("fix login test", 12, False)


def test_over_time_box_is_flagged():
    focus.set_goal("fix login test", "/w/app", T0)
    c = focus.check(T0 + 31 * 60, CFG)
    assert c["over"] is True and "rabbit hole" in c["advice"].lower()


def test_new_goal_restarts_clock():
    focus.set_goal("a", "/w", T0)
    focus.set_goal("b", "/w", T0 + 600)
    assert focus.check(T0 + 660, CFG)["minutes"] == 1


def test_done_clears_and_reports_total():
    focus.set_goal("ship it", "/w", T0)
    assert focus.done(T0 + 40 * 60) == {"goal": "ship it", "minutes": 40}
    assert focus.check(T0 + 41 * 60, CFG)["goal"] is None


def test_done_without_focus():
    assert focus.done(T0) is None


@pytest.mark.parametrize("mins,expect", [(10, None), (26, 25), (30, None), (51, 50)])
def test_time_box_nudge_once_per_box(mins, expect):
    """Nudge when a 25-min box is crossed, once; next at 50."""
    focus.set_goal("fix login test", "/w", T0)
    first = focus.due_nudge(T0 + 26 * 60, CFG) if mins in (30, 51) else None
    got = focus.due_nudge(T0 + mins * 60, CFG)
    if expect is None:
        assert got is None
    else:
        assert got and f"{expect} minutes" in got and "fix login test" in got
    if mins == 30:
        assert first is not None            # 26 fired, so 30 stays quiet


def test_nudge_off_when_disabled():
    focus.set_goal("x", "/w", T0)
    assert focus.due_nudge(T0 + 60 * 60, {"focus_minutes": 0}) is None


def test_corrupt_state_is_ignored(xdg):
    (xdg / "speak").mkdir(exist_ok=True)
    (xdg / "speak" / "focus.json").write_text("{nope")
    assert focus.check(T0, CFG)["goal"] is None


def _cli(args, env_dir, stdin=""):
    env = {"XDG_STATE_HOME": str(env_dir), "XDG_CONFIG_HOME": str(env_dir), "XDG_CACHE_HOME": str(env_dir),
           "SPEAK_DRY_RUN": "1", "PATH": "/usr/bin:/bin",
           "PYTHONPATH": os.pathsep.join(sys.path)}   # find speak from any cwd (Nix sandbox too)
    return subprocess.run([sys.executable, "-m", "speak", *args], input=stdin, capture_output=True,
                          text=True, env=env, timeout=30)


def test_cli_focus_roundtrip(xdg):
    assert "fix login" in _cli(["focus", "fix login"], xdg).stdout
    assert "fix login" in _cli(["focus"], xdg).stdout
    assert "done" in _cli(["focus", "--done"], xdg).stdout.lower()


def test_turn_hook_speaks_time_box_when_due(xdg):
    """End of turn past the time box: the hook says the time-box line, not the reply."""
    (xdg / "speak").mkdir(exist_ok=True)
    (xdg / "speak" / "focus.json").write_text(json.dumps(
        {"goal": "fix login test", "cwd": str(xdg), "started": 0, "nudged_box": 0}))
    out = _cli(["hook", "--agent", "generic", "--dry-run"], xdg, json.dumps({"text": "Edited the CSS.", "cwd": str(xdg)})).stdout
    assert "fix login test" in out and "Rabbit hole?" in out


def test_mcp_focus_tool(xdg):
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "focus", "arguments": {"action": "set", "goal": "fix login test"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "focus", "arguments": {"action": "check"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "focus", "arguments": {"action": "bogus"}}},
    ]
    p = _cli(["mcp"], xdg, "\n".join(map(json.dumps, msgs)) + "\n")
    out = {o["id"]: o for o in map(json.loads, p.stdout.splitlines())}
    assert {t["name"] for t in out[2]["result"]["tools"]} == {"announce", "focus"}
    check = json.loads(out[4]["result"]["content"][0]["text"])
    assert check["goal"] == "fix login test" and check["minutes"] == 0
    assert out[5]["result"]["isError"] is True
