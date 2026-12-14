"""Pair one Cardputer with this PC account and install over normal SSH."""

import argparse
import fcntl
import getpass
import hashlib
import io
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
HOST_FILES = (
    "attach.sh",
    "pane-view.py",
    "space.tmux",
    "launch-agent.sh",
    "GEMINI.md",
    "AGENTS.md",
    "receiver.mjs",
    "photo.mjs",
    "replies.mjs",
    "draft.mjs",
    "tmux-draft.mjs",
    "host-config.mjs",
    "doctor.mjs",
)
DEVICE_FILES = ("setup-device.py", "device.py", "camera.py", "ptt.py", "speak.sh", "mh")
REMOTE_SETUP = """set -eu
umask 077
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
cd "$stage"
tar -xf -
python3 setup-device.py
"""


def destination(value):
    if not re.fullmatch(r"(?:[\w][\w.-]*@)?[\w][\w.-]*", value, re.ASCII):
        raise ValueError(
            "Use a Tailscale IPv4 address, DNS name or SSH alias, optionally with user@."
        )
    return value


def send_bundle(ssh, options):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as bundle:
        for name in DEVICE_FILES:
            bundle.add(HERE / name, arcname=name)
        data = json.dumps(options).encode()
        header = tarfile.TarInfo("request.json")
        header.size = len(data)
        bundle.addfile(header, io.BytesIO(data))
    return (
        subprocess.run(
            [*ssh, REMOTE_SETUP],
            input=buffer.getvalue(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=120,
        )
        .stdout.decode()
        .strip()
    )


def prepare_release(root):
    parent = root / "releases"
    parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    for name in HOST_FILES:
        digest.update(name.encode() + b"\0" + (HERE / name).read_bytes() + b"\0")
    version = Path("releases", digest.hexdigest())
    if not (root / version).exists():
        with tempfile.TemporaryDirectory(dir=parent) as stage:
            tree = Path(stage) / "release"
            tree.mkdir()
            for name in HOST_FILES:
                shutil.copy2(HERE / name, tree / name)
            tree.rename(root / version)
    return version


def switch(link, target):
    with tempfile.TemporaryDirectory(dir=link.parent) as tmp:
        staged = Path(tmp) / "link"
        staged.symlink_to(target)
        os.replace(staged, link)


def write_config(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def preflight(config, root):
    if (
        config.exists()
        and json.loads(config.read_bytes()).get("installer") != "minimum-headroom-cardputer-v1"
    ):
        raise ValueError(f"Another application owns {config}")
    for name, pattern in (
        ("current", r"releases/[0-9a-f]{64}"),
        ("GEMINI.md", r"current/GEMINI\.md"),
    ):
        link = root / name
        if link.is_symlink():
            if not re.fullmatch(pattern, os.readlink(link)):
                raise ValueError(f"Unexpected target for {link}")
        elif link.exists():
            raise ValueError(f"Another application owns {link}")


def install(args, ssh, root, config):
    preflight(config, root)
    old = config.read_bytes() if config.exists() else None
    paired = json.loads(old)["peer"] if old else None
    if args.uninstall:
        if not paired:
            raise ValueError("No Cardputer is paired with this PC account.")
        send_bundle(
            ssh, {"action": "uninstall", "peer": paired, "pcAddress": json.loads(old)["pcAddress"]}
        )
        config.unlink()
        (root / "current").unlink(missing_ok=True)
        (root / "GEMINI.md").unlink(missing_ok=True)
        for release in (root / "releases").glob("*"):
            if release.is_symlink() or not re.fullmatch("[0-9a-f]{64}", release.name):
                continue
            for file in HOST_FILES:
                (release / file).unlink(missing_ok=True)
            if not any(release.iterdir()):
                release.rmdir()
        print("Cardputer voice mode removed.")
        return
    mh_root = args.mh_root.resolve()
    if not (mh_root / "scripts/run-bound-mcp-server.sh").is_file():
        raise ValueError("--mh-root must contain scripts/run-bound-mcp-server.sh")
    for url in (args.face_url, args.asr_url):
        u = urlsplit(url)
        if (
            u.scheme not in ("http", "https")
            or not u.hostname
            or u.username
            or u.password
            or u.query
            or u.fragment
        ):
            raise ValueError(
                "Expected a service HTTP(S) URL without credentials, query or fragment."
            )
    if urlsplit(args.face_url).path.strip("/"):
        raise ValueError("--face-url is the Face service origin (no path)")
    if not re.fullmatch(r"[^:\t\n]+:[^:\t\n]+\.\d+", args.target):
        raise ValueError("--target requires SESSION:WINDOW.PANE_INDEX")
    if args.pc:
        pc = destination(args.pc)
    else:
        address = subprocess.check_output(["tailscale", "ip", "-4"], text=True).strip()
        pc = destination(f"{getpass.getuser()}@{ipaddress.IPv4Address(address)}")
    options = {name: getattr(args, name) for name in ("keyboard", "microphone", "speaker")}
    options.update(action="prepare", pc=pc)
    device = json.loads(send_bundle(ssh, options))
    if paired and paired != device["peer"]:
        raise ValueError("Another handheld is paired. Uninstall it first.")
    host = {
        "installer": "minimum-headroom-cardputer-v1",
        "peer": device["peer"],
        "pcAddress": device["pcAddress"],
        "target": args.target,
        "mhRoot": str(mh_root),
        "faceUrl": args.face_url.rstrip("/"),
        "asrUrl": args.asr_url,
    }
    if args.check:
        print(json.dumps(device, indent=2))
        return
    version = prepare_release(root)
    link, guide = root / "current", root / "GEMINI.md"
    previous = link.readlink() if link.is_symlink() else None
    had_guide = guide.is_symlink()
    try:
        write_config(config, (json.dumps(host, indent=2) + "\n").encode())
        switch(link, version)
        if not had_guide:
            switch(guide, "current/GEMINI.md")
        send_bundle(ssh, {**device, "action": "install"})
    except BaseException:
        if old is None:
            config.unlink(missing_ok=True)
        else:
            write_config(config, old)
        if previous is None:
            link.unlink(missing_ok=True)
        else:
            switch(link, previous)
        if not had_guide:
            guide.unlink(missing_ok=True)
        raise
    print("Camera:", device.get("camera", "unavailable"))
    print("Installed. On the handheld, run mh doctor, then mh. Launcher: ~/.local/bin/mh")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("device", metavar="USER@CARDPUTER")
    p.add_argument(
        "--pc",
        metavar="USER@PC",
        help="handheld-to-PC SSH destination (default: current user and PC Tailscale IPv4)",
    )
    p.add_argument(
        "--mh-root",
        type=Path,
        default=HERE.parents[1],
        help="PC checkout containing the MCP launcher",
    )
    p.add_argument("--target", default="agent:operator.0")
    p.add_argument("--face-url", default="http://127.0.0.1:8765")
    p.add_argument("--asr-url", default="http://127.0.0.1:8091/v1/asr/ja")
    for name in ("keyboard", "microphone", "speaker"):
        p.add_argument("--" + name)
    p.add_argument(
        "-F", "--ssh-config", help="PC-side OpenSSH config file (default: normal OpenSSH config)"
    )
    p.add_argument(
        "-o",
        "--ssh-option",
        action="append",
        default=[],
        help="PC-to-handheld OpenSSH option, repeatable",
    )
    operation = p.add_mutually_exclusive_group()
    operation.add_argument("--uninstall", action="store_true")
    operation.add_argument(
        "--check",
        action="store_true",
        help="check hardware and both SSH directions without installing",
    )
    args = p.parse_args()
    device = destination(args.device)
    root = Path.home() / ".local/share/minimum-headroom/cardputer"
    config = (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "minimum-headroom/cardputer.json"
    )
    with tempfile.TemporaryDirectory() as tmp:
        ssh = ["ssh", "-T"]
        if args.ssh_config:
            ssh.extend(["-F", args.ssh_config])
        for option in args.ssh_option:
            ssh.extend(["-o", option])
        socket = f"{tmp}/%C"
        ssh.extend(
            [
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                "ConnectTimeout=8",
                "-o",
                "ServerAliveInterval=5",
                "-o",
                "ServerAliveCountMax=2",
                "-o",
                "ControlMaster=auto",
                "-o",
                "ControlPersist=30",
                "-o",
                f"ControlPath={socket}",
                device,
            ]
        )
        try:
            if args.check:
                install(args, ssh, root, config)
            else:
                root.mkdir(mode=0o700, parents=True, exist_ok=True)
                with (root / ".install.lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    install(args, ssh, root, config)
        finally:
            if any(Path(tmp).iterdir()):
                subprocess.run([*ssh[:-1], "-S", socket, "-O", "exit", device], capture_output=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # SSH already printed its diagnostic; its command can contain user-supplied options.
        sys.exit(
            "SSH or setup command failed."
            if isinstance(error, subprocess.CalledProcessError)
            else str(error)
        )
