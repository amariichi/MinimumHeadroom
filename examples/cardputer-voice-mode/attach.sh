#!/usr/bin/env bash
set -euo pipefail
dir=$(cd -- "$(dirname -- "$0")" && pwd)
export LC_ALL=C.UTF-8
if ! infocmp "${TERM:-dumb}" >/dev/null 2>&1; then export TERM=xterm-256color; fi
agent=${1:-operator}
case "$agent" in
  operator) name=mh-cardputer ;;
  claude|agy) name=mh-cardputer-$agent ;;
  *) exit 2 ;;
esac
target="=$name:"
details=$(node "$dir/host-config.mjs" "$agent")
mapfile -t fields <<< "$details"
if tmux has-session -t "$target" 2>/dev/null; then
  [[ $(tmux show-options -qv -t "$target" @mh_cardputer) == 1 ]] || { echo "Session name already in use: $name" >&2; exit 1; }
elif [[ $agent == operator ]]; then
  tmux new-session -d -s "$name" -t "${fields[0]}" \; set-option -t "$target" @mh_cardputer 1
else
  tmux new-session -d -s "$name" -n operator -c "$dir" "$dir/launch-agent.sh" "$agent" \; set-option -t "$target" @mh_cardputer 1 \; set-option -t "$target" destroy-unattached off
fi
if [[ $agent == operator ]]; then
  pane=${fields[2]}
  tmux select-window -t "$name:${fields[1]}"
else
  pane=$(tmux display-message -p -t "$target" '#{pane_id}')
fi
tmux list-keys -T root | sed 's/-T root /-T mh-cardputer /' | tmux source-file -
tmux source-file "$dir/space.tmux" \; set-option -t "$target" key-table mh-cardputer \; set-option -t "$target" @mh_cardputer_pane "$pane"
# list-clients reports the shared window's pane even for an active-pane client.
# Track pane selections in this session so asynchronous drafts can recheck the handheld focus.
tmux set-option -t "$target" @mh_cardputer_epoch 0 \; set-hook -t "$target" 'after-select-pane[532]' 'set-option -F @mh_cardputer_epoch "#{e|+:#{@mh_cardputer_epoch},1}"'
if [[ $agent == operator ]]; then
  exec tmux attach-session -f active-pane,ignore-size -t "$target" \; select-pane -t "$name:${fields[1]}.${fields[3]}" \; set-option -t "$target" destroy-unattached on
fi
exec tmux attach-session -t "$target"
