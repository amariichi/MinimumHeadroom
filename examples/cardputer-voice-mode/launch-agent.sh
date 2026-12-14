#!/usr/bin/env bash
set -euo pipefail
dir=$(cd -- "$(dirname -- "$0")" && pwd)
cd "$HOME/.local/share/minimum-headroom/cardputer"
export PATH="$HOME/.local/bin:$PATH"
export MH_FACE_AGENT_ID=__operator__ MH_FACE_AGENT_LABEL=Operator
export MH_FACE_SESSION_ID="cardputer-${1:?}"
case "$1" in
    codex)
        # Keep the user's normal Codex login and approvals. Configure only this launch.
        config=$(node --input-type=module -e '
          import {hostConfig} from "./current/host-config.mjs";
          import {join} from "node:path";
          const {mhRoot, faceUrl} = hostConfig();
          const face = new URL("/ws", faceUrl);
          face.protocol = face.protocol === "https:" ? "wss:" : "ws:";
          console.log(JSON.stringify(join(mhRoot, "scripts/run-bound-mcp-server.sh")));
          console.log(JSON.stringify(face.href));')
        IFS=$'\n' read -r -d '' -a values < <(printf '%s\0' "$config")
        cd "$dir"
        exec codex \
          -c "mcp_servers.minimum_headroom.command=${values[0]}" \
          -c 'mcp_servers.minimum_headroom.args=[]' \
          -c "mcp_servers.minimum_headroom.env={ FACE_WS_URL = ${values[1]}, MCP_TOOL_NAME_STYLE = \"underscore\", MH_FACE_SESSION_ID = \"cardputer-codex\" }"
        ;;
    claude)
        mcp=$(node --input-type=module -e '
          import {hostConfig} from "./current/host-config.mjs";
          import {join} from "node:path";
          const config = hostConfig();
          const face = new URL("/ws", config.faceUrl);
          face.protocol = face.protocol === "https:" ? "wss:" : "ws:";
          console.log(JSON.stringify({mcpServers: {"minimum-headroom": {
            command: join(config.mhRoot,"scripts/run-bound-mcp-server.sh"),
            env: {MCP_TOOL_NAME_STYLE: "underscore", FACE_WS_URL: face.href}
          }}}));')
        exec claude --mcp-config "$mcp" --settings '{"voice":{"enabled":false}}' --append-system-prompt "$(cat "$dir/GEMINI.md")"
        ;;
    agy)
        umask 077
        exec agy --log-file "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/mh-cardputer-agy.log"
        ;;
    *) exit 2 ;;
esac
