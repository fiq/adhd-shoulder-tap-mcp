"""Wire speak into each agent found on this machine.

Dry run by default: prints what it would do. `--apply` writes.
Never overwrites: every changed file is backed up first (*.bak-speak-<time>),
and an existing setting that isn't ours is left alone with a note.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from importlib import resources
from pathlib import Path

H = Path.home()
STAMP = time.strftime("%Y%m%d%H%M%S")


def speak_bin() -> str:
    for c in (shutil.which("speak"), H / ".local/bin/speak", Path(sys.executable).parent / "speak"):
        if c and Path(c).exists():
            return str(Path(c).resolve() if Path(c).is_symlink() else c)
    return "speak"


def asset(rel: str) -> str:
    """Packaged copy (wheel) or repo checkout."""
    try:
        p = resources.files("speak") / "assets" / rel
        if p.is_file():
            return p.read_text()
    except (FileNotFoundError, ModuleNotFoundError):
        pass
    return (Path(__file__).resolve().parent.parent / rel).read_text()


class Plan:
    def __init__(self, apply: bool):
        self.apply, self.rows = apply, []

    def note(self, agent, what, status):
        self.rows.append((agent, what, status))

    def write(self, agent, path: Path, content: str, what=None):
        what = what or str(path).replace(str(H), "~")
        if path.exists() and path.read_text() == content:
            return self.note(agent, what, "ok (already)")
        existed = path.exists()
        if self.apply:
            path.parent.mkdir(parents=True, exist_ok=True)
            if existed:
                shutil.copy2(path, f"{path}.bak-speak-{STAMP}")
            path.write_text(content)
        self.note(agent, what, ("updated" if existed else "created") if self.apply else "would write")

    def run(self, agent, cmd: list[str], what):
        if not self.apply:
            return self.note(agent, what, "would run: " + " ".join(cmd))
        r = subprocess.run(cmd, capture_output=True, text=True)
        self.note(agent, what, "done" if r.returncode == 0 else f"FAILED: {(r.stderr or r.stdout).strip()[:120]}")

    def show(self):
        w = max((len(r[1]) for r in self.rows), default=10)
        for agent, what, status in self.rows:
            print(f"{agent:<9} {what:<{w}}  {status}")
        if not self.apply:
            print("\nDry run. Re-run with --apply to make these changes.")


def _strip_jsonc(s: str) -> str:
    out, i, n, in_str = [], 0, len(s), False
    while i < n:
        c = s[i]
        if in_str:
            out.append(c)
            if c == "\\":
                out.append(s[i + 1]); i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True; out.append(c)
        elif s.startswith("//", i):
            while i < n and s[i] != "\n":
                i += 1
            continue
        elif s.startswith("/*", i):
            i = s.find("*/", i) + 2
            continue
        else:
            out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


# ---------------- agents ----------------
def claude(p: Plan, b: str):
    if not (shutil.which("claude") or (H / ".claude").exists()):
        return p.note("claude", "-", "not found, skipped")
    p.write("claude", H / ".claude/skills/speak/SKILL.md", asset("skills/speak/SKILL.md"))
    p.write("claude", H / ".claude/commands/speak.md", _command(b))
    sf = H / ".claude/settings.json"
    try:
        settings = json.loads(sf.read_text()) if sf.exists() else {}
    except ValueError:
        return p.note("claude", "~/.claude/settings.json", "not valid JSON, left alone")
    stops = settings.setdefault("hooks", {}).setdefault("Stop", [])
    if any("hook --agent claude" in h.get("command", "") for e in stops for h in e.get("hooks", [])):
        p.note("claude", "Stop hook", "ok (already)")
    else:
        stops.append({"hooks": [{"type": "command", "command": f"{b} hook --agent claude", "timeout": 10}]})
        p.write("claude", sf, json.dumps(settings, indent=2) + "\n", "Stop hook in ~/.claude/settings.json")
    if shutil.which("claude"):
        got = subprocess.run(["claude", "mcp", "get", "speak"], capture_output=True, text=True).returncode == 0
        if got:
            p.note("claude", "MCP server speak", "ok (already)")
        else:
            p.run("claude", ["claude", "mcp", "add", "-s", "user", "speak", "--", b, "mcp"], "MCP server speak")


def opencode(p: Plan, b: str):
    d = H / ".config/opencode"
    if not (shutil.which("opencode") or d.exists()):
        return p.note("opencode", "-", "not found, skipped")
    p.write("opencode", d / "skill/speak/SKILL.md", asset("skills/speak/SKILL.md"))
    p.write("opencode", d / "command/speak.md", _command(b))
    if _opencode_major() >= 2:
        p.note("opencode", "end-of-turn plugin", "skipped: OpenCode 2.x plugin events not supported yet (announce works)")
    else:
        p.write("opencode", d / "plugin/speak.ts",
                asset("adapters/opencode/plugin/speak.ts").replace('|| "speak"', f"|| {json.dumps(b)}"))
    cf = next((f for f in (d / "opencode.jsonc", d / "opencode.json") if f.exists()), d / "opencode.json")
    text = cf.read_text() if cf.exists() else "{\n}\n"
    try:
        cfg = json.loads(_strip_jsonc(text))
    except ValueError:
        return p.note("opencode", str(cf), "could not parse, add MCP by hand (see adapters/opencode)")
    if "speak" in (cfg.get("mcp") or {}):
        return p.note("opencode", "MCP server speak", "ok (already)")
    if "mcp" in cfg:
        return p.note("opencode", "MCP server speak", "has an mcp block: add speak by hand (see adapters/opencode)")
    block = '"mcp": {\n    "speak": { "type": "local", "command": ' + json.dumps([b, "mcp"]) + ', "enabled": true }\n  }'
    end = text.rstrip().rfind("}")
    head = text[:end].rstrip()
    sep = "" if head.endswith(("{", ",")) else ","
    p.write("opencode", cf, f"{head}{sep}\n\n  {block}\n}}\n", f"MCP server in {cf.name}")


def _opencode_major() -> int:
    try:
        out = subprocess.run(["opencode", "--version"], capture_output=True, text=True, timeout=10).stdout
        return int(re.search(r"(\d+)\.", out).group(1))
    except Exception:
        return 0


def codex(p: Plan, b: str):
    d = H / ".codex"
    if not (shutil.which("codex") or d.exists()):
        return p.note("codex", "-", "not found, skipped")
    p.write("codex", d / "skills/speak/SKILL.md", asset("skills/speak/SKILL.md"))
    cf = d / "config.toml"
    text = cf.read_text() if cf.exists() else ""
    new = text
    if re.search(r"(?m)^notify\s*=", text):
        if "hook\", \"--agent\", \"codex\"" not in text:
            p.note("codex", "notify", "already set to something else, left alone")
    else:
        new = f'notify = [{json.dumps(b)}, "hook", "--agent", "codex"]   # speak\n' + new
    if "[mcp_servers.speak]" not in new:
        new = new.rstrip() + f'\n\n[mcp_servers.speak]\ncommand = {json.dumps(b)}\nargs = ["mcp"]\n'
    if new == text:
        return p.note("codex", "notify + MCP server", "ok (already)")
    p.write("codex", cf, new, "notify + MCP server in ~/.codex/config.toml")


def goose(p: Plan, b: str):
    d = H / ".config/goose"
    if not (shutil.which("goose") or d.exists()):
        return p.note("goose", "-", "not found, skipped (create ~/.config/goose to include it)")
    cf = d / "config.yaml"
    text = cf.read_text() if cf.exists() else ""
    if re.search(r"(?m)^\s{2}speak:\s*$", text):
        p.note("goose", "extension speak", "ok (already)")
    else:
        block = (f"  speak:\n    name: speak\n    type: stdio\n    cmd: {b}\n    args: [mcp]\n"
                 f"    enabled: true\n    timeout: 30\n    description: Speak one short line when your attention is needed\n")
        if re.search(r"(?m)^extensions:\s*$", text):
            new = re.sub(r"(?m)^extensions:\s*$", "extensions:\n" + block.rstrip("\n"), text, count=1)
        else:
            new = text.rstrip() + ("\n" if text.strip() else "") + "extensions:\n" + block
        p.write("goose", cf, new, "extension in ~/.config/goose/config.yaml")
    hints = d / ".goosehints"
    body = asset("skills/speak/SKILL.md").split("---", 2)[-1].strip()
    cur = hints.read_text() if hints.exists() else ""
    if "# speak: interrupt only when it matters" in cur:
        p.note("goose", "~/.config/goose/.goosehints", "ok (already)")
    else:
        p.write("goose", hints, (cur.rstrip() + "\n\n" if cur.strip() else "") + body + "\n")


def _command(b: str) -> str:
    return asset("commands/speak.md").replace("Bash(speak:*)", f"Bash({b}:*)").replace("!`speak ", f"!`{b} ")


AGENTS = {"claude": claude, "opencode": opencode, "codex": codex, "goose": goose}


def main(apply: bool, only: list[str] | None = None) -> int:
    b = speak_bin()
    print(f"speak binary: {b}\n")
    p = Plan(apply)
    for name, fn in AGENTS.items():
        if not only or name in only:
            fn(p, b)
    p.show()
    return 0
