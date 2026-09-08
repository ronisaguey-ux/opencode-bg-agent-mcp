#!/usr/bin/env python3
"""oc_bg MCP server — expose oc_bg (detached background worker / subagent runner) as MCP tools.
Stdio, newline-delimited JSON-RPC 2.0 (MCP stdio transport). No external deps.
Tools: oc_bg_spawn, oc_bg_agent, oc_bg_msg, oc_bg_pause, oc_bg_resume, oc_bg_kill, oc_bg_log, oc_bg_status, oc_bg_list

Portable: set OC_BG_BIN to the path of the oc_bg script (default: oc_bg next to this file,
falling back to $HOME/.local/bin/oc_bg).
"""
import json, subprocess, sys, os

_HERE = os.path.dirname(os.path.abspath(__file__))
OC_BG = os.environ.get("OC_BG_BIN") or (os.path.join(_HERE, "oc_bg") if os.path.isfile(os.path.join(_HERE, "oc_bg")) else os.path.expanduser("~/.local/bin/oc_bg"))

def run(args, timeout=60):
    """Run oc_bg with args, return trimmed stdout or raise."""
    p = subprocess.run([OC_BG, *args], capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"oc_bg {' '.join(args)} rc={p.returncode} err={p.stderr.strip()}")
    return p.stdout.strip()

TOOLS = [
    {"name": "oc_bg_spawn", "description":
        "Start a command as a DETACHED background process (new session, no tty, headless). "
        "Returns immediately (non-blocking) with OCBG_ID + PID + PGID + LOG + CTRL so you can "
        "keep working while it runs. Use this to run subagent/task work in parallel instead of "
        "blocking. Args: cmd (string). Then poll oc_bg_log/oc_bg_status.",
     "inputSchema": {"type": "object", "properties": {
         "cmd": {"type": "string", "description": "Shell command to run detached"}},
         "required": ["cmd"]}},
    {"name": "oc_bg_agent", "description":
        "Start a task as a FRESH headless opencode session (child subagent) using this machine's "
        "exact opencode config (all MCP servers, skills, agent prompt) MINUS the oc_bg MCP itself, "
        "and with the built-in task/subagent tool DENIED — so the child can never recurse / spawn "
        "its own subagents. Non-blocking: returns OCBG_ID + PID + PGID + LOG + CTRL immediately. "
        "Poll oc_bg_log/oc_bg_status. See also oc_bg_spawn for a plain shell command, or oc_bg_agent. "
        "Args: prompt (string).",
     "inputSchema": {"type": "object", "properties": {
         "prompt": {"type": "string", "description": "Task prompt for the child session"}},
         "required": ["prompt"]}},
    {"name": "oc_bg_msg", "description":
        "Send a line of text to a running oc_bg job's stdin (control channel).",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"}, "text": {"type": "string"}}, "required": ["id", "text"]}},
    {"name": "oc_bg_pause", "description": "SIGSTOP the whole process group of a job (pause).",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "oc_bg_resume", "description": "SIGCONT a paused job's process group.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "oc_bg_kill", "description": "SIGTERM then SIGKILL a job's process group.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "oc_bg_log", "description": "Show a job's stdout/stderr output so far.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "oc_bg_status", "description": "Check a job's state: running / stopped / exited.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "oc_bg_list", "description": "List all known oc_bg jobs and their state.",
     "inputSchema": {"type": "object", "properties": {}}},
]

def handle(req):
    """Return the response BODY as a dict, or None to send nothing (notifications).
    Every non-None return is normalized into the MCP envelope in main() (id+jsonrpc added),
    so responses are spec-correct: {"jsonrpc":"2.0","id":N,"result":{...}} for success and
    {"jsonrpc":"2.0","id":N,"error":{...}} for a protocol/method error.
    A tool-call failure is returned as result.isError=true (that is a valid result, not a
    protocol error)."""
    method = req.get("method")
    params = req.get("params") or {}
    if method == "initialize":
        return {"result": {"protocolVersion": "2024-11-05",
                           "capabilities": {"tools": {}},
                           "serverInfo": {"name": "oc_bg", "version": "2.0"}}}
    if method == "notifications/initialized":
        return None
    if method == "ping":
        # liveness/health check. opencode sends this after init; returning empty result keeps
        # the connection healthy. (An error here reads as "server unavailable" -> MCP failed.)
        return {"result": {}}
    if method == "tools/list":
        return {"result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "oc_bg_spawn":
                out = run([args["cmd"]], timeout=15)
            elif name == "oc_bg_agent":
                out = run(["-agent", args["prompt"]], timeout=15)
            elif name == "oc_bg_msg":
                out = run(["-msg", args["id"], args["text"]], timeout=10)
            elif name == "oc_bg_pause":
                out = run(["-pause", args["id"]], timeout=10)
            elif name == "oc_bg_resume":
                out = run(["-resume", args["id"]], timeout=10)
            elif name == "oc_bg_kill":
                out = run(["-kill", args["id"]], timeout=15)
            elif name == "oc_bg_log":
                out = run(["-log", args["id"]], timeout=10)
            elif name == "oc_bg_status":
                out = run(["-status", args["id"]], timeout=10)
            elif name == "oc_bg_list":
                out = run(["-list"], timeout=10)
            else:
                return {"result": {"content": [{"type": "text",
                        "text": f"unknown tool {name}"}], "isError": True}}
            return {"result": {"content": [{"type": "text", "text": out}]}}
        except Exception as e:
            return {"result": {"content": [{"type": "text",
                    "text": f"{type(e).__name__}: {e}"}], "isError": True}}
    return {"error": {"code": -32601, "message": f"unhandled method {method}"}}

def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req)
        if resp is None:
            continue
        # MCP response envelope: {"jsonrpc":"2.0","id":N,"result":{...}} or {"error":{...}}.
        resp["id"] = req.get("id")
        resp["jsonrpc"] = "2.0"
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()

if __name__ == "__main__":
    main()
