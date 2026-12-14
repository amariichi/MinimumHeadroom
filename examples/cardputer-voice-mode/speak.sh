#!/usr/bin/env bash
set -euo pipefail
dir=$(cd -- "$(dirname -- "$0")" && pwd)
pc=$(python3 "$dir/device.py" get pc)
speaker=$(python3 "$dir/device.py" get speaker)
agent=${MH_CARDPUTER_AGENT:-operator}
case "$agent" in operator|codex|claude|agy) ;; *) exit 2 ;; esac
ssh -nT -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=5 \
    -o ServerAliveInterval=5 -o ServerAliveCountMax=2 "$pc" \
    'exec node "$HOME/.local/share/minimum-headroom/cardputer/current/replies.mjs"' "$agent" |
    ffmpeg -nostdin -hide_banner -loglevel error -probesize 32 -analyzeduration 1 \
        -protocol_whitelist pipe -f ogg -i pipe:0 -af 'asetpts=N/SR/TB' \
        -ar 24000 -ac 1 -f s16le -flush_packets 1 pipe:1 |
    paplay --client-name=Minimum-Headroom --stream-name=Spoken-replies --device="$speaker" \
        --raw --format=s16le --rate=24000 --channels=1 --latency-msec=100
