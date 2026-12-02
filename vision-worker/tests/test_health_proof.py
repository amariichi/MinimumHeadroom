from __future__ import annotations

import contextlib
import hashlib
import hmac
import importlib.util
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading
import time
import types
from urllib.parse import parse_qs, urlparse
import urllib.error
import urllib.request

import pytest

from vision_worker.capture import NetworkCaptureSource
from vision_worker.device_discovery import DeviceRecord, DeviceResolutionError, resolve_device, resolve_url_value, save_registry
from vision_worker.health_proof import (
    DeviceProofError, authenticated_device_url, device_opener, health_proof_message, prove_device_health,
)

TOKEN = "proof-test-key"
DEVICE_ID = "atom-headroom-m12"


class Device:
    def __init__(self, ip="127.0.0.1"):
        self.ip = ip
        self.mode = "valid"
        self.requests = []
        self.redirect = None
        self.relay = None

    def health(self, nonce):
        ip = "127.0.0.2" if self.mode == "address" else self.ip
        identity = "other-device" if self.mode == "identity" else DEVICE_ID
        if self.mode == "stale":
            nonce = "0" * 64
        key = "wrong-key" if self.mode == "key" else TOKEN
        signature = hmac.new(key.encode(), health_proof_message(nonce, identity, ip), hashlib.sha256).hexdigest()
        proof = {"version": 1, "nonce": nonce, "device_id": identity, "ip": ip, "hmac_sha256": signature}
        if self.mode == "version":
            proof["version"] = True
        if self.mode == "malformed":
            proof["hmac_sha256"] = "f" * 65
        result = {"ok": True, "service": "atoms3r-headroom", "device_id": identity, "ip": ip}
        if self.mode != "missing":
            result["health_proof"] = proof
        return result


@contextlib.contextmanager
def device_server(device):
    class Handler(BaseHTTPRequestHandler):
        def handle_request(self):
            device.requests.append((self.command, self.path, dict(self.headers)))
            if self.command == "POST":
                self.rfile.read(int(self.headers.get("content-length", "0")))
            if device.redirect and (device.mode == "health-redirect" or self.path != "/health" and not self.path.startswith("/health?")):
                self.send_response(307)
                self.send_header("Location", device.redirect)
                self.end_headers()
                return
            if device.relay:
                with device_opener().open(device.relay + self.path, timeout=2) as response:
                    raw = response.read()
            elif self.path.startswith("/health"):
                nonce = parse_qs(urlparse(self.path).query).get("proof_nonce", ["0" * 64])[0]
                raw = json.dumps(device.health(nonce)).encode()
            else:
                raw = b"frame-or-audio-accepted"
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        do_GET = handle_request
        do_POST = handle_request

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((device.ip, 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{device.ip}:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def assert_no_secret(device):
    assert device.requests
    for method, path, headers in device.requests:
        assert method == "GET"
        assert "X-Headroom-Auth" not in headers
        assert "Authorization" not in headers
        assert TOKEN not in path


def test_shared_hmac_wire_vector():
    assert hmac.new(TOKEN.encode(), health_proof_message("0123456789abcdef" * 4, DEVICE_ID, "192.0.2.55"),
                    hashlib.sha256).hexdigest() == "cfbcb408c80e747e8bbb8ee7f38522c079dbbfa8faede87a3a2ab4ddb81be257"
    for identity in ["", "line\nbreak", "x" * 129, "日本語"]:
        with pytest.raises(ValueError):
            health_proof_message("0" * 64, identity, "192.0.2.55")


@pytest.mark.parametrize("mode", ["missing", "key", "identity", "address", "stale", "version", "malformed"])
def test_capture_never_sends_secret_to_unverified_candidate(mode):
    device = Device()
    device.mode = mode
    with device_server(device) as base:
        source = NetworkCaptureSource(base + "/snapshot", auth_token=TOKEN)
        with pytest.raises(DeviceProofError):
            source.capture()
    assert_no_secret(device)


def test_legitimate_capture_pins_dns_and_reproves_after_success():
    device = Device()
    with device_server(device) as base:
        source = NetworkCaptureSource(base.replace("127.0.0.1", "localhost") + "/snapshot", auth_token=TOKEN)
        assert source.capture() == b"frame-or-audio-accepted"
        assert device.requests[-1][2]["X-Headroom-Auth"] == TOKEN
        assert device.requests[-1][2]["Host"].startswith("127.0.0.1:")
        device.mode = "missing"
        with pytest.raises(DeviceProofError, match="update AtomS3R firmware"):
            source.capture()
        assert len([req for req in device.requests if req[1] == "/snapshot"]) == 1


def test_explicit_resolution_proves_with_configured_token_and_tokenless_camera_still_works(tmp_path):
    device = Device()
    env = {"MH_FACE_AUTH_TOKEN": "wrong-face-key", "ATOM_HEADROOM_AUTH_TOKEN": TOKEN,
           "MH_DEVICE_REGISTRY_PATH": str(tmp_path / "registry.json")}
    with device_server(device) as base:
        named = base.replace("127.0.0.1", "localhost") + "/snapshot"
        assert resolve_url_value(named, device_id=DEVICE_ID, path="/snapshot", env=env) == (base + "/snapshot", "env")
        device.mode = "missing"
        with pytest.raises(DeviceProofError):
            resolve_url_value(named, device_id=DEVICE_ID, path="/snapshot", env=env)
        assert_no_secret(device)
        assert NetworkCaptureSource(base + "/snapshot").capture() == b"frame-or-audio-accepted"
        assert "X-Headroom-Auth" not in device.requests[-1][2]


def test_cache_is_only_a_candidate_and_never_a_fallback(tmp_path):
    device = Device()
    with device_server(device) as base:
        path = tmp_path / "registry.json"
        env = {"MH_FACE_AUTH_TOKEN": TOKEN, "MH_DEVICE_REGISTRY_PATH": str(path)}
        save_registry({DEVICE_ID: DeviceRecord(DEVICE_ID, base + "/", "attacker-claimed-ip", time.time())}, path)
        device.mode = "missing"
        with pytest.raises(DeviceResolutionError, match="update AtomS3R firmware"):
            resolve_device(DEVICE_ID, env=env, candidate_urls=[])
        assert_no_secret(device)
        device.mode = "valid"
        record = resolve_device(DEVICE_ID, env=env, candidate_urls=[])
        assert record.base_url == base + "/"
        assert record.ip == "127.0.0.1"


def test_relay_from_another_ip_is_not_an_authenticated_recipient():
    genuine = Device("127.0.0.2")
    relay = Device()
    with device_server(genuine) as base, device_server(relay) as relay_url:
        relay.relay = base
        with pytest.raises(DeviceProofError):
            NetworkCaptureSource(relay_url + "/snapshot", auth_token=TOKEN).capture()
    assert_no_secret(genuine)
    assert_no_secret(relay)


def test_discovery_and_authenticated_capture_redirects_are_rejected():
    device, target = Device(), Device()
    with device_server(device) as base, device_server(target) as target_url:
        device.redirect = target_url
        device.mode = "health-redirect"
        with pytest.raises(urllib.error.HTTPError):
            prove_device_health(base, TOKEN, DEVICE_ID, 2)
        device.mode = "valid"
        with pytest.raises(Exception):
            NetworkCaptureSource(base + "/snapshot", auth_token=TOKEN).capture()
    assert not target.requests


def test_capture_recovery_rechecks_resolver_result_before_sending():
    original, replacement = Device(), Device()
    original.mode = replacement.mode = "missing"
    with device_server(original) as old, device_server(replacement) as new:
        source = NetworkCaptureSource(old + "/snapshot", auth_token=TOKEN,
                                      resolver=lambda: new + "/snapshot", rediscover_after_failures=1)
        with pytest.raises(DeviceProofError):
            source.capture()
        assert_no_secret(original)
        assert_no_secret(replacement)
        replacement.mode = "valid"
        assert source.capture() == b"frame-or-audio-accepted"


def test_m12_speaker_actual_send_boundary_proves_before_audio_and_blocks_redirects(monkeypatch, tmp_path):
    # Import the actual consumer without loading models or starting a service.
    fake_engine = types.ModuleType("tts_worker.kokoro_engine")
    fake_engine.KokoroEngine = lambda **kwargs: object()
    fake_engine.resolve_model_paths = lambda: None
    monkeypatch.setitem(sys.modules, "tts_worker.kokoro_engine", fake_engine)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setenv("MH_FACE_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("ATOM_HEADROOM_AUTH_TOKEN", "different-faced-device-key")
    monkeypatch.setenv("MH_DEVICE_REGISTRY_PATH", str(tmp_path / "devices.json"))
    monkeypatch.setenv("M12_AUDIO_URL", "http://127.0.0.1:1/api/headroom/audio")
    monkeypatch.setenv("MH_M12_DEVICE_ID", DEVICE_ID)
    path = Path(__file__).resolve().parents[2] / "scripts/m12_alert_speaker.py"
    spec = importlib.util.spec_from_file_location("test_m12_speaker", path)
    speaker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(speaker)
    device, target = Device(), Device()
    with device_server(device) as base, device_server(target) as target_url:
        device.mode = "missing"
        with pytest.raises(DeviceProofError):
            speaker._send_once(base + "/api/headroom/audio", b"audio")
        assert_no_secret(device)
        device.mode = "valid"
        import vision_worker.device_discovery as discovery
        monkeypatch.setattr(discovery, "discover_candidate_urls", lambda **_: [base + "/"])
        assert speaker._resolve_m12_audio_url() is True
        assert speaker._send_once(base + "/api/headroom/audio", b"audio") == 200
        assert device.requests[-1][2]["X-Headroom-Auth"] == TOKEN
        device.redirect = target_url
        with pytest.raises(urllib.error.HTTPError):
            speaker._send_once(base + "/api/headroom/audio", b"audio")
        assert not target.requests


def test_unsafe_url_authority_never_receives_proof_request():
    for url in ["ftp://127.0.0.1/", "http://user:password@127.0.0.1/"]:
        with pytest.raises(DeviceProofError):
            authenticated_device_url(url, TOKEN, DEVICE_ID)
