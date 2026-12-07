#!/usr/bin/env python3
"""Cardputer end of the Space-to-talk connection. Audio is kept in memory."""

import base64
import fcntl
import io
import json
import os
import select
import signal
import subprocess
import sys
import time
from contextlib import closing
from fractions import Fraction

import av
from camera import take_photo
from device import HOST_DIR, SSH, keyboard, settings

RATE = 16000
MAX_BYTES = RATE * 2 * 30


def space_down(fd):
    # Read only the KEY_SPACE (57) bit from EVIOCGKEY. No keyboard event stream.
    state = bytearray(8)
    fcntl.ioctl(fd, 0x80084518, state, True)
    return bool(state[7] & 0x02)


def send(link, kind, **fields):
    line = json.dumps({"kind": kind, **fields}, separators=(",", ":")).encode()
    link.stdin.write(line + b"\n")
    link.stdin.flush()


def check_link(link, timeout):
    if select.select([link.stdout], [], [], timeout)[0]:
        raise ConnectionError("control connection ended")


def encode_opus(chunks):
    # Encode during the hold. Releasing Space only flushes the last packets.
    sink = io.BytesIO()
    samples = 0
    audible = False
    remainder = b""
    with av.open(sink, "w", format="ogg") as container:
        stream = container.add_stream("libopus", rate=RATE)
        stream.layout = "mono"
        stream.bit_rate = 24000
        stream.codec_context.options = {
            "application": "voip",
            "vbr": "off",
            "compression_level": "5",
        }
        for chunk in chunks:
            block = remainder + chunk
            even = len(block) - len(block) % 2
            remainder, block = block[even:], block[:even]
            if not block:
                continue
            audible = audible or any(block)
            frame = av.AudioFrame(format="s16", layout="mono", samples=len(block) // 2)
            frame.sample_rate = RATE
            frame.time_base = Fraction(1, RATE)
            frame.pts = samples
            samples += frame.samples
            frame.planes[0].update(block)
            for packet in stream.encode(frame):
                container.mux(packet)
        if samples < 800 or not audible:
            return None
        for packet in stream.encode(None):
            container.mux(packet)
    return sink.getvalue()


def capture_chunks(fd, link, pressed, clock, recorder, source):
    size = 0
    mic = recorder(
        [
            "parec",
            "--device=" + source,
            "--raw",
            "--format=s16le",
            "--channels=1",
            "--rate=16000",
            "--latency-msec=25",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
    )
    try:
        end = clock() + 30
        send(link, "recording")
        while pressed(fd) and clock() < end and size < MAX_BYTES:
            ready, _, _ = select.select([mic.stdout, link.stdout], [], [], 0.008)
            if link.stdout in ready:
                raise ConnectionError("control connection ended")
            if mic.stdout in ready:
                block = os.read(mic.stdout.fileno(), min(8192, MAX_BYTES - size))
                if not block:
                    raise RuntimeError("microphone stopped")
                size += len(block)
                yield block
    finally:
        mic.terminate()
        try:
            tail, _ = mic.communicate(timeout=1)
        except subprocess.TimeoutExpired:
            mic.kill()
            tail, _ = mic.communicate()
    if tail and size < MAX_BYTES:
        yield tail[: MAX_BYTES - size]


def handle_press(
    fd,
    link,
    source,
    *,
    pressed=space_down,
    clock=time.monotonic,
    check=check_link,
    recorder=subprocess.Popen,
):
    start = clock()
    while pressed(fd) and clock() - start < 0.30:
        check(link, 0.008)
    if not pressed(fd):
        send(link, "tap")
        return
    with closing(capture_chunks(fd, link, pressed, clock, recorder, source)) as chunks:
        encoded = encode_opus(chunks)
    if encoded is None:
        send(link, "silent")
    else:
        send(link, "audio", codec="opus", data=base64.b64encode(encoded).decode())
    # Ignore keyboard repeat after hitting the limit until a real release.
    while pressed(fd):
        check(link, 0.015)
    send(link, "up")


def handle_camera(keyboard_path, link):
    try:
        photo = take_photo(keyboard_path, link.stdout, lambda: send(link, "camera_ready"))
    except ConnectionError:
        raise
    except (
        OSError, ValueError, ImportError, RuntimeError, subprocess.SubprocessError, av.error.FFmpegError
    ) as error:
        print(f"Cardputer camera: {error}", file=sys.stderr)
        send(link, "camera_error")
    else:
        if photo is None:
            send(link, "camera_cancel")
        else:
            send(link, "photo", mime="image/jpeg", data=base64.b64encode(photo).decode())


def main():
    config = settings()
    keyboard_path = keyboard(config["keyboard"])
    with open(keyboard_path, "rb", buffering=0) as keys:
        space_down(keys.fileno())
        args = [
            *SSH,
            "-T",
            "-o",
            "ServerAliveInterval=5",
            "-o",
            "ServerAliveCountMax=2",
            config["pc"],
            'exec flock -n -F "/run/user/$(id -u)/mh-cardputer-ptt.lock" node '
            + HOST_DIR
            + "/receiver.mjs",
        ]
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as link:
            try:
                for line in link.stdout:
                    if line == b"camera\n":
                        handle_camera(keyboard_path, link)
                        continue
                    if line != b"press\n":
                        raise ConnectionError("unexpected command")
                    try:
                        handle_press(keys.fileno(), link, config["microphone"])
                    except (RuntimeError, OSError, av.error.FFmpegError) as error:
                        if isinstance(error, (ConnectionError, BrokenPipeError)):
                            raise
                        send(link, "error")
                        while space_down(keys.fileno()):
                            check_link(link, 0.02)
                        send(link, "up")
            finally:
                link.terminate()


if __name__ == "__main__":
    for stop_signal in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(stop_signal, lambda *_: sys.exit(0))
    main()
