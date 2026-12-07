# tmux queues short taps on the originating client so the next letter cannot overtake them.
bind-key -T mh-cardputer Space if-shell -F '#{&&:#{==:#{pane_id},#{@mh_cardputer_view}},#{==:#{pane_in_mode},0}}' {
    if-shell "! printf '%s\\n' '#{client_pid} #{@mh_cardputer_pane}' | socat -t 1.8 -T 2 STDIO UNIX-CONNECT:/run/user/$(id -u)/mh-cardputer-ptt.sock 2>/dev/null | grep -qx hold" 'send-keys Space'
} {
    send-keys Space
}
# The stock handheld CLI sends F2 (Fn+2) as a terminal function key.
bind-key -T mh-cardputer F2 if-shell -F '#{&&:#{==:#{pane_id},#{@mh_cardputer_view}},#{==:#{pane_in_mode},0}}' {
    run-shell "printf 'camera %s\\n' '#{client_pid} #{@mh_cardputer_pane}' | socat -t 1.8 -T 2 STDIO UNIX-CONNECT:/run/user/$(id -u)/mh-cardputer-ptt.sock >/dev/null"
} {
    send-keys F2
}

# Preserve the Meta shortcut for terminals that encode Alt+c.
bind-key -T mh-cardputer M-c if-shell -F '#{&&:#{==:#{pane_id},#{@mh_cardputer_view}},#{==:#{pane_in_mode},0}}' {
    run-shell "printf 'camera %s\\n' '#{client_pid} #{@mh_cardputer_pane}' | socat -t 1.8 -T 2 STDIO UNIX-CONNECT:/run/user/$(id -u)/mh-cardputer-ptt.sock >/dev/null"
} {
    send-keys M-c
}
