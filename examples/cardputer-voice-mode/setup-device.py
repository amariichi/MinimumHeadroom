"""Install the staged bundle under the handheld login user's home directory."""

import fcntl
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from device import BASE, inspect, output

LIB = ".local/lib/minimum-headroom/cardputer-mode"
UNITS = Path.home() / ".config/systemd/user"
LAUNCHER = Path.home() / ".local/bin/mh"
NAMES = ("cardputer-ptt", "cardputer-replies", "cardputer-replies@")
FILES = ("camera.py", "ptt.py", "speak.sh", "device.py", "device.json")
MARK = "# Installed by Minimum Headroom Cardputer voice mode."


def atomic(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.chmod(tmp.name, mode)
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def unit(name):
    program = f"/bin/bash %h/{LIB}/speak.sh"
    if name == "cardputer-ptt":
        program = f"/usr/bin/python3 %h/{LIB}/ptt.py"
    return f"""{MARK}
[Unit]
Description=Minimum Headroom {name}
StopWhenUnneeded=yes
PartOf=mh-cardputer-mode.service

[Service]
Environment=MH_CARDPUTER_AGENT=%i
ExecStart={program}
Restart=always
RestartSec=2
""".encode()


def managed_paths():
    for p in [LAUNCHER, *(UNITS / (name + ".service") for name in NAMES)]:
        if p.is_symlink():
            raise ValueError(f"Refusing to replace symlink {p}")
        if p.exists():
            data = p.read_text()
            legacy = (
                f'dir="$HOME/{LIB}"' in data
                if p == LAUNCHER
                else f"Description=Minimum Headroom {p.stem}" in data and LIB in data
            )
            if MARK not in data and not legacy:
                raise ValueError(f"Another application owns {p}")
    if BASE.is_symlink() or any((BASE / name).is_symlink() for name in FILES):
        raise ValueError(f"Unexpected symlink in {BASE}")


def apply(changes):
    old = {p: (p.read_bytes(), p.stat().st_mode & 0o777) if p.exists() else None for p in changes}

    def write(entries):
        for p, entry in entries.items():
            if entry is None:
                p.unlink(missing_ok=True)
            else:
                atomic(p, *entry)

    try:
        write(changes)
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    except BaseException:
        write(old)
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        raise


def configure(options):
    op = options["action"]
    managed_paths()
    if op == "prepare":
        print(json.dumps(inspect(options)))
        return
    if (
        subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet", "mh-cardputer-mode.service"]
        ).returncode
        == 0
    ):
        raise ValueError("Detach the running handheld mh session before changing the installation.")
    record = BASE / "device.json"
    installed = json.loads(record.read_bytes()) if record.exists() else None
    if op == "uninstall":
        if output(["tailscale", "ip", "-4"]) != options["peer"]:
            raise ValueError("This is not the paired handheld.")
        if installed is None:
            return  # The previous uninstall may have lost its SSH acknowledgement.
        if installed["pcAddress"] != options["pcAddress"]:
            raise ValueError("This handheld is paired to a different PC.")
        apply(
            {
                p: None
                for p in [
                    LAUNCHER,
                    *(BASE / n for n in FILES),
                    *(UNITS / (n + ".service") for n in NAMES),
                ]
            }
        )
        return
    config = inspect(options)
    if (
        op != "install"
        or config["peer"] != options["peer"]
        or config["pcAddress"] != options["pcAddress"]
    ):
        raise ValueError("SSH pairing changed. Run the installer again.")
    if installed and installed["pcAddress"] != config["pcAddress"]:
        raise ValueError("Uninstall the handheld from its paired PC before changing hosts.")
    for name in NAMES[:2]:
        state = subprocess.run(
            ["systemctl", "--user", "is-enabled", name + ".service"], text=True, capture_output=True
        )
        if (state.stdout or "").strip() in {"enabled", "enabled-runtime"}:
            raise ValueError(
                f"Disable the existing always-on service first: systemctl --user disable --now {name}.service"
            )
    changes = {
        BASE / file: (Path(file).read_bytes(), 0o644) for file in FILES if file != "device.json"
    }
    changes[BASE / "device.json"] = (json.dumps(config).encode(), 0o600)
    changes[LAUNCHER] = (Path("mh").read_bytes(), 0o755)
    changes.update({UNITS / (n + ".service"): (unit(n), 0o644) for n in NAMES})
    apply(changes)


def main():
    options = json.loads(Path("request.json").read_text())
    if options["action"] == "prepare":
        configure(options)
        return
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    with (runtime / "mh-cardputer-device-install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        configure(options)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
