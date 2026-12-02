"""Fresh device-key proof before any device-secret-bearing HTTP request."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import socket
import urllib.request
from urllib.parse import urlencode, urlparse, urlunparse


class DeviceProofError(RuntimeError):
    pass


def health_proof_message(nonce: str, device_id: str, ip: str) -> bytes:
    """Wire v1: UTF-8 text with LF separators and a final LF, no JSON encoding."""
    if (not re.fullmatch(r"[0-9a-f]{64}", nonce)
            or not re.fullmatch(r"[\x20-\x7e]{1,128}", device_id)
            or str(ipaddress.IPv4Address(ip)) != ip):
        raise ValueError("invalid health proof fields")
    return f"minimum-headroom-health-proof-v1\n{nonce}\n{device_id}\n{ip}\n".encode("utf-8")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def device_opener():
    # A numeric endpoint must be the TCP recipient, never an environment proxy.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def pin_device_url(value: str) -> str:
    parsed = urlparse(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise DeviceProofError("device endpoint must be HTTP(S) without userinfo")
    try:
        ip = str(ipaddress.IPv4Address(parsed.hostname))
    except ValueError:
        try:
            ip = socket.getaddrinfo(parsed.hostname, parsed.port or 80, socket.AF_INET,
                                    socket.SOCK_STREAM)[0][4][0]
        except OSError as exc:
            raise DeviceProofError("device endpoint requires IPv4") from exc
    netloc = ip if parsed.port is None else f"{ip}:{parsed.port}"
    return urlunparse((parsed.scheme, netloc, parsed.path or "/", "", parsed.query, ""))


def prove_device_health(value: str, token: str, device_id: str, timeout_s: float) -> tuple[str, dict]:
    pinned = urlparse(pin_device_url(value))
    nonce = secrets.token_hex(32)
    query = urlencode({"proof_version": "1", "proof_nonce": nonce}) if token else ""
    health_url = urlunparse((pinned.scheme, pinned.netloc, "/health", "", query, ""))
    if token:
        health_proof_message(nonce, device_id, pinned.hostname)
    with device_opener().open(urllib.request.Request(health_url), timeout=timeout_s) as response:
        if not 200 <= response.status < 300:
            raise DeviceProofError("device health failed")
        raw = response.read(16385)
        if len(raw) > 16384:
            raise DeviceProofError("device health response is too large")
        health = json.loads(raw)
    if (not isinstance(health, dict) or health.get("ok") is not True
            or health.get("service") != "atoms3r-headroom" or health.get("device_id") != device_id):
        raise DeviceProofError("device health identity mismatch")
    if token:
        proof = health.get("health_proof")
        expected = hmac.new(token.encode("utf-8"), health_proof_message(nonce, device_id, pinned.hostname),
                            hashlib.sha256).hexdigest()
        if (not isinstance(proof, dict) or type(proof.get("version")) is not int or proof["version"] != 1
                or proof.get("nonce") != nonce or proof.get("device_id") != device_id
                or proof.get("ip") != pinned.hostname
                or not isinstance(proof.get("hmac_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", proof["hmac_sha256"])
                or not hmac.compare_digest(expected, proof["hmac_sha256"])):
            raise DeviceProofError("device health proof missing or invalid; update AtomS3R firmware and check device ID/token")
    return urlunparse((pinned.scheme, pinned.netloc, "/", "", "", "")), health


def authenticated_device_url(value: str, token: str, device_id: str, timeout_s: float = 3.0) -> str:
    """Prove a fresh challenge, then return the same numeric recipient and path."""
    base, _ = prove_device_health(value, token, device_id, timeout_s)
    pinned = urlparse(base)
    original = urlparse(value)
    return urlunparse((pinned.scheme, pinned.netloc, original.path or "/", "", original.query, ""))
