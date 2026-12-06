# tmux queues short taps on the originating client so the next letter cannot overtake them.
bind-key -T mh-cardputer Space if-shell -F '#{&&:#{==:#{pane_id},#{@mh_cardputer_pane}},#{==:#{pane_in_mode},0}}' {
    if-shell "! printf '%s\\n' '#{client_pid} #{pane_id}' | socat -t 1.8 -T 2 STDIO UNIX-CONNECT:/run/user/$(id -u)/mh-cardputer-ptt.sock 2>/dev/null | grep -qx hold" 'send-keys Space'
} {
    send-keys Space
}
