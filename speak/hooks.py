"""Read each agent's end-of-turn payload and pull out (last reply, working dir)."""
import json
import os
import subprocess
from dataclasses import dataclass


@dataclass
class Turn:
    text: str = ""
    cwd: str = ""
    announced: bool | None = None   # None = this agent can't tell us


def context_name(cwd: str) -> str:
    """Short name to say first, so you know which session is talking: the git root or folder name."""
    if not cwd:
        return ""
    try:
        root = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                              capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        root = ""
    return os.path.basename((root or cwd).rstrip("/"))


def _is_real_prompt(entry):
    c = entry.get("message", {}).get("content")
    if isinstance(c, str):
        return True
    return isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "text" for b in c)


def last_reply_from_transcript(path: str) -> str:
    """Claude Code transcript (JSONL): last assistant text of the current turn."""
    try:
        with open(path) as f:
            lines = f.readlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("isSidechain"):
            continue
        t = d.get("type")
        if t == "user" and _is_real_prompt(d):
            return ""
        if t != "assistant":
            continue
        content = d.get("message", {}).get("content") or []
        if isinstance(content, str):
            return content
        texts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
        if any(x.strip() for x in texts):
            return "\n".join(texts)
    return ""


def announced_this_turn(path: str) -> bool | None:
    """Claude transcript: did the agent call an `announce` tool since the user's last prompt?"""
    try:
        with open(path) as f:
            lines = f.readlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("isSidechain"):
            continue
        if d.get("type") == "user" and _is_real_prompt(d):
            return False
        if d.get("type") == "assistant":
            for b in d.get("message", {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use" and str(b.get("name", "")).endswith("announce"):
                    return True
    return False


def _json(s):
    try:
        v = json.loads(s or "{}")
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def parse(agent: str, stdin: str, argv: list[str]) -> Turn:
    if agent == "codex":                     # notify: JSON as the last argument
        p = _json(argv[-1] if argv else "")
        if p.get("type") != "agent-turn-complete":
            return Turn()
        return Turn(p.get("last-assistant-message") or "", p.get("cwd") or os.getcwd())
    p = _json(stdin)
    if agent == "claude":                    # Stop hook: JSON on stdin
        tp = p.get("transcript_path", "")
        text = p.get("last_assistant_message") or last_reply_from_transcript(tp)
        return Turn(text or "", p.get("cwd") or os.getcwd(), announced_this_turn(tp) if tp else None)
    # opencode plugin and generic: {"text": ..., "cwd": ...}
    return Turn(p.get("text") or "", p.get("cwd") or os.getcwd())
