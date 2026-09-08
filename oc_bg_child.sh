#!/usr/bin/env bash
# oc_bg_child — runs the job inside a fresh session, wires stdin->ctrl FIFO, tracks pid/pgid.
# Invoked by oc_bg:
#   setsid oc_bg_child '<cmd>' <id>          -> run a plain shell command
#   setsid oc_bg_child -A '<prompt>' <id>    -> run as a FRESH headless opencode session
#                                                (exact config, minus oc_bg MCP; task tool denied)
set -euo pipefail
DIR="${OC_BG_STATE_DIR:-$HOME/.local/state/oc_bg}"
OPENCODE_BIN="${OPENCODE_BIN:-$(command -v opencode)}"

if [ "${1:-}" = "-A" ]; then
  prompt="$2"; id="$3"
  GLOBAL="${OPENCODE_GLOBAL_CONFIG:-$HOME/.config/opencode/opencode.json}"
  CHILD_ROOT="$DIR/child-config"
  # clone global config, strip oc_bg MCP, deny built-in subagent/task tool
  if [ -f "$GLOBAL" ]; then
    mkdir -p "$CHILD_ROOT"
    python3 "$DIR/oc_bg_mkchild.py" "$GLOBAL" "$CHILD_ROOT" >/dev/null 2>&1 || true
    export XDG_CONFIG_HOME="$CHILD_ROOT"
    # ISOLATE the child's data/state dirs too. Without this the child's `opencode run`
    # writes its session into the SAME opencode.db as the main serve (~/.local/share/opencode),
    # so its sessions appear in the main serve's /session list and openbot's pick_sid can
    # grab one. Children get their own DB/cache entirely, invisible to the main serve.
    export XDG_DATA_HOME="$CHILD_ROOT/data"
    export XDG_STATE_HOME="$CHILD_ROOT/state"
  fi
  # record pid + process-group pid BEFORE exec so oc_bg can control this session.
  # `exec` makes the opencode process take on our pid/pgid (we are the session leader).
  echo $$ > "$DIR/$id.pid"
  echo "$(ps -o pgid= -p $$ | tr -d ' ')" > "$DIR/$id.pgid"
  echo READY
  # Hard boundary keeps a child from ever spawning its own subagents.
  BOUNDARY='You are a single, self-contained worker session. HARD BOUNDARY: you MUST NOT spawn
any subagent, child session, or further background worker. Do NOT use the task/subagent tool,
do NOT call oc_bg, do NOT launch any other opencode or agent process. Complete ALL requested work
directly in THIS session using only the tools you already have. If the work is large, break it
into ordered steps and execute them here sequentially; never delegate.'
  # stdin = /dev/null. opencode run passes the prompt as an arg (non-interactive) and
  # MUST NOT bind stdin to the control FIFO: with `<>` (O_RDWR) the process owns the only
  # writer fd, so read(0) never reaches EOF and opencode wedges before its first LLM call.
  # stdin-control (-msg) is only meaningful for oc_bg_spawn bash jobs below.
  exec "$OPENCODE_BIN" run "$BOUNDARY

TASK:
$prompt" </dev/null
fi

cmd="$1"; id="$2"
# record our own pid + process-group pid (we are the session/pg leader)
echo $$ > "$DIR/$id.pid"
echo "$(ps -o pgid= -p $$ | tr -d ' ')" > "$DIR/$id.pgid"
echo READY
# run the job with stdin bound to the control FIFO.
# Use '<>' (O_RDWR) so opening the FIFO does NOT block waiting for a writer;
# a plain '<' would deadlock and the job would never actually run.
exec bash -lc "$cmd" <> "$DIR/$id.in"
