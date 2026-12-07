"""Display one existing PC tmux pane in the handheld's private tmux window."""

import os
import re
import select
import subprocess
import sys
import time
import tty


def tmux(*args):
    return subprocess.check_output(["tmux", *args], stderr=subprocess.DEVNULL)


def run(source):
    view = os.environ["TMUX_PANE"]
    if not re.fullmatch(r"%\d+", source) or source == view:
        raise ValueError("Expected a separate operator pane")
    tty.setraw(0)
    # Keep the virtual screen as large as the PC pane. tmux crops it around
    # the cursor when the SSH terminal is smaller, including wide characters.
    size = None
    previous = None
    next_frame = 0
    while True:
        if time.monotonic() >= next_frame:
            frame = tmux(
                "capture-pane", "-ep", "-t", source, ";",
                "display-message", "-p", "-t", source,
                "#{pane_width} #{pane_height} #{cursor_x} #{cursor_y} #{cursor_flag} "
                "#{keypad_cursor_flag} #{pane_dead}",
            )
            contents, _, metadata = frame.rstrip(b"\n").rpartition(b"\n")
            width, height, x, y, visible, arrows, dead = map(int, metadata.split())
            if dead:
                return
            if (width, height) != size:
                tmux("resize-window", "-t", view, "-x", str(width), "-y", str(height))
                size = width, height
            if frame != previous:
                screen = bytearray(b"\x1b[?25l\x1b[?7l\x1b[0m\x1b[H\x1b[2K")
                screen.extend(contents.replace(b"\n", b"\r\n\x1b[2K"))
                screen.extend(f"\x1b[{y+1};{x+1}H".encode())
                screen.extend(b"\x1b[?1h" if arrows else b"\x1b[?1l")
                if visible:
                    screen.extend(b"\x1b[?25h")
                sys.stdout.buffer.write(screen)
                sys.stdout.buffer.flush()
                previous = frame
            next_frame = time.monotonic() + 0.12
        if select.select([0], [], [], max(0, next_frame - time.monotonic()))[0]:
            data = os.read(0, 4096)
            if not data:
                return
            tmux("send-keys", "-H", "-t", source, *(f"{byte:02x}" for byte in data))


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except subprocess.CalledProcessError:
        sys.exit("Operator pane disconnected.")
