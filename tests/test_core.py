"""Unit tests: text cleaning, the attention gate, end-of-turn payloads, MCP server."""
import json
import os
import subprocess
import sys

import pytest

from speak import clean, gate, hooks


# ---------- clean ----------
def test_clean_strips_markdown_and_code():
    md = "## **Done**: tests `pass`\n```\ncode here\n```\n- see [docs](http://x.y)\n| a | b |"
    assert clean.sentences(md) == ["Done: tests pass.", "see docs."]


def test_clean_first_vs_full():
    md = "First line\nSecond line"
    assert clean.speakable(md, "first") == "First line."
    assert clean.speakable(md, "full") == "First line. Second line."


def test_clean_word_cap():
    assert clean.speakable(" ".join(["word"] * 50), "first", max_words=5) == "word word word word word."


def test_clean_drops_paths_and_long_numbers():
    s = clean.speakable("Wrote /home/user/x/y.py and id 2026092939 ok", "first")
    assert "/home" not in s and "2026092939" not in s


def test_clean_empty():
    assert clean.speakable("```\nonly code\n```", "first") == ""


# ---------- gate ----------
CFG = {"mode": "normal", "rate_seconds": 20, "dedupe_seconds": 120, "quiet_hours": ""}


def ok(level, source="announce", text="hi", cwd="/p", now=1000.0, state=None, cfg=None, hour=12):
    return gate.decide(level, text, source, cwd, now, state or {}, cfg or CFG, hour=hour)[0]


@pytest.mark.parametrize("mode,level,expected", [
    ("off", "urgent", False),
    ("urgent", "urgent", True), ("urgent", "update", False),
    ("normal", "update", True), ("normal", "info", False),
    ("chatty", "info", True),
])
def test_gate_modes(mode, level, expected):
    assert ok(level, cfg={**CFG, "mode": mode}) is expected


def test_gate_turn_end_silent_after_announce_same_project():
    st = {"last_announce": {"cwd": "/p", "ts": 990.0}}
    assert ok("update", source="turn", state=st) is False
    assert ok("update", source="turn", cwd="/other", state=st) is True


def test_gate_turn_trusts_transcript_over_window():
    st = {"last_announce": {"cwd": "/p", "ts": 990.0}}        # another agent, same folder
    d = lambda a: gate.decide("update", "x", "turn", "/p", 1000.0, st, CFG, hour=12, announced=a)[0]
    assert d(False) is True and d(True) is False and d(None) is False


def test_hook_claude_sees_announce_in_this_turn(tmp_path):
    t = tmp_path / "t.jsonl"
    rows = [{"type": "user", "message": {"content": "go"}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__speak__announce", "input": {}}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done"}]}}]
    t.write_text("\n".join(json.dumps(x) for x in rows))
    assert hooks.parse("claude", json.dumps({"transcript_path": str(t)}), []).announced is True
    t.write_text("\n".join(json.dumps(x) for x in rows + [{"type": "user", "message": {"content": "next"}},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}}]))
    assert hooks.parse("claude", json.dumps({"transcript_path": str(t)}), []).announced is False


def test_gate_rate_limit_spares_urgent():
    st = {"last_spoken": {"ts": 995.0, "text": "x"}}
    assert ok("update", state=st) is False
    assert ok("urgent", state=st) is True


def test_gate_same_text_dedupe():
    st = {"last_spoken": {"ts": 900.0, "text": "hi"}}
    assert ok("urgent", text="hi", state=st) is False


def test_gate_quiet_hours_wrap_midnight():
    cfg = {**CFG, "quiet_hours": "22-7"}
    assert ok("update", cfg=cfg, hour=23) is False
    assert ok("update", cfg=cfg, hour=6) is False
    assert ok("update", cfg=cfg, hour=12) is True
    assert ok("urgent", cfg=cfg, hour=23) is True


# ---------- hooks ----------
def test_hook_claude_payload():
    p = json.dumps({"last_assistant_message": "All done", "cwd": "/w/proj", "session_id": "s"})
    r = hooks.parse("claude", p, [])
    assert (r.text, r.cwd) == ("All done", "/w/proj")


def test_hook_claude_transcript_fallback(tmp_path):
    t = tmp_path / "t.jsonl"
    t.write_text("\n".join(json.dumps(x) for x in [
        {"type": "user", "message": {"content": "do it"}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Reply here"}]}},
    ]))
    r = hooks.parse("claude", json.dumps({"transcript_path": str(t), "cwd": "/w"}), [])
    assert r.text == "Reply here"


def test_hook_codex_argv():
    arg = json.dumps({"type": "agent-turn-complete", "last-assistant-message": "Fixed", "cwd": "/c"})
    r = hooks.parse("codex", "", [arg])
    assert (r.text, r.cwd) == ("Fixed", "/c")


def test_hook_codex_ignores_other_events():
    assert hooks.parse("codex", "", [json.dumps({"type": "other"})]).text == ""


def test_hook_opencode_stdin():
    r = hooks.parse("opencode", json.dumps({"text": "Built", "cwd": "/o"}), [])
    assert (r.text, r.cwd) == ("Built", "/o")


def test_hook_bad_json_is_silent():
    assert hooks.parse("claude", "{not json", []).text == ""


def test_context_name_from_cwd():
    assert hooks.context_name("/home/user/code/my-app") == "my-app"


# ---------- MCP server (real subprocess, stdio) ----------
def test_mcp_initialize_list_call(tmp_path):
    env = {"XDG_STATE_HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path),
           "XDG_CACHE_HOME": str(tmp_path), "SPEAK_DRY_RUN": "1", "PATH": "/usr/bin:/bin",
           "PYTHONPATH": os.pathsep.join(sys.path)}   # find speak from any cwd (Nix sandbox too)
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "announce", "arguments": {"text": "Tests pass. Need a yes.", "level": "urgent"}}},
    ]
    p = subprocess.run([sys.executable, "-m", "speak", "mcp"], input="\n".join(map(json.dumps, msgs)) + "\n",
                       capture_output=True, text=True, timeout=30, env=env, cwd=tmp_path)
    out = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
    assert [o["id"] for o in out] == [1, 2, 3]
    assert out[0]["result"]["serverInfo"]["name"] == "speak"
    assert out[1]["result"]["tools"][0]["name"] == "announce"
    assert out[2]["result"]["isError"] is False
