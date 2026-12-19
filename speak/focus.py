"""Focus: one goal + a timer, shared by every agent on this machine.

Agents have no clock between turns. This gives them one, so they can say
"40 minutes on the login test, now in the CSS. Rabbit hole?"

  set_goal(goal)  start the clock      check()  goal, minutes, over?, advice, recent lines
  done()          stop, report total   due_nudge()  a time-box line, once per box (end-of-turn hook)
"""
import json
import math

from . import config


def _path():
    return config.STATE_DIR() / "focus.json"


def _read() -> dict | None:
    try:
        d = json.loads(_path().read_text())
        return d if isinstance(d, dict) and d.get("goal") else None
    except (OSError, ValueError):
        return None


def _write(d: dict | None):
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    if d is None:
        p.unlink(missing_ok=True)
    else:
        p.write_text(json.dumps(d))


def _minutes(f, now) -> int:
    return max(0, int((now - f["started"]) // 60))


def set_goal(goal: str, cwd: str, now: float) -> dict:
    f = {"goal": goal.strip(), "cwd": cwd, "started": now, "nudged_box": 0}
    _write(f)
    return f


def recent_lines(n=5) -> list[str]:
    p = config.STATE_DIR() / "spoken.log"
    try:
        return [l.split("\t", 3)[-1] for l in p.read_text().splitlines()[-n:]]
    except OSError:
        return []


def check(now: float, cfg: dict) -> dict:
    f = _read()
    if not f:
        return {"goal": None, "advice": "no focus set. Ask the user what this session is for, then focus set."}
    mins, box = _minutes(f, now), int(cfg.get("focus_minutes", 25) or 0)
    over = bool(box) and mins >= box
    advice = (f"Over the {box}-minute box. Compare your current work to the goal. If it has drifted, "
              "it may be a rabbit hole: announce it and ask whether to continue, park it, or switch."
              if over else "On the clock. Keep work tied to the goal; say so if it drifts.")
    return {"goal": f["goal"], "cwd": f.get("cwd"), "minutes": mins, "over": over,
            "advice": advice, "recent": recent_lines()}


def done(now: float) -> dict | None:
    f = _read()
    if not f:
        return None
    _write(None)
    return {"goal": f["goal"], "minutes": _minutes(f, now)}


def due_nudge(now: float, cfg: dict) -> str | None:
    """A spoken time-box line when a new box is crossed (25, 50, ...). Once per box."""
    box = int(cfg.get("focus_minutes", 25) or 0)
    f = _read()
    if not f or not box:
        return None
    crossed = math.floor(_minutes(f, now) / box)
    if crossed <= f.get("nudged_box", 0):
        return None
    f["nudged_box"] = crossed
    _write(f)
    return f"{crossed * box} minutes on {f['goal']}. Rabbit hole? Say keep going, park it, or switch."
