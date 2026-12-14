import fcntl
import json
import os
import pty
import select
import shlex
import shutil
import struct
import subprocess as sp
import tempfile
import termios
import time
from pathlib import Path

base = Path(__file__).resolve().parents[2] / "examples/cardputer-voice-mode"
with tempfile.TemporaryDirectory(prefix="mh-cp-test-") as test:
    root = Path(test)
    path = root / "examples" / "cardputer-voice-mode"
    path.mkdir(parents=True)
    for name in ["attach.sh", "pane-view.py", "space.tmux", "host-config.mjs"]:
        shutil.copy(base / name, path / name)
    (path / "launch-agent.sh").write_text("#!/bin/sh\nexec cat\n")
    (path / "launch-agent.sh").chmod(0o755)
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
    view = "mh-cardputer-view:operator"
    children = []

    def resize_terminal(fd, rows, cols):
        # termios.tcsetwinsize was added in Python 3.11.
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def client(args, rows, cols):
        pid, terminal = pty.fork()
        if pid == 0:
            resize_terminal(0, rows, cols)
            os.execve(str(args[0]), [str(a) for a in args], env)
        children.append((pid, terminal))
        return terminal

    def output(terminal):
        data = bytearray()
        while select.select([terminal], [], [], 0)[0]:
            data.extend(os.read(terminal, 65536))
        return data

    try:
        before = tm("list-keys", "-T", "root").stdout
        pc = client([root / "tmux", "attach", "-t", "=design:"], 26, 110)
        wait(lambda: tm("display", "-pt", "design:voice", "#{window_width}").stdout.strip() == "110")
        layout = tm("display", "-pt", "design:voice", "#{window_layout} #{pane_id}").stdout
        tm("send-keys", "-t", "design:voice.0", "HISTORY_ORIGIN", "Enter", *["Enter"] * 35)
        tm("send-keys", "-t", other, "BACKEND_LOG_PC", "Enter")
        tm("send-keys", "-t", "design:voice.0", "OPERATOR_PROMPT", "Enter")
        desktop = bytearray()
        def pc_has_both():
            desktop.extend(output(pc))
            return b"BACKEND_LOG_PC" in desktop and b"OPERATOR_PROMPT" in desktop
        wait(pc_has_both)

        tty = client([path / "attach.sh"], 20, 80)
        handheld = bytearray()
        def displayed(text):
            handheld.extend(output(tty))
            return text in handheld
        wait(lambda: displayed(b"OPERATOR_PROMPT"))
        assert b"BACKEND_LOG_PC" not in handheld
        assert len(tm("list-panes", "-t", view).stdout.splitlines()) == 1
        assert tm("display", "-pt", "design:voice", "#{window_layout} #{pane_id}").stdout == layout
        assert tm("display", "-pt", "design:voice", "#{pane_id}").stdout.strip() == other
        assert tm("show-options", "-vt", view, "key-table").stdout.strip() == "mh-cardputer"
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
        ).stdout.splitlines()
        pid, _, epoch, _, source = next(line.split() for line in clients if "mh-cardputer-view" in line)
        assert epoch.isdecimal(), clients
        focus_check = """
import { locateClient } from './examples/cardputer-voice-mode/host-config.mjs';
const [pid, epoch, source, state] = process.argv.slice(1);
const find = (p, e, s) => locateClient(p, pid, s, e);
const target = find('127.0.0.7', epoch, source);
if (Boolean(target) !== (state === 'focused') || target?.view === source ||
    find('127.0.0.7', epoch + '0', source) || find('127.0.0.7', epoch, '%999') ||
    find('127.0.0.8', epoch, source)) throw Error('Invalid handheld paste target');
"""
        def check_focus(state):
            sp.run(["node", "--input-type=module", "-e", focus_check, pid, epoch, source, state],
                   env=env, check=True)
        check_focus("focused")
        os.write(tty, b"\x02[")
        wait(lambda: tm("display", "-pt", view, "#{pane_in_mode}").stdout.strip() == "1")
        tm("send-keys", "-Xt", view, "history-top")
        wait(lambda: displayed(b"HISTORY_ORIGIN"))
        assert "HISTORY_ORIGIN" in tm("display", "-pt", view, "#{copy_cursor_line}").stdout
        assert tm("display", "-pt", "design:voice.0", "#{pane_in_mode}").stdout.strip() == "0"
        check_focus("elsewhere")
        tm("send-keys", "-X", "-t", view, "cancel")
        check_focus("focused")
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
        # Stock CLI F2 and Meta-capable terminals should each issue one camera request.
        for count, shortcut in enumerate((b"\x1bOQ", b"\x1bc"), start=1):
            os.write(tty, shortcut)
            wait(lambda: marker.read_text().splitlines().count(f"camera {pid} %0") == count)
        os.write(tty, b"c\r")
        wait(lambda: "c" in tm("capture-pane", "-p", "-t", "design:voice.0").stdout.splitlines())
        os.write(tty, "にほんご".encode() + b"\r")
        wait(lambda: "にほんご" in tm("capture-pane", "-p", "-t", view).stdout)
        resize_terminal(tty, 12, 32)
        assert tm("display", "-pt", "design:voice", "#{window_layout} #{pane_id}").stdout == layout
        tm("send-keys", "-t", other, "BACKEND_UPDATE", "Enter")
        tm("send-keys", "-t", "design:voice.0", "LIVE_UPDATE", "Enter")
        wait(lambda: displayed(b"LIVE_UPDATE"))
        assert b"BACKEND_UPDATE" not in handheld
        # Resize the PC window; the private mirror follows the source pane dimensions.
        resize_terminal(pc, 30, 134)
        size = "#{pane_width}x#{pane_height}"
        wait(lambda: tm("display", "-pt", "design:voice", "#{window_width}").stdout.strip() == "134")
        wait(lambda: tm("display", "-pt", view, size).stdout == tm("display", "-pt", "design:voice.0", size).stdout)
        assert len(tm("list-panes", "-t", "design:voice").stdout.splitlines()) == 2
        # An explicitly opened handheld split must not accept voice for the operator.
        spare = tm("split-window", "-d", "-t", view, "-P", "-F", "#{pane_id}", "cat").stdout.strip()
        tm("bind-key", "-T", "prefix", "o", "select-pane", "-t", spare)
        os.write(tty, b"\x02o")
        os.write(tty, b"other-pane\r")
        wait(lambda: "other-pane" in tm("capture-pane", "-p", "-t", spare).stdout)
        assert (
            tm("show-options", "-qv", "-t", "=mh-cardputer-view:", "@mh_cardputer_epoch").stdout.strip()
            != epoch
        )
        check_focus("elsewhere")
        # Detach with the usual prefix while the private key table is active.
        os.write(tty, b"\x02d")
        wait(lambda: tm("has-session", "-t", "=mh-cardputer-view:", check=False).returncode != 0)
        assert tm("has-session", "-t", "=design").returncode == 0
        assert tm("list-keys", "-T", "root").stdout == before
        again = client([path / "attach.sh"], 20, 80)
        reopened = bytearray()
        def reattached():
            reopened.extend(output(again))
            return b"LIVE_UPDATE" in reopened
        wait(reattached)
        tm("kill-pane", "-t", "design:voice.0")
        wait(lambda: tm("has-session", "-t", "=mh-cardputer-view:", check=False).returncode != 0)
        assert "BACKEND_UPDATE" in tm("capture-pane", "-pt", other).stdout
        for agent in ("codex", "claude", "agy"):
            session = f"mh-cardputer-{agent}"
            for visit in range(2):
                dedicated = client([path / "attach.sh", agent], 20, 80)
                wait(lambda: session in tm("list-clients", "-F", "#{session_name}").stdout)
                original = tm("display", "-pt", session, "#{pane_id}").stdout.strip()
                assert tm("show", "-qv", "-t", session, "@mh_cardputer_pane").stdout.strip() == original
                message = f"{agent}-{visit}"
                os.write(dedicated, message.encode() + b"\r")
                wait(lambda: message in tm("capture-pane", "-pt", original).stdout)
                os.write(dedicated, b"\x02d")
                wait(lambda: session not in tm("list-clients", "-F", "#{session_name}").stdout)
        print("Passed: handheld operator view, PC monitor, voice keys, source exit and dedicated reconnects.")
    finally:
        tm("kill-server", check=False)  # Only the disposable -S socket above.
        for pid, terminal in children:
            os.close(terminal)
            os.waitpid(pid, 0)
