import json
import os
import pty
import select
import shlex
import shutil
import subprocess as sp
import tempfile
import time
from pathlib import Path

base = Path(__file__).resolve().parents[2] / "examples/cardputer-voice-mode"
with tempfile.TemporaryDirectory(prefix="mh-cp-test-") as test:
    root = Path(test)
    path = root / "examples" / "cardputer-voice-mode"
    path.mkdir(parents=True)
    for name in ["attach.sh", "space.tmux", "host-config.mjs"]:
        shutil.copy(base / name, path / name)
    (root / "minimum-headroom").mkdir()
    (root / "minimum-headroom/cardputer.json").write_text(
        json.dumps({"target": "design:voice.0", "peer": "127.0.0.7"})
    )
    # Use a disjoint tmux server and real ncurses clients.
    sock = root / "tmux.sock"
    (root / "tmux").write_text(
        "#!/bin/sh\nexec "
        + shlex.quote(shutil.which("tmux"))
        + " -S "
        + shlex.quote(str(sock))
        + ' "$@"\n'
    )
    (root / "tmux").chmod(0o755)
    env = dict(
        os.environ,
        XDG_CONFIG_HOME=str(root),
        PATH=str(root) + ":" + os.environ["PATH"],
        TERM="xterm-256color",
        SSH_CONNECTION="127.0.0.7 22 127.0.0.1 22",
    )
    env.pop("TMUX", None)

    def tm(*args, check=True):
        return sp.run(
            [str(root / "tmux"), *args], env=env, capture_output=True, text=True, check=check
        )

    def wait(fn):
        end = time.monotonic() + 4
        while time.monotonic() < end:
            if fn():
                return
            time.sleep(0.05)
        raise AssertionError("timeout")

    # A foreground process with the same executable name and tty shape as the Codex CLI.
    sp.run(
        ["cc", "-x", "c", "-", "-o", str(root / "codex")],
        input="#include <stdio.h>\nint main(){int c;while((c=getchar())!=EOF){putchar(c);fflush(stdout);}return 0;}",
        text=True,
        check=True,
    )
    marker = root / "press"
    decision = root / "decision"
    (root / "socat").write_text(
        "#!/bin/sh\ncat >> " + str(marker) + "\ncat " + str(decision) + "\n"
    )
    (root / "socat").chmod(0o755)
    decision.write_text("space\n")
    tm("-f", "/dev/null", "new-session", "-d", "-s", "design", "-n", "voice", str(root / "codex"))
    other = tm(
        "split-window", "-h", "-t", "design:voice.0", "-P", "-F", "#{pane_id}", "cat"
    ).stdout.strip()
    tty = None
    pid = None
    try:
        before = tm("list-keys", "-T", "root").stdout
        pid, tty = pty.fork()
        if pid == 0:
            os.execve(str(path / "attach.sh"), [str(path / "attach.sh")], env)
        try:
            wait(lambda: "mh-cardputer" in tm("list-clients", "-F", "#{session_name}").stdout)
        except Exception:
            if select.select([tty], [], [], 0)[0]:
                print("client:", os.read(tty, 4096))
            raise
        assert tm("display", "-pt", "design:voice", "#{pane_id}").stdout.strip() == other
        assert (
            tm("display", "-pt", "mh-cardputer:voice.0", "#{pane_id}").stdout
            == tm("display", "-pt", "design:voice.0", "#{pane_id}").stdout
        )
        assert (
            tm("show-options", "-vt", "=mh-cardputer:", "key-table").stdout.strip()
            == "mh-cardputer"
        )
        assert tm("show-options", "-gqv", "key-table").stdout.strip() == "root"
        assert tm("list-keys", "-T", "root").stdout == before
        assert "mh-cardputer-ptt.sock" in tm("list-keys", "-T", "mh-cardputer", "Space").stdout
        os.write(tty, b"x y\r")
        wait(lambda: "x y" in tm("capture-pane", "-p", "-t", "design:voice.0").stdout)
        assert marker.read_text().strip().endswith("%0")
        clients = tm(
            "list-clients",
            "-F",
            "#{client_pid} #{client_name} #{@mh_cardputer_epoch} #{session_name} #{@mh_cardputer_pane}",
        ).stdout.strip()
        epoch = clients.split()[2]
        assert epoch.isdecimal(), clients
        js = """import { createTmuxController } from './examples/cardputer-voice-mode/tmux-draft.mjs';
const c=createTmuxController({pane:'%0'}); const s=await c.readVoiceInputState(new Map());
if (!s.voiceProcess) throw Error('foreground missing');
const b=await c.prepareVoiceText('guarded-text',s); await b.paste(); await b.dispose().catch(()=>{});"""
        sp.run(["node", "--input-type=module", "-e", js], env=env, check=True)
        wait(lambda: "guarded-text" in tm("capture-pane", "-p", "-t", "design:voice.0").stdout)
        decision.write_text("hold\n")
        os.write(tty, b"a b\r")
        wait(lambda: "ab" in tm("capture-pane", "-p", "-t", "design:voice.0").stdout)
        assert len(marker.read_text().splitlines()) == 2
        tm("bind-key", "-T", "prefix", "o", "select-pane", "-t", "mh-cardputer:voice.1")
        os.write(tty, b"\x02o")
        os.write(tty, b"other-pane\r")
        wait(lambda: "other-pane" in tm("capture-pane", "-p", "-t", "design:voice.1").stdout)
        assert (
            tm("show-options", "-qv", "-t", "=mh-cardputer:", "@mh_cardputer_epoch").stdout.strip()
            != epoch
        )
        # Detach with the usual prefix while the private key table is active.
        os.write(tty, b"\x02d")
        wait(lambda: tm("has-session", "-t", "=mh-cardputer", check=False).returncode != 0)
        assert tm("has-session", "-t", "=design").returncode == 0
        assert tm("list-keys", "-T", "root").stdout == before
        print(
            "Passed: shared pane, private Space, ordinary typing, prefix+d detach, source session and root keys preserved."
        )
    finally:
        tm("kill-server", check=False)  # Only the disposable -S socket above.
        if tty:
            os.close(tty)
        if pid:
            os.waitpid(pid, 0)
