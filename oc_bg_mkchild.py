#!/usr/bin/env python3
"""Generate a CHILD opencode config = clone of the user's global config, minus the oc_bg MCP
server and with the built-in subagent/task tool DENIED, so a spawned agent can never recurse.

Writes into an isolated XDG config dir; `oc_bg_child.sh` points a child `opencode run` at it
via XDG_CONFIG_HOME. The API key is copied as-is (kept on disk, never printed/echoed).

Usage: oc_bg_mkchild.py <src_global_config> <child_xdg_root>
Prints the path of the generated opencode.json.
"""
import json, os, sys

def main():
    src, out_root = sys.argv[1], sys.argv[2]
    conf_dir = os.path.join(out_root, "opencode")
    os.makedirs(conf_dir, exist_ok=True)
    cfg = json.load(open(src))
    # 1) drop oc_bg MCP so a child can never spawn more children via it
    mcp = cfg.get("mcp")
    if isinstance(mcp, dict):
        mcp.pop("oc_bg", None)
    # 2) deny the built-in subagent/task tool so a child cannot nest sessions at all
    perm = cfg.setdefault("permission", {})
    for key in ("task", "tasks"):
        if isinstance(perm, dict) and key in perm:
            perm[key] = "deny"
    out = os.path.join(conf_dir, "opencode.json")
    with open(out, "w") as fh:
        json.dump(cfg, fh, indent=2)
    print(out)

if __name__ == "__main__":
    main()
