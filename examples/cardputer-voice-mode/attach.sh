#!/usr/bin/env bash
set -euo pipefail
dir=$(cd -- "$(dirname -- "$0")" && pwd)
export LC_ALL=C.UTF-8
if ! infocmp "${TERM:-dumb}" >/dev/null 2>&1; then export TERM=xterm-256color; fi
agent=${1:-operator}
case "$agent" in
  operator) name=mh-cardputer-view ;;
  claude|agy) name=mh-cardputer-$agent ;;
  *) exit 2 ;;
esac
target="=$name:"
# This also verifies the paired SSH peer before creating or attaching a session.
pane=$(node "$dir/host-config.mjs" "$agent")
if tmux has-session -t "$target" 2>/dev/null; then
  [[ $(tmux show-options -qv -t "$target" @mh_cardputer) == 1 ]] || { echo "Session name already in use: $name" >&2; exit 1; }
  view=$(tmux show-options -qv -t "$target" @mh_cardputer_view)
  # Older dedicated Claude and agy sessions already record their agent pane.
  if [[ -z $view ]]; then view=$(tmux show-options -qv -t "$target" @mh_cardputer_pane); fi
  if [[ $agent == operator && $(tmux show-options -qv -t "$target" @mh_cardputer_pane) != "$pane" ]]; then
    echo 'Detach the previous Cardputer view and reconnect.' >&2; exit 1
  fi
else
  if [[ $agent == operator ]]; then
    program=(python3 "$dir/pane-view.py" "$pane")
  else
    program=("$dir/launch-agent.sh" "$agent")
  fi
  view=$(tmux new-session -d -P -F '#{pane_id}' -s "$name" -n operator -c "$dir" "${program[@]}" \
    \; set-option -t "$target" @mh_cardputer 1 \; set-option -t "$target" destroy-unattached off)
fi
if [[ $agent != operator ]]; then pane=$view; fi
tmux list-keys -T root | sed 's/-T root /-T mh-cardputer /' | tmux source-file -
tmux source-file "$dir/space.tmux" \; set-option -t "$target" key-table mh-cardputer \
  \; set-option -t "$target" @mh_cardputer_view "$view" \; set-option -t "$target" @mh_cardputer_pane "$pane"
# Invalidate asynchronous drafts when the handheld changes focus, including away and back.
tmux set-option -oqt "$target" @mh_cardputer_epoch 0 \; set-hook -t "$target" 'after-select-pane[532]' 'set-option -F @mh_cardputer_epoch "#{e|+:#{@mh_cardputer_epoch},1}"' \
  \; set-hook -t "$target" 'after-select-window[532]' 'set-option -F @mh_cardputer_epoch "#{e|+:#{@mh_cardputer_epoch},1}"'
if [[ $agent == operator ]]; then
  # Use the operator's scrollback when the handheld enters its own copy mode.
  tmux set-hook -p -t "$view" 'after-copy-mode[532]' \
    "if-shell -F '#{pane_in_mode}' { send-keys -X -t $view cancel ; copy-mode -t $view -s $pane }"
  # tmux 3.2a has no fill-character option; its default padding also works.
  tmux set-option -qw -t "$view" fill-character ' '
  exec tmux attach-session -t "$target" \; set-option -t "$target" destroy-unattached on
fi
exec tmux attach-session -t "$target"
