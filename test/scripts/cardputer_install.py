"""Exercise both halves of a Cardputer install without a login or audio device."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[2] / "examples/cardputer-voice-mode"
sys.path.insert(0, str(SRC))
import device
import install


def load_setup():
    spec = importlib.util.spec_from_file_location("cardputer_setup", SRC / "setup-device.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Pairing(unittest.TestCase):
    def test_discovery(self):
        items = [
            {"name": "hdmi"},
            {"name": "codec", "properties": {"alsa.card_name": "ES8389-Audio"}},
            {"name": "codec.monitor", "properties": {"alsa.card_name": "ES8389-Audio"}},
        ]
        self.assertEqual(device.select_audio(items, None, "speaker"), "codec")
        self.assertEqual(device.select_audio(items, "hdmi", "speaker"), "hdmi")
        with self.assertRaises(ValueError):
            device.select_audio(items, "codec.monitor", "microphone")
        with self.assertRaises(ValueError):
            device.select_audio([{"name": "a"}, {"name": "b"}], None, "speaker")
        with tempfile.TemporaryDirectory() as temp:
            sysroot, devroot = Path(temp) / "sys", Path(temp) / "dev"
            event = devroot / "event17"
            (sysroot / "event17/device").mkdir(parents=True)
            (sysroot / "event17/device/name").write_text("tca8418c\n")
            (devroot / "by-path").mkdir(parents=True)
            event.touch()
            (devroot / "by-path/board-keyboard").symlink_to(event)
            self.assertEqual(
                device.keyboard(None, sysroot, devroot), str(devroot / "by-path/board-keyboard")
            )
            with self.assertRaises(ValueError):
                device.keyboard("/dev/null", sysroot, devroot)

    def test_codex_launcher_uses_installed_guide_and_scoped_mcp(self):
        with tempfile.TemporaryDirectory(prefix="cardputer home ") as temp:
            home = Path(temp)
            root = home / ".local/share/minimum-headroom/cardputer"
            release = root / install.prepare_release(root)
            (root / "current").symlink_to(release.relative_to(root))
            config = home / ".config/minimum-headroom/cardputer.json"
            config.parent.mkdir(parents=True)
            checkout = home / "example checkout"
            config.write_text(json.dumps({
                "mhRoot": str(checkout), "faceUrl": "https://localhost:9443",
            }))
            binary = home / ".local/bin/codex"
            binary.parent.mkdir(parents=True)
            binary.write_text(
                '#!/bin/bash\nset -eu\n'
                'printf "%s\\n" "$PWD" "$MH_FACE_AGENT_ID" "$MH_FACE_SESSION_ID" "$@"\n'
                'grep -q "cardputer-codex" AGENTS.md\n'
            )
            binary.chmod(0o755)
            env = dict(os.environ, HOME=temp, XDG_CONFIG_HOME=str(home / ".config"))
            result = subprocess.run(
                [release / "launch-agent.sh", "codex"],
                env=env, capture_output=True, text=True, check=True, timeout=10,
            )
            lines = result.stdout.splitlines()
            self.assertEqual(lines[:3], [str(release), "__operator__", "cardputer-codex"])
            self.assertEqual(lines[3::2], ["-c"] * 3)
            self.assertEqual(
                lines[4],
                "mcp_servers.minimum_headroom.command="
                + json.dumps(str(checkout / "scripts/run-bound-mcp-server.sh")),
            )
            self.assertIn('FACE_WS_URL = "wss://localhost:9443/ws"', lines[8])
            self.assertIn('MH_FACE_SESSION_ID = "cardputer-codex"', lines[8])

    def test_pair_retry_rollback_and_remove(self):
        setup = load_setup()
        with (
            tempfile.TemporaryDirectory(prefix="two users ") as temp,
            contextlib.ExitStack() as stack,
        ):
            pc, handheld = Path(temp) / "pc account", Path(temp) / "device account"
            stage, root, config = Path(temp) / "transfer", pc / "lib", pc / "config/cardputer.json"
            root.mkdir(parents=True)
            stage.mkdir()
            base, units, launcher = handheld / "lib", handheld / "units", handheld / "bin/mh"
            stack.enter_context(patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(stage)}))
            for key, value in {"BASE": base, "UNITS": units, "LAUNCHER": launcher}.items():
                stack.enter_context(patch.object(setup, key, value))
            info = {
                "pc": "operator@travel-pc",
                "peer": "100.64.1.2",
                "pcAddress": "100.64.1.4",
                "keyboard": "/fixture/event5",
                "microphone": "board-in",
                "speaker": "board-out",
            }
            stack.enter_context(patch.object(setup, "inspect", return_value=info))
            stack.enter_context(patch.object(setup, "output", return_value=info["peer"]))
            fail = False

            def execute(cmd, **kwargs):
                if cmd[0] == "systemctl":
                    if fail and cmd[-1] == "daemon-reload" and kwargs.get("check"):
                        raise subprocess.CalledProcessError(1, cmd)
                    return subprocess.CompletedProcess(cmd, 3 if "is-active" in cmd else 0)
                self.assertEqual(cmd, ["test-ssh", install.REMOTE_SETUP])
                with tarfile.open(fileobj=io.BytesIO(kwargs["input"])) as tar:
                    self.assertEqual(
                        set(tar.getnames()), set((*install.DEVICE_FILES, "request.json"))
                    )
                    for name in tar.getnames():
                        (stage / name).write_bytes(tar.extractfile(name).read())
                previous = Path.cwd()
                try:
                    os.chdir(stage)
                    data = io.StringIO()
                    with contextlib.redirect_stdout(data):
                        setup.main()
                    return subprocess.CompletedProcess(cmd, 0, stdout=data.getvalue().encode())
                finally:
                    os.chdir(previous)

            stack.enter_context(patch.object(subprocess, "run", side_effect=execute))
            checkout = pc / "project checkout"
            (checkout / "scripts").mkdir(parents=True)
            (checkout / "scripts/run-bound-mcp-server.sh").touch()
            args = SimpleNamespace(
                mh_root=checkout,
                pc=info["pc"],
                target="travel:agent.2",
                microphone=None,
                speaker=None,
                keyboard=None,
                uninstall=False,
                check=True,
                face_url="http://localhost:8888",
                asr_url="http://localhost:9999/v1/asr/ja",
            )

            def apply():
                with contextlib.redirect_stdout(io.StringIO()):
                    install.install(args, ["test-ssh"], root, config)

            apply()
            self.assertFalse(launcher.exists() or config.exists() or (root / "current").exists())
            args.check = False
            apply()
            apply()
            self.assertTrue(os.access(launcher, os.X_OK))
            self.assertEqual(
                set(p.name for p in (root / "current").iterdir()), set(install.HOST_FILES)
            )
            saved = json.loads(config.read_bytes())
            self.assertEqual(saved["target"], args.target)
            self.assertEqual(saved["mhRoot"], str(checkout))
            self.assertEqual(saved["faceUrl"], args.face_url)
            self.assertEqual(saved["asrUrl"], args.asr_url)
            self.assertEqual(saved["peer"], info["peer"])
            self.assertEqual(json.loads((base / "device.json").read_text()), info)
            old = config.read_bytes()
            fail = True
            args.target = "travel:other.0"
            with self.assertRaises(subprocess.CalledProcessError):
                apply()
            self.assertEqual(config.read_bytes(), old)
            fail = False
            args.uninstall = True
            launcher.write_text("another program")
            with self.assertRaises(ValueError):
                apply()
            self.assertTrue(config.exists())
            launcher.write_bytes((SRC / "mh").read_bytes())
            (base / "user-notes").touch()
            apply()
            self.assertTrue((base / "user-notes").exists())
            self.assertFalse(launcher.exists() or config.exists() or (root / "current").exists())


if __name__ == "__main__":
    unittest.main()
