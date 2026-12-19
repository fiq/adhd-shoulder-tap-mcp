"""Minimal stdio MCP server (newline-delimited JSON-RPC). One tool: `announce`.

No SDK dependency, so the base install stays pure Python.
stdout is the protocol channel: nothing else may print to it.
"""
import json
import os
import sys

from . import __version__

TOOL = {
    "name": "announce",
    "description": (
        "Say one short line out loud to the user, who is multitasking. Use ONLY when it is worth "
        "interrupting them: you need their answer or approval, you are blocked, something failed or is "
        "risky, or a long task finished. Not for routine progress. "
        "Write for the ear: '<what changed>. <what you need>.' Max ~20 plain words, active voice, "
        "no paths, code, IDs or long numbers (say 'see screen'). The project name is added for you."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The line to speak, e.g. 'Tests pass. Need a yes on the deploy.'"},
            "level": {"type": "string", "enum": ["urgent", "update", "info"], "default": "update",
                      "description": "urgent = needs them now / blocked / risk; update = done or key finding; info = minor"},
        },
        "required": ["text"],
    },
}


def _reply(id_, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": id_}
    msg["error" if error else "result"] = error or result
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def _call(args):
    from .cli import prepare, spawn_delivery
    text = str(args.get("text", ""))
    level = args.get("level", "update")
    if level not in ("urgent", "update", "info"):
        level = "update"
    ok, reason, line = prepare(text, level, "announce", os.getcwd())
    if ok:
        spawn_delivery(line, level)
        return f"spoken: {line}"
    return f"not spoken ({reason}). The user can still read your reply."


def serve():
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError:
            _reply(None, error={"code": -32700, "message": "parse error"})
            continue
        method, id_ = msg.get("method"), msg.get("id")
        if id_ is None:                      # notification: no reply
            continue
        if method == "initialize":
            pv = (msg.get("params") or {}).get("protocolVersion") or "2025-06-18"
            _reply(id_, {"protocolVersion": pv, "capabilities": {"tools": {}},
                         "serverInfo": {"name": "speak", "version": __version__}})
        elif method == "ping":
            _reply(id_, {})
        elif method == "tools/list":
            _reply(id_, {"tools": [TOOL]})
        elif method == "tools/call":
            params = msg.get("params") or {}
            if params.get("name") != "announce":
                _reply(id_, error={"code": -32602, "message": f"unknown tool {params.get('name')}"})
                continue
            try:
                text = _call(params.get("arguments") or {})
                _reply(id_, {"content": [{"type": "text", "text": text}], "isError": False})
            except Exception as e:           # never crash the agent's session
                _reply(id_, {"content": [{"type": "text", "text": f"speak error: {e}"}], "isError": True})
        else:
            _reply(id_, error={"code": -32601, "message": f"method not found: {method}"})
    return 0
