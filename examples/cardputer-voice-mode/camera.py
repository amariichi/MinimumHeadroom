"""Temporary camera preview on the Cardputer Zero's internal RGB565 LCD."""

import fcntl
import io
import mmap
import os
import re
import select
import shutil
import struct
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

MAX_JPEG = 960_000
EVIOCGRAB = 0x40044590
INPUT_EVENT = struct.Struct("@llHHi")
KEY_ESC, KEY_SPACE = 1, 57
LCD_WIDTH, LCD_HEIGHT = 320, 170
PREVIEW_WIDTH, PREVIEW_HEIGHT = 224, 168  # 4:3 like the still, centered on the LCD.
# On the Zero's IMX219, 640x480 reads a center crop. 1640x1232 bins the
# full sensor. Use the same field of view and mounting rotation for both shots.
CAMERA_VIEW = ("--mode", "1640:1232", "--rotation", "180")


def lcd_device(sysroot=Path("/sys/class/graphics"), devroot=Path("/dev")):
    alias = devroot / "fb_lcd"
    if alias.exists():
        path = alias.resolve()
        node = sysroot / path.name
    else:
        displays = []
        for candidate in sorted(sysroot.glob("fb[0-9]*")):
            driver = (candidate / "name").read_text().strip().lower()
            if "panel-mipi-dbi" in driver or "st7789" in driver:
                displays.append(candidate)
        if len(displays) != 1:
            raise ValueError("Internal LCD framebuffer (/dev/fb_lcd) unavailable or ambiguous")
        node = displays[0]
        path = devroot / node.name
    return path, int((node / "stride").read_text())


def lcd_geometry(fd, stride):
    info = bytearray(160)  # Linux fb_var_screeninfo contains fixed-width 32-bit fields.
    fcntl.ioctl(fd, 0x4600, info, True)  # FBIOGET_VSCREENINFO
    w, h, _, _, xoff, yoff, bpp, grayscale, *rgb = struct.unpack_from("=17I", info)
    if (
        (w, h, xoff, yoff, bpp, grayscale) != (LCD_WIDTH, LCD_HEIGHT, 0, 0, 16, 0)
        or rgb != [11, 5, 0, 5, 6, 0, 0, 5, 0]
        or not w * 2 <= stride <= w * 4
    ):
        raise ValueError("Expected 320x170 RGB565 internal LCD")


def camera_status():
    """Probe the optional hardware without taking a picture or drawing on the LCD."""
    try:
        from PIL import Image
        import av

        av.Codec("mjpeg", "r")
        Image.init()
        if "JPEG" not in Image.SAVE:
            raise ValueError("Pillow JPEG encoder unavailable")
        for command in ("rpicam-still", "rpicam-vid"):
            if not shutil.which(command):
                raise ValueError(f"Missing {command} (rpicam-apps)")
        path, stride = lcd_device()
        with path.open("r+b", buffering=0) as lcd:
            lcd_geometry(lcd.fileno(), stride)
        listing = subprocess.check_output(
            ["rpicam-still", "--list-cameras"], stderr=subprocess.STDOUT, text=True, timeout=6
        )
        sensor = re.search(r"^\s*\d+\s*:\s*(\S+)", listing, re.MULTILINE)
        if not sensor:
            raise ValueError("No camera listed by rpicam-still --list-cameras")
        return f"{sensor[1]} / {path} (320x170 RGB565)"
    except (ImportError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        return f"unavailable ({error})"


@contextmanager
def grabbed_keyboard(path):
    with open(path, "rb", buffering=0) as keys:
        # In particular, let Alt+c release its modifiers in the foreground terminal.
        deadline = time.monotonic() + 2
        while True:
            held = bytearray(96)
            fcntl.ioctl(keys, 0x80604518, held, True)  # EVIOCGKEY(96)
            if not any(held):
                break
            if time.monotonic() >= deadline:
                raise ValueError("Release the keyboard before opening the camera")
            time.sleep(0.015)
        fcntl.ioctl(keys, EVIOCGRAB, 1)
        try:
            # Discard the shortcut's events queued before the grab.
            while select.select([keys], [], [], 0)[0]:
                if not os.read(keys.fileno(), INPUT_EVENT.size * 64):
                    raise OSError("Keyboard disconnected")
            yield keys
        finally:
            fcntl.ioctl(keys, EVIOCGRAB, 0)


@contextmanager
def lcd_overlay():
    path, stride = lcd_device()
    with path.open("r+b", buffering=0) as lcd:
        lcd_geometry(lcd.fileno(), stride)
        with mmap.mmap(lcd.fileno(), stride * LCD_HEIGHT) as pixels:
            original = pixels[:]
            try:
                yield pixels, stride
            finally:
                pixels[:] = original


def draw_frame(frame, pixels, stride):
    plane = frame.reformat(width=PREVIEW_WIDTH, height=PREVIEW_HEIGHT, format="rgb565le").planes[0]
    data = memoryview(plane)
    width = PREVIEW_WIDTH * 2
    offset = (LCD_HEIGHT - PREVIEW_HEIGHT) // 2 * stride + LCD_WIDTH - PREVIEW_WIDTH
    for row in range(PREVIEW_HEIGHT):
        start = row * plane.line_size
        pixels[offset:offset + width] = data[start:start + width]
        offset += stride


def key_action(events, pressed, ready):
    # Act on release so tmux receives neither half of Space or Esc.
    for _, _, kind, code, value in INPUT_EVENT.iter_unpack(events):
        if kind != 1 or code not in (KEY_ESC, KEY_SPACE):
            continue
        if value == 1 and (ready or code == KEY_ESC):
            pressed.add(code)
        elif value == 0 and code in pressed:
            return "cancel" if code == KEY_ESC else "photo"
    return None


def preview_canvas(stride):
    from PIL import Image, ImageDraw

    # Put the controls in the side margins, outside the 4:3 viewfinder.
    labels = Image.new("1", (stride // 2, LCD_HEIGHT))
    draw = ImageDraw.Draw(labels)
    draw.multiline_text((2, 68), "Space\nShoot", fill=1)
    draw.multiline_text((LCD_WIDTH - 44, 68), "Esc\nCancel", fill=1)
    # Black and white RGB565 pixels consist of two identical bytes.
    doubled = labels.convert("L").resize((stride, LCD_HEIGHT), Image.Resampling.NEAREST)
    return bytearray(doubled.tobytes())


def preview(keys, control, ready_notice, pixels, stride):
    import av

    canvas = preview_canvas(stride)
    decoder = av.CodecContext.create("mjpeg", "r")
    args = [
        "rpicam-vid", *CAMERA_VIEW, "--nopreview", "--timeout", "0", "--width", str(PREVIEW_WIDTH),
        "--height", str(PREVIEW_HEIGHT), "--framerate", "8", "--codec", "mjpeg",
        "--flush", "--output", "-",
    ]
    frames = 0
    started = time.monotonic()
    cpu = sum(os.times()[:4])
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as video:
        try:
            pressed = set()
            ready = False
            deadline = started + 90
            last_frame = started
            while time.monotonic() < deadline:
                inputs = select.select([control, keys, video.stdout], [], [], 0.25)[0]
                if control in inputs:
                    raise ConnectionError("camera control connection ended")
                if keys in inputs:
                    events = os.read(keys.fileno(), INPUT_EVENT.size * 64)
                    if not events:
                        raise OSError("Keyboard disconnected")
                    action = key_action(events, pressed, ready)
                    if action:
                        return action
                if video.stdout in inputs:
                    block = os.read(video.stdout.fileno(), 65536)
                    if not block:
                        raise RuntimeError("Camera preview stopped")
                    for packet in decoder.parse(block):
                        for frame in decoder.decode(packet):
                            draw_frame(frame, canvas, stride)
                            pixels[:] = canvas
                            frames += 1
                            last_frame = time.monotonic()
                            if not ready:
                                ready = True
                                ready_notice()
                if time.monotonic() - last_frame > 8:
                    raise RuntimeError("Camera preview timed out")
            return "cancel"
        finally:
            video.terminate()
            # Close the pipe before waiting for a producer blocked on a full pipe.
            video.stdout.close()
            try:
                video.wait(timeout=1)
            except subprocess.TimeoutExpired:
                video.kill()
                video.wait()
            if frames:
                elapsed = time.monotonic() - started
                used = sum(os.times()[:4]) - cpu
                print(f"Cardputer preview: {frames / elapsed:.1f} fps, {100 * used / elapsed:.1f}% CPU "
                      f"including camera process over {elapsed:.1f}s", file=sys.stderr)


def fit_jpeg(data):
    if not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
        raise ValueError("Invalid still image")
    if len(data) <= MAX_JPEG:
        return data
    from PIL import Image

    with Image.open(io.BytesIO(data)) as image:
        for width, quality in ((1280, 65), (960, 60), (640, 55)):
            image.thumbnail((width, width * 3 // 4))
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=quality)
            if output.tell() <= MAX_JPEG:
                return output.getvalue()
    raise ValueError("Photo exceeds SSH record limit")


def take_photo(keyboard_path, control, ready_notice):
    with grabbed_keyboard(keyboard_path) as keys, lcd_overlay() as (pixels, stride):
        if preview(keys, control, ready_notice, pixels, stride) == "cancel":
            return None
        data = subprocess.check_output(
            ["rpicam-still", *CAMERA_VIEW, "--nopreview", "--timeout", "450", "--width", "1280",
             "--height", "960", "--quality", "80", "--encoding", "jpg", "--output", "-"],
            stdin=subprocess.DEVNULL, timeout=8,
        )
        return fit_jpeg(data)
