"""Cardputer discovery and diagnostics, shared by setup and the voice workers."""

import ipaddress
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from camera import camera_status

BASE = Path.home() / ".local/lib/minimum-headroom/cardputer-mode"
SSH = ["ssh", "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6"]
HOST_DIR = '"$HOME/.local/share/minimum-headroom/cardputer/current"'
TAILNET = ipaddress.ip_network("100.64.0.0/10")


def output(args):
    return subprocess.check_output(args, text=True, timeout=15).strip()


def settings():
    return json.loads((BASE / "device.json").read_text())


def select_audio(items, override, kind):
    items = [i for i in items if i.get("name") and not i["name"].endswith(".monitor")]
    if override:
        matches = [i for i in items if i["name"] == override]
    else:
        matches = [i for i in items if "es8389" in json.dumps(i.get("properties", {})).lower()]
        if not matches:
            matches = items
    if len(matches) != 1:
        names = ", ".join(i["name"] for i in items) or "(none)"
        raise ValueError(f"Select --{kind} from the available devices: {names}")
    return matches[0]["name"]


def keyboard(override=None, sysroot=Path("/sys/class/input"), devroot=Path("/dev/input")):
    events = [
        devroot / p.name
        for p in sorted(sysroot.glob("event*"))
        if (p / "device/name").read_text().strip().lower().startswith("tca8418")
    ]
    if override:
        candidate = Path(override)
        if (
            candidate.is_absolute()
            and candidate.resolve() in events
            and os.access(candidate, os.R_OK)
        ):
            return str(candidate)
    elif len(events) == 1 and os.access(events[0], os.R_OK):
        names = [p for p in sorted((devroot / "by-path").glob("*")) if p.resolve() == events[0]]
        return str(next(iter(names), events[0]))
    raise ValueError(
        "Need read access to the built-in tca8418 keyboard. Check the input group and --keyboard."
    )


def inspect(options):
    for cmd in (
        "ssh",
        "tailscale",
        "pactl",
        "paplay",
        "parec",
        "ffmpeg",
        "systemd-run",
        "systemctl",
        "tail",
    ):
        if not shutil.which(cmd):
            raise ValueError(f"Missing handheld command: {cmd}")
    import av

    av.Codec("libopus", "w")
    output(["systemctl", "--user", "show-environment"])  # Require the login user's systemd manager.
    config = {"pc": options["pc"], "keyboard": keyboard(options.get("keyboard"))}
    for kind, collection in (("microphone", "sources"), ("speaker", "sinks")):
        items = json.loads(output(["pactl", "-f", "json", "list", collection]))
        config[kind] = select_audio(items, options.get(kind), kind)
    peer = output(["tailscale", "ip", "-4"])
    connection = output([*SSH, "-nT", config["pc"], 'printf "%s" "$SSH_CONNECTION"']).split()
    if ipaddress.ip_address(peer) not in TAILNET or len(connection) != 4 or connection[0] != peer:
        raise ValueError(
            "Handheld-to-PC SSH must use the paired handheld's Tailscale IPv4 address."
        )
    return {**config, "peer": peer, "pcAddress": connection[2], "camera": camera_status()}


def main():
    cfg = settings()
    if sys.argv[1:2] == ["get"] and sys.argv[2:] in (["pc"], ["speaker"]):
        print(cfg[sys.argv[2]])
    elif sys.argv[1:] == ["doctor"]:
        info = inspect(cfg)
        for key in ("keyboard", "microphone", "speaker", "peer", "camera"):
            print(f"{key}: {info[key]}", flush=True)
        subprocess.run(
            [*SSH, "-nT", cfg["pc"], "exec node " + HOST_DIR + "/doctor.mjs"], check=True
        )
    else:
        raise ValueError("Usage: device.py doctor | get pc | get speaker")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
