"""Exercise the evdev, display and camera lifecycle without a physical handheld."""

import base64
import contextlib
import importlib.util
import io
import json
import os
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples/cardputer-voice-mode"))
import camera

HAS_PIL = importlib.util.find_spec("PIL") is not None
HAS_AV = importlib.util.find_spec("av") is not None


def event(code, value):
    return camera.INPUT_EVENT.pack(0, 0, 1, code, value)


class Camera(unittest.TestCase):
    def test_still_uses_full_sensor_and_mount_rotation(self):
        def check_camera(args, **kwargs):
            self.assertEqual(args[args.index("--mode") + 1], "1640:1232")
            self.assertEqual(args[args.index("--rotation") + 1], "180")
            self.assertEqual(args[0], "rpicam-still")
            return b"\xff\xd8\xff\xd9"

        with (
            patch.object(camera, "grabbed_keyboard", return_value=contextlib.nullcontext(None)),
            patch.object(camera, "lcd_overlay", return_value=contextlib.nullcontext((None, 640))),
            patch.object(camera, "preview", return_value="photo"),
            patch.object(camera.subprocess, "check_output", side_effect=check_camera),
        ):
            self.assertEqual(camera.take_photo(None, None, None), b"\xff\xd8\xff\xd9")

    def test_shutter_requires_a_fresh_press_and_release_after_preview(self):
        keys = set()
        space, esc = camera.KEY_SPACE, camera.KEY_ESC
        self.assertIsNone(camera.key_action(event(space, 1), keys, False))
        self.assertIsNone(camera.key_action(event(space, 2) + event(space, 0), keys, True))
        self.assertIsNone(camera.key_action(event(space, 1) + event(space, 2), keys, True))
        self.assertEqual(camera.key_action(event(space, 0), keys, True), "photo")
        self.assertEqual(camera.key_action(event(esc, 1) + event(esc, 0), set(), False), "cancel")

    def test_restore_display_and_release_grab_on_all_exits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keys, fb = root / "keys", root / "fb"
            keys.touch()
            stride = 640
            original = b"x" * stride * camera.LCD_HEIGHT
            fb.write_bytes(original)
            for action in ("cancel", "photo", RuntimeError("preview failed"),
                           ConnectionError("SSH ended"), SystemExit()):
                grabs = []

                def ioctl(fd, cmd, arg, *rest):
                    if cmd == camera.EVIOCGRAB:
                        grabs.append(arg)
                    if cmd == 0x4600:
                        struct.pack_into("=17I", arg, 0, 320, 170, 320, 170, 0, 0, 16, 0,
                                         11, 5, 0, 5, 6, 0, 0, 5, 0)

                def preview(keys, link, notice, pixels, pitch):
                    self.assertEqual(grabs, [1])
                    pixels[:] = bytes(len(original))
                    if isinstance(action, BaseException):
                        raise action
                    return action

                with (
                    patch.object(camera.fcntl, "ioctl", ioctl),
                    patch.object(camera.select, "select", return_value=([], [], [])),
                    patch.object(camera, "lcd_device", return_value=(fb, stride)),
                    patch.object(camera, "preview", preview),
                    patch.object(camera.subprocess, "check_output", side_effect=OSError("still failed")) as still,
                ):
                    if action == "cancel":
                        self.assertIsNone(camera.take_photo(keys, None, None))
                    else:
                        with self.assertRaises(type(action) if isinstance(action, BaseException) else OSError):
                            camera.take_photo(keys, None, None)
                    self.assertEqual(still.call_count, int(action == "photo"))
                self.assertEqual(grabs, [1, 0])
                self.assertEqual(fb.read_bytes(), original)

    @unittest.skipUnless(HAS_PIL, "Pillow is optional on the PC")
    def test_shrink_same_still_to_fit_wire_limit(self):
        from PIL import Image

        im = Image.effect_noise((1280, 960), 127).convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=100)
        self.assertGreater(len(buf.getvalue()), camera.MAX_JPEG)
        fitted = camera.fit_jpeg(buf.getvalue())
        self.assertLessEqual(len(fitted), camera.MAX_JPEG)
        Image.open(io.BytesIO(fitted)).verify()

    @unittest.skipUnless(HAS_AV and HAS_PIL, "live MJPEG fixture needs the handheld Python packages")
    def test_mjpeg_pipe_renders_then_cancels_and_reaps_producer(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            root = Path(tmp)
            Image.new("RGB", (224, 168), "red").save(root / "frame.jpg")
            script = root / "rpicam-vid"
            script.write_text(
                "#!/bin/sh\n"
                "case \" $* \" in *' --mode 1640:1232 '*) ;; *) exit 2;; esac\n"
                "case \" $* \" in *' --rotation 180 '*) ;; *) exit 2;; esac\n"
                "while :; do cat \"$CAMERA_FIXTURE\"; sleep 0.03; done\n"
            )
            script.chmod(0o755)
            stack.enter_context(patch.dict(os.environ, {
                "PATH": tmp + ":" + os.environ["PATH"], "CAMERA_FIXTURE": str(root / "frame.jpg"),
            }))
            kr, kw = os.pipe()
            cr, cw = os.pipe()
            for fd in (kw, cw):
                stack.callback(os.close, fd)
            keys = stack.enter_context(os.fdopen(kr, "rb", buffering=0))
            control = stack.enter_context(os.fdopen(cr, "rb", buffering=0))
            pixels = bytearray(640 * 170)
            calls = []

            def ready():
                # RGB565 little endian, centered red image with black side margins.
                calls.append(True)
                self.assertEqual(pixels[:2], bytes(2))
                self.assertGreater(int.from_bytes(pixels[32000 + 320:32000 + 322], "little") >> 11, 28)
                os.write(kw, event(camera.KEY_ESC, 1) + event(camera.KEY_ESC, 0))

            self.assertEqual(camera.preview(keys, control, ready, pixels, 640), "cancel")
            self.assertEqual(calls, [True])

    @unittest.skipUnless(HAS_AV and HAS_PIL, "wire test needs the handheld Python packages")
    def test_camera_worker_sends_jpeg_or_terminal_event_and_can_be_reused(self):
        from PIL import Image
        import ptt

        jpeg = io.BytesIO()
        Image.new("RGB", (32, 24), "green").save(jpeg, format="JPEG")
        link = SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO())
        for outcome in (OSError("camera busy"), None, jpeg.getvalue()):
            def take_photo(keyboard, control, ready):
                self.assertIs(control, link.stdout)
                if isinstance(outcome, Exception):
                    raise outcome
                ready()
                return outcome

            with patch.object(ptt, "take_photo", take_photo), contextlib.redirect_stderr(io.StringIO()):
                ptt.handle_camera("/dev/input/fixture", link)
        messages = [json.loads(line) for line in link.stdin.getvalue().splitlines()]
        self.assertEqual([msg["kind"] for msg in messages],
                         ["camera_error", "camera_ready", "camera_cancel", "camera_ready", "photo"])
        self.assertEqual(messages[-1]["mime"], "image/jpeg")
        self.assertEqual(base64.b64decode(messages[-1]["data"], validate=True), jpeg.getvalue())

    def test_probe_prefers_internal_lcd_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            sysroot, devroot = Path(tmp) / "sys", Path(tmp) / "dev"
            devroot.mkdir()
            for name in ("fb0", "fb1"):
                (sysroot / name).mkdir(parents=True)
                (sysroot / name / "name").write_text("panel-mipi-dbid")
                (sysroot / name / "stride").write_text("640")
                (devroot / name).touch()
            (devroot / "fb_lcd").symlink_to("fb1")
            self.assertEqual(camera.lcd_device(sysroot, devroot), (devroot / "fb1", 640))
            (devroot / "fb_lcd").unlink()
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                camera.lcd_device(sysroot, devroot)

    def test_missing_camera_tools_leave_voice_available(self):
        with patch.object(camera.shutil, "which", return_value=None):
            self.assertIn("unavailable", camera.camera_status())


if __name__ == "__main__":
    unittest.main()
