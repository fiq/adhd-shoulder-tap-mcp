# adhd-shoulder-tap-mcp

**A light tap on the shoulder from your coding agent, only when it matters.**

You start an agent on a task, switch to something else, and lose the thread. This gives the agent a voice and a clock:

- 🔊 **One short spoken line** when it needs you, is blocked, hits a failure, or finishes something long. Silent otherwise.
- 🧭 **Starts with the project name**, so you know which context to switch back to.
- ⏱️ **A shared goal and time box** (`focus`), so the agent can say *"40 minutes on the login test, now in the CSS. Rabbit hole?"*

Built for ADHD and dyslexic multitaskers. Lines are written for the ear, using Orwell's six rules. It runs offline and works with **Claude Code, OpenCode, Codex and Goose** (anything that speaks MCP, the Model Context Protocol).

```
 agent ── needs you ──► announce("Tests pass. Need a yes before I push.", urgent)
   │                                  │
   └─ turn ends ──► end-of-turn hook ─┤
                                      ▼
                    attention gate: mode · quiet hours · rate limit · no repeats
                                      ▼
        Kokoro voice (local) ► OS voice ► desktop notification ► terminal bell
                                      ▼
                  🔊 "my app: tests pass. Need a yes before I push."
```

---

## Install: pick one

| Option | Best for | Voice |
|---|---|---|
| [A. uv / pip](#a-uv--pip) | most people | Kokoro, or OS voice |
| [B. Nix flake](#b-nix-flake) | NixOS / nix users | Kokoro, all from nixpkgs |
| [C. Docker (CPU)](#c-docker) | no Python on the host | Kokoro, host speakers via the sound socket |
| [D. Docker (NVIDIA GPU)](#c-docker) | Linux with an NVIDIA card | Kokoro on CUDA |

Then, whichever you chose:
```sh
speak fetch            # download the Kokoro voice model once (~190 MB, sha256-checked)
speak doctor           # what this machine will use, and why
speak install          # dry run: what it would add to each agent
speak install --apply  # do it (every changed file is backed up first)
speak test             # you should hear a line
```

### A. uv / pip

```sh
uv tool install "agent-speak[kokoro] @ https://github.com/fiq/adhd-shoulder-tap-mcp/archive/refs/heads/main.tar.gz"
# OS voice only, no 190 MB model and no onnxruntime:
uv tool install "agent-speak @ https://github.com/fiq/adhd-shoulder-tap-mcp/archive/refs/heads/main.tar.gz"
```
Use the **tarball URL**, not `git+https://`. This repo uses SHA-256 git objects, which uv and pip can't fetch yet (`mismatched algorithms: client sha1; server sha256`).

Needs Python 3.11+. On NixOS with uv, enable `programs.nix-ld`; speak picks up its libraries by itself.

### B. Nix flake

```sh
F=https://github.com/fiq/adhd-shoulder-tap-mcp/archive/refs/heads/main.tar.gz
nix run "$F" -- doctor                    # try it
nix profile install "$F"                  # install `speak`
nix profile install "$F#speak-minimal"    # without Kokoro
```
Kokoro, onnxruntime and espeak-ng all come from nixpkgs, so no nix-ld is needed. `pw-play`, `paplay` and `espeak-ng` are on its PATH. Use the **tarball URL**: `github:` refs and local git checkouts fail on this SHA-256 repo (Nix expects SHA-1 commit IDs). In a checkout, use `nix build 'path:.#speak'`.

### C. Docker

```sh
git clone https://github.com/fiq/adhd-shoulder-tap-mcp && cd adhd-shoulder-tap-mcp
docker build --target cpu -t speak:cpu .        # 313 MB
docker build --target gpu -t speak:gpu .        # 2.7 GB, NVIDIA (CUDA + cuDNN via pip)
docker/speak-docker doctor                       # CPU image
SPEAK_IMAGE=speak:gpu docker/speak-docker test   # GPU image
```
`docker/speak-docker` runs the container with:
- the **host's sound socket** (PipeWire or PulseAudio at `$XDG_RUNTIME_DIR/pulse/native`), so it plays on your speakers
- your **config, state and model cache**, so the gate, log and focus are shared with agents on the host
- your **user ID, time zone, working folder and SSH variables**, so the project name and SSH detection still work
- the **GPU** for `speak:gpu`: CDI (`--device nvidia.com/gpu=all`) if a CDI spec exists, otherwise `--gpus all`. Needs the NVIDIA Container Toolkit.

To have agents use the container, point their config at `docker/speak-docker` instead of `speak` (e.g. `claude mcp add -s user speak -- /path/to/docker/speak-docker mcp`).

Is the GPU worth it? Kokoro is small: a warm line takes **0.4 s on CPU** (measured in the CPU image). The GPU image is for machines that already run CUDA workloads, or for long `full`-mode lines.

---

## Agent support

| Agent | `announce` + `focus` tools | End-of-turn line | Guidance installed | Status |
|---|---|---|---|---|
| **Claude Code** | MCP server (user scope) | Stop hook | skill + `/speak` command | ✅ tested end to end |
| **OpenCode** | MCP server in `opencode.jsonc` | plugin (1.x only) | skill + `/speak` command | ✅ tools tested on 2.2.5 · ⚠️ 2.x plugin not supported yet |
| **Codex CLI** | `[mcp_servers.speak]` | `notify` | skill | ✅ tools tested on 0.166 · ❓ `notify` didn't fire in `codex exec` (TUI untested) |
| **Goose** | stdio extension | none | `.goosehints` | ⚠️ extension loads; tool call not yet confirmed |

The end-of-turn line is a **fallback**. If the agent already announced something that turn, it stays silent.

---

## For agents: the two tools

### `announce(text, level)`

Speak one line. Use it **only** when it's worth breaking the user's focus.

| level | When | Behaviour |
|---|---|---|
| `urgent` | needs an answer or approval, blocked, failure, risk | always passes the gate (except mode `off`); soft chime first |
| `update` | long task done, key finding | normal |
| `info` | minor | only in `chatty` mode |

Phrasing: **`<what changed>. <what you need>.`**, about 20 plain words at most, active voice, and no paths, code, IDs or long numbers (say "see screen"). The project name is added automatically. Full rules: [`skills/speak/SKILL.md`](skills/speak/SKILL.md).

### `focus(action, goal?)`

Agents have no clock between turns. This one is shared across every agent on the machine.

| action | Returns |
|---|---|
| `set` + `goal` | starts the clock |
| `check` | `goal`, `minutes`, `over` (time box exceeded?), `advice`, `recent` (last 5 spoken lines) |
| `done` | goal and total minutes; clears it |

When a 25-minute box is crossed, the end-of-turn line becomes:
*"my app: 25 minutes on fix the login test. Rabbit hole? Say keep going, park it, or switch."*

---

## For you: the `speak` command

| Command | What it does |
|---|---|
| `speak on` · `off` · `toggle` · `status` | master switch (`/speak` in Claude Code and OpenCode) |
| `speak mode urgent\|normal\|chatty\|off` | how much gets through (default `normal` = urgent + update) |
| `speak log [-n 10]` | what was said while you were away |
| `speak focus "goal"` · `speak focus` · `speak focus --done` | set, show or finish the time-boxed goal |
| `speak say "text" [--level urgent] [--dry-run]` | speak through the gate yourself |
| `speak test` | play a sample line |
| `speak doctor` | system, player, voice, route order, config path |
| `speak fetch [--from FILE.tar.gz]` | download the Kokoro model, or reuse one from a tarball |
| `speak install [--apply] [--only claude opencode codex goose]` | wire it into agents (dry run by default) |
| `speak mcp` · `speak hook --agent …` | used by agents; you don't run these |

---

## The attention gate

Every line passes these checks, in order. The first one that fails stops it.

| Rule | Default | Note |
|---|---|---|
| Mode | `normal` | `urgent` mode lets only urgent lines through |
| Quiet hours | off | e.g. `"22-7"`; urgent still gets through |
| Same line again | 120 s | never repeats itself |
| Already announced this turn | on | Claude: read from the transcript. Other agents: 45 s window per project |
| Rate limit | 20 s | one non-urgent line per 20 s; urgent skips it |

Lines never overlap: they queue behind a lock, one at a time, across all agents.

---

## Configuration

`~/.config/speak/config.toml`. Every key is optional.

```toml
mode = "normal"            # off | urgent | normal | chatty   (`speak mode` overrides this)
voice = "af_heart"         # Kokoro voice
speed = 1.1
engine = "auto"            # auto | kokoro | os | notify | bell  (force a route)
max_words = 25             # longer lines are cut
quiet_hours = ""           # "22-7": only urgent lines in this window
rate_seconds = 20
dedupe_seconds = 120       # same line twice
turn_dedupe_seconds = 45   # end-of-turn silence after an announce (agents without transcripts)
chime = true               # tone before urgent lines
say_context = true         # start each line with the project name
focus_minutes = 25         # time box; 0 = no time-box lines
```

Environment: `SPEAK_FORCE_AUDIO=1` plays audio even over SSH. `SPEAK_DRY_RUN=1` gates and logs but plays nothing. `ONNX_PROVIDER` picks the onnxruntime provider (set to CUDA in the GPU image).

---

## Works anywhere

It always falls one rung down instead of failing, and it never breaks the agent's session.

| Where | You get |
|---|---|
| Linux desktop | Kokoro via `pw-play` → `paplay` → `aplay` → `ffplay` |
| macOS | Kokoro via `afplay`, else `say` |
| Windows / WSL | Kokoro via PowerShell `SoundPlayer`, else Windows speech (SAPI) |
| Docker | Kokoro via `paplay` on the host's sound socket |
| No Kokoro installed | OS voice: `say`, SAPI, `spd-say`, `espeak-ng` |
| No audio at all | desktop notification (`notify-send`, `osascript`) |
| SSH session | **no remote audio** (it would play on the far machine); terminal bell + text comes back to you |
| CI / headless container | bell + text |

---

## Files and privacy

Nothing leaves your machine. The only network call is `speak fetch`, which downloads the model from the [kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases). ONNX Runtime's own usage telemetry is switched off before the model loads.

| Path | Holds |
|---|---|
| `~/.config/speak/config.toml` | your settings |
| `~/.local/state/speak/` | `mode`, `state.json` (last line, last announce), `focus.json`, `spoken.log`, `error.log` |
| `~/.cache/speak/kokoro/` | the voice model (190 MB) and `chime.wav` |

`spoken.log` keeps every line spoken, on your disk only.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `speak doctor` says `remote (SSH) True` | you're on SSH, so audio would play on the remote box | expected; you get the bell. `SPEAK_FORCE_AUDIO=1` plays there anyway |
| `kokoro lib False` (uv on NixOS) | pip wheels need `libstdc++` | enable `programs.nix-ld`, or use the Nix flake |
| `kokoro models False` | model not downloaded | `speak fetch` |
| `mismatched algorithms` (uv/pip) or `wrong length for hash algorithm 'sha1'` (Nix) | SHA-256 repo fetched via git | use the tarball URL (options A and B) |
| `unresolvable CDI devices nvidia.com/gpu=all` | no NVIDIA CDI spec. After a driver update, NixOS needs a reboot (`nvidia-smi`: *Driver/library version mismatch*) | reboot, or install the NVIDIA Container Toolkit |
| Agent spoke but end-of-turn didn't | the gate (announced already, or rate limit) | `speak log`; check `~/.local/state/speak/state.json` |
| Codex speaks out loud over SSH | Codex starts MCP servers with a cleaned environment, so SSH isn't detected | set `engine = "bell"` on that machine |
| Nothing at all | mode `off`, or no route works | `speak status`, `speak doctor`, `~/.local/state/speak/error.log` |

---

## Uninstall

```sh
uv tool uninstall agent-speak        # or: nix profile remove adhd-shoulder-tap-mcp · docker rmi speak:cpu speak:gpu
claude mcp remove -s user speak
```
Then remove what `speak install` added. Each changed file has a `*.bak-speak-<time>` copy next to it:
- **Claude:** the `speak hook --agent claude` Stop hook in `~/.claude/settings.json`, `~/.claude/skills/speak/`, `~/.claude/commands/speak.md`
- **OpenCode:** the `mcp.speak` block in `opencode.jsonc`, plus `skill/speak/` and `command/speak.md` in `~/.config/opencode/`
- **Codex:** the `notify = [...speak...]` line and `[mcp_servers.speak]` in `~/.codex/config.toml`, plus `~/.codex/skills/speak/`
- **Goose:** `extensions.speak` in `~/.config/goose/config.yaml`, plus the speak section in `~/.config/goose/.goosehints`
- **Data:** `~/.config/speak`, `~/.local/state/speak`, `~/.cache/speak`

---

## Development

```sh
uv run --group dev pytest        # gate, cleaning, per-agent payloads, fallbacks, installer, MCP, focus
nix build 'path:.#speak'         # also runs the tests in the Nix sandbox
```

```
speak/
  clean.py      markdown → speakable line (drops code, paths, long numbers)
  gate.py       the attention gate (pure function)
  focus.py      goal + time box
  hooks.py      end-of-turn payloads: Claude, Codex, OpenCode
  deliver.py    route chain + playback + lock + log
  voice.py      Kokoro + model download/checksum
  mcp_server.py stdio MCP, no SDK dependency
  install.py    per-agent wiring, dry run by default
skills/ commands/ adapters/   shipped inside the wheel too
flake.nix  Dockerfile  docker/speak-docker
```

The base install has **no dependencies**. Kokoro (`onnxruntime`, `numpy`) is the optional `[kokoro]` extra.

## Known limits

- OpenCode 2.x: no end-of-turn line yet; its plugin event stream didn't deliver events in `opencode run`.
- Codex `notify`: confirmed in the binary, but it didn't fire in `codex exec`.
- Goose: the extension loads, but a full tool call hasn't been confirmed (the local model tested was unreliable).
- GPU image: built and wired for CDI and `--gpus`; a full run on the GPU is not yet confirmed.
- SHA-256 repo: install via the tarball URL (uv, pip and Nix), not `git+https` or `github:`.

## Licence

MIT. Kokoro model: Apache-2.0, via [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx).
