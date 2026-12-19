"""speak: short spoken alerts from coding agents, only when it matters.

  speak say "text" [--level urgent|update|info]   speak now (through the gate)
  speak hook --agent claude|codex|opencode        end-of-turn fallback (returns at once)
  speak mcp                                       stdio MCP server: tool `announce`
  speak on | off | toggle | mode <m> | status     m = off | urgent | normal | chatty
  speak focus [goal | --done] | log [-n N] | test | doctor | fetch [--from TARBALL] | install [--apply]
"""
import argparse
import os
import subprocess
import sys
import time

from . import clean, config, gate, hooks


def prepare(raw: str, level: str, source: str, cwd: str, cfg=None, announced=None):
    """Clean, prefix context, gate, record. Returns (speak?, reason, line)."""
    cfg = cfg or config.load()
    style = "first" if source == "turn" else "full"   # announce / nudge: already one short line
    line = clean.speakable(raw, style, int(cfg["max_words"]))
    if not line:
        return False, "nothing speakable", ""
    if cfg.get("say_context"):
        ctx = hooks.context_name(cwd)
        if ctx and not line.lower().startswith(ctx.lower()):
            line = f"{ctx.replace('-', ' ').replace('_', ' ')}: {line}"
    st = config.read_state()
    now = time.time()
    ok, reason = gate.decide(level, line, source, cwd, now, st, cfg, hour=time.localtime(now).tm_hour, announced=announced)
    if source == "announce":
        st["last_announce"] = {"cwd": cwd, "ts": now}   # even if skipped: the agent did speak up
    if ok:
        st["last_spoken"] = {"ts": now, "text": line}
    config.write_state(st)
    return ok, reason, line


def spawn_delivery(line: str, level: str):
    """Hand speech to a detached child so hooks and MCP calls return at once."""
    if os.environ.get("SPEAK_DRY_RUN"):
        return
    kw = {"start_new_session": True} if os.name == "posix" else \
        {"creationflags": getattr(subprocess, "DETACHED_PROCESS", 0)}
    p = subprocess.Popen([sys.executable, "-m", "speak", "_deliver", level], stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, **kw)
    p.stdin.write(line)
    p.stdin.close()


def _read_text(arg):
    return sys.stdin.read() if arg in (None, "-") else arg


def cmd_say(a, source="announce"):
    raw = _read_text(a.text)
    if a.dry_run:
        os.environ["SPEAK_DRY_RUN"] = "1"
    ok, reason, line = prepare(raw, a.level, source, a.cwd or os.getcwd())
    if not ok:
        print(f"skipped ({reason}): {line}")
        return 0
    from . import deliver
    route = deliver.deliver(line, a.level, config.load())
    print(f"{route}: {line}")
    return 0


def cmd_hook(a, extra):
    cfg = config.load()
    if cfg["mode"] == "off":
        return 0
    stdin = "" if a.agent == "codex" or sys.stdin.isatty() else sys.stdin.read()
    turn = hooks.parse(a.agent, stdin, extra)
    from . import focus
    nudge = focus.due_nudge(time.time(), cfg)
    if nudge:                                  # time box crossed: that matters more than the reply
        ok, reason, line = prepare(nudge, "update", "nudge", turn.cwd, cfg)
    else:
        ok, reason, line = prepare(turn.text, "update", "turn", turn.cwd, cfg, announced=turn.announced)
    if a.dry_run:
        print(f"{'speak' if ok else 'skip (' + reason + ')'}: {line}")
    elif ok:
        spawn_delivery(line, "update")
    return 0


def cmd_status():
    cfg = config.load()
    from . import deliver
    print(f"Speech: {'OFF' if cfg['mode'] == 'off' else 'ON'} (mode: {cfg['mode']}, via: {deliver.plan(cfg)[0]})")
    return 0


def cmd_doctor():
    from . import deliver, voice
    cfg = config.load()
    rows = [
        ("system", f"{deliver.SYSTEM}{' (WSL)' if deliver.IS_WSL else ''}"),
        ("remote (SSH)", deliver.remote_session()),
        ("player", " ".join(deliver.player() or ["-"])),
        ("kokoro lib", voice.lib_present()),
        ("kokoro models", f"{voice.models_present()}  ({voice.model_dir()})"),
        ("os voice", " ".join(deliver.os_voice() or ["-"])),
        ("notifier", " ".join(deliver.notifier() or ["-"])),
        ("route order", " > ".join(deliver.plan(cfg))),
        ("mode", cfg["mode"]),
        ("config", config.CONFIG_DIR() / "config.toml"),
    ]
    for k, v in rows:
        print(f"{k:<14} {v}")
    if not voice.lib_present():
        print("\nfor the Kokoro voice: uv tool install 'agent-speak[kokoro]' (or pip install kokoro-onnx numpy)")
    elif not voice.models_present():
        print("\nfor the Kokoro voice: speak fetch")
    return 0


def _nixos_libs():
    """NixOS: pip wheels (onnxruntime, numpy) need libstdc++ etc. Reuse nix-ld's library set, once."""
    extra = os.environ.get("NIX_LD_LIBRARY_PATH")
    if not extra or os.environ.get("SPEAK_LD_FIXED"):
        return
    env = dict(os.environ, SPEAK_LD_FIXED="1",
               LD_LIBRARY_PATH=":".join(x for x in (os.environ.get("LD_LIBRARY_PATH"), extra) if x))
    try:
        os.execve(sys.executable, [sys.executable, "-m", "speak", *sys.argv[1:]], env)
    except OSError:
        pass


def main(argv=None):
    if argv is None:
        _nixos_libs()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["_deliver"]:                      # internal: detached child
        from . import deliver
        deliver.deliver(sys.stdin.read(), argv[1] if len(argv) > 1 else "update", config.load())
        return 0
    p = argparse.ArgumentParser(prog="speak", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd")
    for name in ("say", "announce"):
        s = sub.add_parser(name)
        s.add_argument("text", nargs="?")
        s.add_argument("--level", default="update", choices=["urgent", "update", "info"])
        s.add_argument("--cwd")
        s.add_argument("--dry-run", action="store_true")
    h = sub.add_parser("hook")
    h.add_argument("--agent", default="claude", choices=["claude", "codex", "opencode", "generic"])
    h.add_argument("--dry-run", action="store_true")
    m = sub.add_parser("mode")
    m.add_argument("mode", choices=["off", "urgent", "normal", "chatty"])
    f = sub.add_parser("fetch")
    f.add_argument("--from", dest="src")
    i = sub.add_parser("install", help="wire speak into claude/opencode/codex/goose (dry run unless --apply)")
    i.add_argument("--apply", action="store_true")
    i.add_argument("--only", nargs="*", choices=["claude", "opencode", "codex", "goose"])
    fo = sub.add_parser("focus", help="set / show / finish the current goal (time-boxed)")
    fo.add_argument("goal", nargs="*")
    fo.add_argument("--done", action="store_true")
    lg = sub.add_parser("log", help="recent spoken lines (what did I miss?)")
    lg.add_argument("-n", type=int, default=10)
    for name in ("on", "off", "toggle", "status", "test", "doctor", "mcp"):
        sub.add_parser(name)
    if argv[:1] == ["slash"]:                         # /speak command: no args = toggle
        argv = argv[1:] or ["toggle"]
    a, extra = p.parse_known_args(argv)
    try:
        if a.cmd in ("say", "announce"):
            return cmd_say(a)
        if a.cmd == "hook":
            return cmd_hook(a, extra)
        if a.cmd == "install":
            from . import install
            return install.main(a.apply, a.only)
        if a.cmd == "mcp":
            from . import mcp_server
            return mcp_server.serve()
        if a.cmd in ("on", "off", "mode", "toggle"):
            new = {"on": "normal", "off": "off"}.get(a.cmd) or getattr(a, "mode", None) or \
                ("normal" if config.load()["mode"] == "off" else "off")
            config.set_mode(new)
            if new == "off":
                from . import deliver
                deliver.stop_current()
            return cmd_status()
        if a.cmd == "focus":
            from . import focus
            now = time.time()
            if a.done:
                r = focus.done(now)
                print(f"done: {r['goal']} ({r['minutes']} min)" if r else "no focus set")
            elif a.goal:
                f = focus.set_goal(" ".join(a.goal), os.getcwd(), now)
                print(f"focus: {f['goal']} (box {config.load()['focus_minutes']} min)")
            else:
                c = focus.check(now, config.load())
                print(f"focus: {c['goal']} - {c['minutes']} min{' (over the box)' if c['over'] else ''}"
                      if c["goal"] else "no focus set")
            return 0
        if a.cmd == "log":
            f = config.STATE_DIR() / "spoken.log"
            lines = f.read_text().splitlines()[-a.n:] if f.exists() else []
            print("\n".join(lines) or "nothing spoken yet")
            return 0
        if a.cmd == "status":
            return cmd_status()
        if a.cmd == "doctor":
            return cmd_doctor()
        if a.cmd == "fetch":
            from . import voice
            voice.fetch(a.src)
            return 0
        if a.cmd == "test":
            from . import deliver
            route = deliver.deliver("Speak is working. You will hear me when something needs you.", "update",
                                    config.load())
            print(f"delivered via: {route}")
            return 0
        p.print_help()
        return 0
    except KeyboardInterrupt:
        return 130
