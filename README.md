# oc_bg — Detached Background Runner as MCP Tools

Run any command (including sub-agent / task work) as a **truly detached background process** and
keep working while it runs. Exposed to your agent as MCP tools so it can spawn, message, pause,
resume, kill, and inspect jobs — all non-blocking.

Uses OS process groups (`setsid`) + `SIGSTOP`/`SIGCONT`/`SIGTERM`/`SIGKILL`, so it works with
**any** agent host (opencode, Claude Code, etc.). No extra Python deps; single-file stdio MCP server.

## Why

- Your host's built-in sub-agent/task tool often **blocks** (runs tasks sequentially, parent waits).
- `oc_bg` detaches into its own session so the parent call returns instantly.
- Full control channel: feed stdin, pause the whole process group (release the machine), resume,
  or kill it — all by **PID / PGID**, never by `pkill` (so it can't nuke unrelated processes).

## Files

| File            | Purpose                                                        |
|-----------------|----------------------------------------------------------------|
| `oc_bg`         | The worker: spawn/msg/pause/resume/kill/log/status/list        |
| `oc_bg_child.sh`| Inner runner; records pid/pgid, wires stdin → control FIFO      |
| `oc_bg_mcp.py`  | MCP server (stdio) that wraps `oc_bg` as tools                  |

## Install

```bash
# 1. Put the three files in a dir (this repo, or copy to ~/.local/bin or ~/.local/state/oc_bg)
#   oc_bg             -> executable worker
#   oc_bg_child.sh    -> sibling of oc_bg (auto-detected)
#   oc_bg_mcp.py      -> the MCP server

chmod +x oc_bg oc_bg_child.sh oc_bg_mcp.py
```

Paths are **portable**. Override with env vars if you want a different location:
- `OC_BG_STATE_DIR` — where job state (`*.pid`, `*.pgid`, `*.cmd`, `*.in`, `*.log`) lives.
  Default `$HOME/.local/state/oc_bg`.
- `OC_BG_CHILD` — explicit path to `oc_bg_child.sh`. Default: sibling of `oc_bg`.
- `OC_BG_BIN` — for `oc_bg_mcp.py`, explicit path to the `oc_bg` script. Default: `oc_bg`
  next to the MCP file, else `~/.local/bin/oc_bg`.

## MCP config

Register the server in your agent's config (example for `opencode.json`):

```jsonc
{
  "mcp": {
    "oc_bg": {
      "type": "local",
      "command": ["python3", "/absolute/path/to/oc_bg_mcp.py"],
      "enabled": true
    }
  }
}
```

or for Claude Code (`~/.claude.json` / `.mcp.json`):

```jsonc
{
  "mcpServers": {
    "oc_bg": {
      "command": "python3",
      "args": ["/absolute/path/to/oc_bg_mcp.py"]
    }
  }
}
```

## MCP tools

| Tool            | Args                         | Effect                                        |
|-----------------|------------------------------|-----------------------------------------------|
| `oc_bg_spawn`   | `cmd` (string)               | Start detached; returns `OCBG_ID PID PGID LOG CTRL` |
| `oc_bg_msg`     | `id`, `text`                 | Write a line to the job's stdin                |
| `oc_bg_pause`   | `id`                         | `SIGSTOP` the whole process group              |
| `oc_bg_resume`  | `id`                         | `SIGCONT` the stopped group                    |
| `oc_bg_kill`    | `id`                         | `SIGTERM` then `SIGKILL` the group             |
| `oc_bg_log`     | `id`                         | Print the job's stdout/stderr so far           |
| `oc_bg_status`  | `id`                         | Show `running` / `stopped` / `exited`          |
| `oc_bg_list`    | —                            | List all known jobs + state                    |

## Worker CLI

```bash
oc_bg 'sleep 30 && echo done'     # start detached; prints OCBG_ID= PID= PGID= LOG= CTRL=
oc_bg -status <id>                # state
oc_bg -log <id>                   # output
oc_bg -pause <id>                 # SIGSTOP group
oc_bg -resume <id>                # SIGCONT group
oc_bg -kill <id>                  # TERM then KILL group
oc_bg -list                       # all jobs
```

## Notes

- Control signals go to the **process group** (`kill -SIG -PGID`), so the whole job tree is
  stopped/killed together — and nothing outside it is ever touched.
- `-pause`/`-resume` are no-ops on already-exited jobs (correct semantics).
- If a job is in the middle of holding a machine-critical resource, prefer `-pause` (free the CPU)
  over `-kill`; `-kill` is for when you truly want it gone.

## Our stack

Built inside our own agent stack and recommended alongside it:

- [tool-call-compactor](https://github.com/ronisaguey-ux/tool-call-compactor) — one MCP entry point for an agent: grouped tools, budgeted results, a single config line.
- [wake-condom](https://github.com/ronisaguey-ux/wake-condom) — delivers a wake into a pinned agent session, budget-checked and quiet-hours aware.
- [commit-condom](https://github.com/ronisaguey-ux/commit-condom) — the pre-push gate these commits go through: file and line caps, conventional subjects, secret scan.
- [token-condom](https://github.com/ronisaguey-ux/token-condom) — trims tool output (JSON, logs, tables) before it reaches the model.
- [memory-condom](https://github.com/ronisaguey-ux/memory-condom) — append-only agent memory rendered into AGENTS.md, artifacts for the long text.
- [secret-condom](https://github.com/ronisaguey-ux/secret-condom) — keeps credentials out of the tree and out of every diff.
- [free-ai](https://github.com/ronisaguey-ux/free-ai) — the fallback model lane when the paid provider is down or rate-limited.

This project still runs standalone, but outside that stack you re-wire delivery, model fallback and
the commit gate yourself.
