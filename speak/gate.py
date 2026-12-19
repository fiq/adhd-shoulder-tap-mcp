"""The attention gate: decide whether a line is worth interrupting you for.

Pure function over (config, state, now) so it is easy to test.
"""
LEVELS = {"info": 0, "update": 1, "urgent": 2}
MODE_FLOOR = {"off": 99, "urgent": 2, "normal": 1, "chatty": 0}


def _in_quiet(hour: int, spec: str) -> bool:
    if not spec:
        return False
    try:
        a, b = (int(x.split(":")[0]) for x in spec.split("-"))
    except ValueError:
        return False
    return a <= hour < b if a < b else (hour >= a or hour < b)


def decide(level, text, source, cwd, now, state, cfg, hour, announced=None):
    """Return (speak: bool, reason: str). source is 'announce' (agent chose) or 'turn' (end of turn)."""
    lv = LEVELS.get(level, 1)
    if lv < MODE_FLOOR.get(cfg.get("mode", "normal"), 1):
        return False, f"mode {cfg.get('mode')} drops {level}"
    if lv < 2 and _in_quiet(hour, cfg.get("quiet_hours", "")):
        return False, "quiet hours"
    last = state.get("last_spoken") or {}
    if text and last.get("text") == text and now - last.get("ts", 0) < cfg.get("dedupe_seconds", 120):
        return False, "same line just spoken"
    if source == "turn":
        if announced is True:                 # the agent's own transcript says it announced this turn
            return False, "agent already announced this turn"
        ann = state.get("last_announce") or {}
        if announced is None and ann.get("cwd") == cwd and now - ann.get("ts", 0) < cfg.get("turn_dedupe_seconds", 45):
            return False, "an agent announced here moments ago"
    if lv < 2 and now - last.get("ts", 0) < cfg.get("rate_seconds", 20):
        return False, "rate limit"
    return True, "ok"
