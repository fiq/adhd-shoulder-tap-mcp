# adhd-shoulder-tap-mcp

**A light tap on the shoulder from your coding agent, only when it matters.**

You start an agent on a task, switch to something else, and lose the thread. This gives the agent a voice: one short spoken line when it needs you, is blocked, hits a failure, or finishes something long. It stays quiet the rest of the time.

Built for ADHD and dyslexic multitaskers. Lines are written for the ear (Orwell's six rules) and always start with the project name, so you know which context to switch back to.

```
agent ─ needs you ─► announce("Tests pass. Need a yes before I push.", urgent)
                          │
                    attention gate  (mode · quiet hours · rate limit · no repeats)
                          │
   Kokoro voice (local) ► OS voice ► desktop notification ► terminal bell
                          │
                 🔊 "my app: tests pass. Need a yes before I push."
```

Works with **Claude Code, OpenCode, Codex and Goose** (any MCP client). Runs fully offline.

## Install

```sh
uv tool install "agent-speak[kokoro] @ git+https://github.com/fiq/adhd-shoulder-tap-mcp"   # or without [kokoro]: OS voice only
speak fetch            # pull the Kokoro voice model once (~190 MB, sha256-checked; not stored in git)
speak doctor           # what this machine will use, and why
speak install          # dry run: shows what it would add to each agent
speak install --apply  # wire it in (backs up every file it changes)
speak test             # you should hear a line
```

## What it adds to each agent

| Agent | Announce tool (agent decides) | End-of-turn line (fallback) | Guidance |
|---|---|---|---|
| Claude Code | MCP `announce` | Stop hook | skill + `/speak` |
| OpenCode | MCP `announce` | plugin (1.x only; 2.x not yet) | skill + `/speak` |
| Codex | MCP `announce` | `notify` (interactive TUI) | skill |
| Goose | MCP extension | none | `.goosehints` |

The end-of-turn line stays silent if the agent already announced that turn.

## Focus: time awareness

Agents can't keep time between turns. `focus` gives them one shared goal and a 25-minute time box.

```sh
speak focus "fix the login test"   # start the clock (agents can do this via the MCP `focus` tool)
speak focus                        # goal + minutes
speak focus --done
```

When a box is crossed, the end-of-turn line becomes: *"my app: 25 minutes on fix the login test. Rabbit hole? Say keep going, park it, or switch."*

## Control it

```sh
speak off | on | toggle | status
speak mode urgent      # only urgent (needs you, blocked, failure)
speak mode normal      # urgent + updates (default)
speak mode chatty      # everything
speak log              # what was said while you were away
speak say "Build done." --level update
```

Config: `~/.config/speak/config.toml`
```toml
voice = "af_heart"
speed = 1.1
quiet_hours = "22-7"   # only urgent lines speak in this window
max_words = 25
focus_minutes = 25     # time box; 0 = off
rate_seconds = 20      # at most one non-urgent line per 20 s
```

## Works anywhere

| Where | What you get |
|---|---|
| Linux / macOS / Windows desktop | Kokoro voice (`pw-play`, `paplay`, `aplay`, `afplay`, PowerShell) |
| No Kokoro | OS voice: `say`, Windows SAPI, `spd-say`, `espeak-ng` |
| SSH session | No audio on the remote box; terminal bell + text comes back to your terminal |
| Container / CI | Bell + text, never an error |

NixOS: pip wheels need `libstdc++`; if `nix-ld` is on, speak picks up its libraries by itself.

## The phrasing rules

See [`skills/speak/SKILL.md`](skills/speak/SKILL.md): when to interrupt, and how to say it in twenty plain words or fewer.

## Develop

```sh
uv run --group dev pytest
```

MIT licence. Kokoro model: Apache-2.0, from [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx).
